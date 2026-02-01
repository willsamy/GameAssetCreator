<script context="module">
  /** @param {string} dir */
  function getGridArea(dir) {
    /** @type {Record<string, string>} */
    const map = {
      N: "grid-area: 1 / 2 / 2 / 3;",
      NE: "grid-area: 1 / 3 / 2 / 4;",
      E: "grid-area: 2 / 3 / 3 / 4;",
      SE: "grid-area: 3 / 3 / 4 / 4;",
      S: "grid-area: 3 / 2 / 4 / 3;",
      SW: "grid-area: 3 / 1 / 4 / 2;",
      W: "grid-area: 2 / 1 / 3 / 2;",
      NW: "grid-area: 1 / 1 / 2 / 2;",
    };
    return map[dir] || "";
  }
</script>

<script>
  import { onMount, onDestroy } from "svelte";
  import { fade, slide, fly } from "svelte/transition";
  import JSZip from "jszip";

  /**
   * @typedef {{
   *   id: number,
   *   direction: string,
   *   file: File|null,
   *   videoUrl: string|null,
   *   videoElement: HTMLVideoElement|null,
   *   currentFrame: number,
   *   totalFrames: number,
   *   startFrame: number,
   *   endFrame: number,
   *   skipFrames: number,
   *   flipped: boolean,
   *   dragging: boolean,
   *   framePreviewUrl: string|null
   * }} Slot
   */

  // Workflow Stage: 'config' | 'preview' | 'extracting' | 'review'
  let stage = "config";

  let directions = 8;
  let bgModel = "u2net";
  let autoRemoveBg = false;

  // BG Removal params
  let alphaMatting = false;

  /** @type {Slot[]} */
  let slots = [];
  let processing = false;
  let error = "";
  let backendReady = false;

  // Result State
  /** @type {Blob|null} */
  let extractedBlob = null;
  /** @type {{name: string, url: string, direction: string, selected: boolean}[]} */
  let extractedFrames = [];
  let loadingFrames = false;
  let originalSize = { width: 0, height: 0 };

  // Project & Naming State
  /** @type {{id: number, name: string}[]} */
  let projects = [];
  let selectedProjectId = "";
  /** @type {{id: number, name: string}[]} */
  let albums = [];
  let selectedAlbumId = "";
  let showSaveModal = false;
  let saving = false;
  let prefix = "sprite";

  // Resize options (post-extraction)
  let resizeSize = 128;
  let resizeAspectRatio = "1:1"; // "1:1", "4:3", "16:9", "original"
  let resizing = false;
  /** @type {Blob|null} */
  let resizedBlob = null;

  // Create new project modal
  let showNewProjectModal = false;
  let newProjectName = "";

  $: updateSlots(directions);

  $: if (selectedProjectId) {
    fetch(`http://localhost:8280/projects/${selectedProjectId}/albums`)
      .then((res) => res.json())
      .then((data) => (albums = data))
      .catch(console.error);
  } else {
    albums = [];
    selectedAlbumId = "";
  }

  onMount(async () => {
    try {
      const res = await fetch("http://localhost:8280/health");
      if (res.ok) backendReady = true;
      const projRes = await fetch("http://localhost:8280/projects");
      if (projRes.ok) projects = await projRes.json();
    } catch (e) {
      console.error("Backend not available", e);
      error = "Backend server is not reachable.";
    }
  });

  onDestroy(() => {
    // Cleanup video URLs
    slots.forEach((s) => {
      if (s.videoUrl) URL.revokeObjectURL(s.videoUrl);
      if (s.framePreviewUrl) URL.revokeObjectURL(s.framePreviewUrl);
    });
    extractedFrames.forEach((f) => URL.revokeObjectURL(f.url));
  });

  /** @param {number} dirCount */
  function updateSlots(dirCount) {
    const dirs8 = ["S", "SE", "E", "NE", "N", "NW", "W", "SW"];
    const dirs4 = ["S", "E", "N", "W"];
    const oldSlots = slots;
    /** @type {Slot[]} */
    let newSlots = [];

    for (let i = 0; i < dirCount; i++) {
      let label = "Default";
      if (dirCount === 8) label = dirs8[i];
      else if (dirCount === 4) label = dirs4[i];

      const existing = oldSlots.find((s) => s.direction === label);
      newSlots.push({
        id: i,
        direction: label,
        file: existing?.file || null,
        videoUrl: existing?.videoUrl || null,
        videoElement: null,
        currentFrame: existing?.currentFrame || 0,
        totalFrames: existing?.totalFrames || 0,
        startFrame: existing?.startFrame || 0,
        endFrame: existing?.endFrame || 100,
        skipFrames: existing?.skipFrames || 0,
        flipped: existing?.flipped || false,
        dragging: false,
        framePreviewUrl: existing?.framePreviewUrl || null,
      });
    }
    slots = newSlots;
  }

  /** @param {number} slotId */
  function triggerFileSelect(slotId) {
    const input = /** @type {HTMLInputElement|null} */ (
      document.getElementById(`file-input-${slotId}`)
    );
    if (input) input.click();
  }

  /**
   * @param {Event} e
   * @param {number} slotId
   */
  function handleFileChange(e, slotId) {
    const target = /** @type {HTMLInputElement} */ (e.target);
    const file = target.files?.[0];
    if (!file) return;
    processFileForSlot(file, slotId);
  }

  /**
   * @param {File} file
   * @param {number} slotId
   */
  function processFileForSlot(file, slotId) {
    const videoUrl = URL.createObjectURL(file);
    const video = document.createElement("video");
    video.preload = "metadata";
    video.src = videoUrl;

    video.onloadedmetadata = () => {
      const fps = 30; // Assume 30 FPS
      const totalFrames = Math.floor(video.duration * fps);

      slots = slots.map((s) => {
        if (s.id === slotId) {
          if (s.videoUrl) URL.revokeObjectURL(s.videoUrl);
          return {
            ...s,
            file,
            videoUrl,
            videoElement: video,
            totalFrames,
            endFrame: totalFrames - 1,
            currentFrame: 0,
          };
        }
        return s;
      });

      // Generate initial frame preview
      updateFramePreview(slotId, 0);
    };

    extractedBlob = null;
    extractedFrames = [];
    resizedBlob = null;
  }

  /**
   * @param {number} slotId
   * @param {number} frameNum
   */
  function updateFramePreview(slotId, frameNum) {
    const slot = slots.find((s) => s.id === slotId);
    if (!slot?.videoElement) return;

    const video = slot.videoElement;
    const fps = 30;
    video.currentTime = frameNum / fps;

    video.onseeked = () => {
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext("2d");
      if (ctx) {
        if (slot.flipped) {
          ctx.translate(canvas.width, 0);
          ctx.scale(-1, 1);
        }
        ctx.drawImage(video, 0, 0);
        const dataUrl = canvas.toDataURL("image/jpeg", 0.8);

        slots = slots.map((s) => {
          if (s.id === slotId) {
            if (s.framePreviewUrl && s.framePreviewUrl !== dataUrl) {
              // No need to revoke data URLs
            }
            return { ...s, currentFrame: frameNum, framePreviewUrl: dataUrl };
          }
          return s;
        });
      }
    };
  }

  /**
   * @param {number} slotId
   * @param {number} value
   */
  function onSliderChange(slotId, value) {
    updateFramePreview(slotId, value);
  }

  /** @param {number} slotId */
  function clearSlot(slotId) {
    slots = slots.map((s) => {
      if (s.id === slotId) {
        if (s.videoUrl) URL.revokeObjectURL(s.videoUrl);
        return {
          ...s,
          file: null,
          videoUrl: null,
          videoElement: null,
          framePreviewUrl: null,
          currentFrame: 0,
          totalFrames: 0,
          startFrame: 0,
          endFrame: 100,
        };
      }
      return s;
    });
  }

  /** @param {number} slotId */
  function toggleFlip(slotId) {
    const slot = slots.find((s) => s.id === slotId);
    if (slot) {
      slots = slots.map((s) =>
        s.id === slotId ? { ...s, flipped: !s.flipped } : s,
      );
      // Refresh preview with new flip state
      updateFramePreview(slotId, slot.currentFrame);
    }
  }

  /**
   * @param {DragEvent} e
   * @param {number} slotId
   */
  function handleDragOver(e, slotId) {
    e.preventDefault();
    slots = slots.map((s) => (s.id === slotId ? { ...s, dragging: true } : s));
  }

  /** @param {number} slotId */
  function handleDragLeave(slotId) {
    slots = slots.map((s) => (s.id === slotId ? { ...s, dragging: false } : s));
  }

  /**
   * @param {DragEvent} e
   * @param {number} slotId
   */
  function handleDrop(e, slotId) {
    e.preventDefault();
    slots = slots.map((s) => (s.id === slotId ? { ...s, dragging: false } : s));
    const file = e.dataTransfer?.files[0];
    if (file && file.type.startsWith("video/")) {
      processFileForSlot(file, slotId);
    }
  }

  function goToPreview() {
    const hasVideos = slots.some((s) => s.file);
    if (!hasVideos) {
      error = "Please add at least one video.";
      return;
    }
    error = "";
    stage = "preview";
  }

  function goBackToConfig() {
    stage = "config";
  }

  async function startExtraction() {
    const activeSlots = slots.filter((s) => s.file);
    if (activeSlots.length === 0) {
      error = "Please select at least one video.";
      return;
    }

    processing = true;
    stage = "extracting";
    error = "";
    extractedBlob = null;
    extractedFrames = [];
    resizedBlob = null;

    try {
      const formData = new FormData();
      /** @type {Record<string, string>} */
      const mapping = {};
      /** @type {Record<string, boolean>} */
      const flipMapping = {};
      /** @type {Record<string, {start: number, end: number, skip: number}>} */
      const frameRanges = {};

      activeSlots.forEach((slot) => {
        if (slot.file) {
          formData.append("files", slot.file);
          mapping[slot.file.name] = slot.direction;
          flipMapping[slot.file.name] = slot.flipped;
          frameRanges[slot.file.name] = {
            start: slot.startFrame,
            end: slot.endFrame,
            skip: slot.skipFrames,
          };
        }
      });

      formData.append("mapping", JSON.stringify(mapping));
      formData.append("flip_mapping", JSON.stringify(flipMapping));
      formData.append("frame_ranges", JSON.stringify(frameRanges));
      formData.append("directions", directions.toString());
      formData.append("prefix", prefix || "sprite");
      formData.append("output_size", "original"); // Always extract original first
      formData.append("remove_bg", autoRemoveBg.toString());
      formData.append("bg_model", bgModel);

      if (autoRemoveBg) {
        formData.append("alpha_matting", alphaMatting.toString());
      }

      const response = await fetch("http://localhost:8280/extract-frames", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.detail || "Failed to extract frames");
      }

      extractedBlob = await response.blob();

      // Load frames and get original size
      await loadFramesFromZip(extractedBlob);

      stage = "review";
    } catch (err) {
      console.error(err);
      error = err instanceof Error ? err.message : "Unknown error";
      stage = "preview";
    } finally {
      processing = false;
    }
  }

  /** @param {Blob} blob */
  async function loadFramesFromZip(blob) {
    loadingFrames = true;
    try {
      const zip = await JSZip.loadAsync(blob);
      /** @type {{name: string, url: string, direction: string, selected: boolean}[]} */
      const frames = [];

      for (const [filename, file] of Object.entries(zip.files)) {
        if (!file.dir && filename.endsWith(".png")) {
          const imgBlob = await file.async("blob");
          const url = URL.createObjectURL(imgBlob);

          // Get original size from first image
          if (frames.length === 0) {
            const img = new Image();
            img.src = url;
            await new Promise((resolve) => (img.onload = resolve));
            originalSize = { width: img.width, height: img.height };
          }

          // Parse direction from filename
          const parts = filename.replace(".png", "").split("_");
          let direction = "Default";
          if (parts.length >= 3) {
            direction = parts[1];
          }
          frames.push({ name: filename, url, direction, selected: true });
        }
      }

      frames.sort((a, b) => {
        if (a.direction !== b.direction)
          return a.direction.localeCompare(b.direction);
        return a.name.localeCompare(b.name);
      });

      extractedFrames = frames;
    } catch (e) {
      console.error("Failed to load frames from ZIP", e);
    } finally {
      loadingFrames = false;
    }
  }

  async function createResizedVersion() {
    if (!extractedBlob) return;
    resizing = true;
    resizedBlob = null;

    try {
      const formData = new FormData();
      formData.append("file", extractedBlob, "frames.zip");
      formData.append("output_size", resizeSize.toString());
      formData.append("aspect_ratio", resizeAspectRatio);
      formData.append("prefix", prefix || "sprite");

      const response = await fetch("http://localhost:8280/resize-frames", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error("Failed to resize frames");
      }

      // Get original size from header if available
      const origSize = response.headers.get("X-Original-Size");
      if (origSize) {
        console.log("Original frame size:", origSize);
      }

      resizedBlob = await response.blob();
    } catch (err) {
      console.error(err);
      error = err instanceof Error ? err.message : "Resize failed";
    } finally {
      resizing = false;
    }
  }

  /** @param {'original' | 'resized'} type */
  function downloadZip(type) {
    const blob = type === "original" ? extractedBlob : resizedBlob;
    if (!blob) return;

    const suffix = type === "resized" ? `_${resizeSize}px` : "";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${prefix || "sprite"}${suffix}_frames.zip`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  /**
   * @param {'original' | 'resized'} type
   */
  async function saveToProject(type) {
    if (!selectedProjectId) return;
    const blob = type === "original" ? extractedBlob : resizedBlob;
    if (!blob) return;

    saving = true;
    error = "";

    try {
      const sizeSuffix = type === "resized" ? `_${resizeSize}px` : "";
      const sizeLabel = type === "resized" ? `${resizeSize}px` : "original";

      // 1. Save ZIP archive
      const zipFormData = new FormData();
      zipFormData.append("project_id", selectedProjectId);
      if (selectedAlbumId) zipFormData.append("album_id", selectedAlbumId);
      zipFormData.append("asset_type", "archive");

      const zipFilename = `${prefix || "sprite"}${sizeSuffix}_frames.zip`;
      zipFormData.append("file", blob, zipFilename);

      const zipMeta = {
        source: "frame-extractor",
        type: "archive",
        directions,
        frames: extractedFrames.length,
        prefix,
        size: sizeLabel,
      };
      zipFormData.append("metadata", JSON.stringify(zipMeta));

      const zipRes = await fetch("http://localhost:8280/save-asset", {
        method: "POST",
        body: zipFormData,
      });

      if (!zipRes.ok) throw new Error("Failed to save ZIP");

      // 2. Save individual frames to gallery
      const JSZip = (await import("jszip")).default;
      const zip = await JSZip.loadAsync(blob);

      let savedCount = 0;
      const totalFrames = Object.keys(zip.files).filter((f) =>
        f.endsWith(".png"),
      ).length;

      for (const [filename, file] of Object.entries(zip.files)) {
        if (!file.dir && filename.endsWith(".png")) {
          const imgBlob = await file.async("blob");

          const frameFormData = new FormData();
          frameFormData.append("project_id", selectedProjectId);
          if (selectedAlbumId)
            frameFormData.append("album_id", selectedAlbumId);
          frameFormData.append("asset_type", "image");

          // Rename with size suffix if resized
          // Original: lola_N_001.png
          // Resized: lola_512px_N_001.png
          let frameName = filename;
          if (type === "resized" && sizeSuffix) {
            const parts = filename.split("_");
            if (parts.length >= 2) {
              // Insert size after prefix: prefix_size_rest
              frameName = `${parts[0]}${sizeSuffix}_${parts.slice(1).join("_")}`;
            }
          }

          frameFormData.append("file", imgBlob, frameName);

          const frameMeta = {
            source: "frame-extractor",
            type: "frame",
            prefix,
            size: sizeLabel,
          };
          frameFormData.append("metadata", JSON.stringify(frameMeta));

          await fetch("http://localhost:8280/save-asset", {
            method: "POST",
            body: frameFormData,
          });

          savedCount++;
        }
      }

      showSaveModal = false;
      alert(
        `Saved ${sizeLabel} version to project!\n• 1 ZIP archive\n• ${savedCount} individual frames`,
      );
    } catch (e) {
      console.error(e);
      error = "Failed to save to project";
    } finally {
      saving = false;
    }
  }

  async function createProject() {
    if (!newProjectName.trim()) return;
    try {
      const formData = new FormData();
      formData.append("name", newProjectName.trim());
      const res = await fetch("http://localhost:8280/projects", {
        method: "POST",
        body: formData,
      });
      if (res.ok) {
        const data = await res.json();
        const projRes = await fetch("http://localhost:8280/projects");
        if (projRes.ok) projects = await projRes.json();
        selectedProjectId = data.id;
        showNewProjectModal = false;
        newProjectName = "";
      }
    } catch (e) {
      console.error("Failed to create project", e);
    }
  }

  function startNew() {
    stage = "config";
    extractedBlob = null;
    extractedFrames.forEach((f) => URL.revokeObjectURL(f.url));
    extractedFrames = [];
    resizedBlob = null;
  }

  $: frameDirections = [
    ...new Set(extractedFrames.map((f) => f.direction)),
  ].sort();
</script>

<div class="extractor-container">
  <!-- STAGE: CONFIG -->
  {#if stage === "config"}
    <div class="config-panel" transition:fade>
      <div class="panel-header">
        <h2>🎬 Frame Extractor</h2>
        {#if backendReady}
          <span class="status ready">● Ready</span>
        {:else}
          <span class="status error">● Offline</span>
        {/if}
      </div>

      <div class="section">
        <h3>📁 Project</h3>
        <div class="project-selector">
          <select bind:value={selectedProjectId} class="input">
            <option value="">Select Project...</option>
            {#each projects as p}
              <option value={p.id}>{p.name}</option>
            {/each}
          </select>
          <button class="btn-icon" on:click={() => (showNewProjectModal = true)}
            >+</button
          >
        </div>
      </div>

      <div class="section">
        <label for="prefix-input">Prefix (Character Name)</label>
        <input
          type="text"
          id="prefix-input"
          bind:value={prefix}
          class="input"
          placeholder="e.g. lola"
        />
      </div>

      <div class="section">
        <label>Directions</label>
        <div class="btn-group">
          {#each [1, 4, 8] as num}
            <button
              class:active={directions === num}
              on:click={() => (directions = num)}
            >
              {num} Dir
            </button>
          {/each}
        </div>
      </div>

      <div class="section">
        <label class="checkbox-label">
          <input type="checkbox" bind:checked={autoRemoveBg} />
          Auto Remove Background
        </label>
        {#if autoRemoveBg}
          <select bind:value={bgModel} class="input">
            <option value="u2net">U2Net (Standard)</option>
            <option value="isnet-anime">ISNet (Anime)</option>
          </select>
        {/if}
      </div>

      {#if error}
        <p class="error-text">{error}</p>
      {/if}

      <button
        class="btn btn-primary full-width"
        on:click={goToPreview}
        disabled={!backendReady}
      >
        Next: Add Videos →
      </button>
    </div>

    <!-- Video Slots Grid -->
    <div class="preview-area">
      <div class="slots-grid" data-directions={directions}>
        {#each slots as slot (slot.id)}
          <input
            type="file"
            id="file-input-{slot.id}"
            accept="video/*"
            style="display: none;"
            on:change={(e) => handleFileChange(e, slot.id)}
          />

          <div
            class="slot"
            class:filled={slot.file}
            class:dragging={slot.dragging}
            style={directions > 1 ? getGridArea(slot.direction) : ""}
            on:dragover={(e) => handleDragOver(e, slot.id)}
            on:dragleave={() => handleDragLeave(slot.id)}
            on:drop={(e) => handleDrop(e, slot.id)}
            role="button"
            tabindex="0"
            on:keydown={(e) =>
              e.key === "Enter" && !slot.file && triggerFileSelect(slot.id)}
          >
            <div class="slot-header">
              <span class="badge">{slot.direction}</span>
              {#if slot.file}
                <button
                  class="btn-xs"
                  on:click|stopPropagation={() => clearSlot(slot.id)}>×</button
                >
              {/if}
            </div>

            <button
              class="slot-content"
              on:click={() => !slot.file && triggerFileSelect(slot.id)}
            >
              {#if slot.file}
                <span class="file-name">{slot.file.name}</span>
              {:else}
                <span class="placeholder">+ Drop or Click</span>
              {/if}
            </button>
          </div>
        {/each}

        {#if directions > 1}
          <div class="slot center-slot"><span>Character</span></div>
        {/if}
      </div>
    </div>
  {/if}

  <!-- STAGE: PREVIEW (Per-Slot Settings) -->
  {#if stage === "preview"}
    <div class="preview-panel" transition:fade>
      <div class="panel-header">
        <button class="btn-back" on:click={goBackToConfig}>← Back</button>
        <h2>Adjust Frames</h2>
      </div>

      <div class="slots-list">
        {#each slots.filter((s) => s.file) as slot (slot.id)}
          <div class="slot-card">
            <div class="slot-card-header">
              <span class="badge lg">{slot.direction}</span>
              <span class="file-name">{slot.file?.name}</span>
              <button
                class="flip-btn"
                class:active={slot.flipped}
                on:click={() => toggleFlip(slot.id)}
                title="Flip">↔️</button
              >
            </div>

            <div class="frame-preview-container">
              {#if slot.framePreviewUrl}
                <img
                  src={slot.framePreviewUrl}
                  alt="Frame {slot.currentFrame}"
                  class="frame-preview"
                  class:flipped={slot.flipped}
                />
              {:else}
                <div class="frame-placeholder">Loading...</div>
              {/if}
            </div>

            <!-- Dual Range Slider -->
            <div class="dual-range-container">
              <div class="dual-range-track">
                <div
                  class="dual-range-selected"
                  style="left: {(slot.startFrame / (slot.totalFrames - 1)) *
                    100}%; right: {100 -
                    (slot.endFrame / (slot.totalFrames - 1)) * 100}%"
                ></div>
              </div>
              <input
                type="range"
                class="dual-range start"
                min="0"
                max={slot.totalFrames - 1}
                bind:value={slot.startFrame}
                on:input={(e) => {
                  const val = parseInt(
                    /** @type {HTMLInputElement} */ (e.target).value,
                  );
                  if (val <= slot.endFrame) {
                    onSliderChange(slot.id, val);
                  }
                }}
                on:mousedown={() => onSliderChange(slot.id, slot.startFrame)}
              />
              <input
                type="range"
                class="dual-range end"
                min="0"
                max={slot.totalFrames - 1}
                bind:value={slot.endFrame}
                on:input={(e) => {
                  const val = parseInt(
                    /** @type {HTMLInputElement} */ (e.target).value,
                  );
                  if (val >= slot.startFrame) {
                    onSliderChange(slot.id, val);
                  }
                }}
                on:mousedown={() => onSliderChange(slot.id, slot.endFrame)}
              />
            </div>

            <div class="range-labels">
              <span class="start-label">Start: {slot.startFrame}</span>
              <span class="frame-counter"
                >Frame: {slot.currentFrame}/{slot.totalFrames - 1}</span
              >
              <span class="end-label">End: {slot.endFrame}</span>
            </div>

            <div class="range-controls">
              <div class="control">
                <label>Skip</label>
                <input
                  type="number"
                  bind:value={slot.skipFrames}
                  min="0"
                  max="10"
                  class="input-sm"
                />
              </div>
            </div>

            <div class="range-summary">
              Will extract ~{Math.ceil(
                (slot.endFrame - slot.startFrame + 1) / (slot.skipFrames + 1),
              )} frames
            </div>
          </div>
        {/each}
      </div>

      {#if error}
        <p class="error-text">{error}</p>
      {/if}

      <button
        class="btn btn-primary full-width"
        on:click={startExtraction}
        disabled={processing}
      >
        {processing ? "Extracting..." : "Extract Frames"}
      </button>
    </div>
  {/if}

  <!-- STAGE: EXTRACTING -->
  {#if stage === "extracting"}
    <div class="extracting-panel" transition:fade>
      <div class="spinner"></div>
      <h2>Extracting Frames...</h2>
      <p>This may take a while depending on video length.</p>
    </div>
  {/if}

  <!-- STAGE: REVIEW -->
  {#if stage === "review"}
    <div class="review-panel" transition:fade>
      <div class="panel-header">
        <h2>📦 Extracted Frames</h2>
        <span class="size-info"
          >Original: {originalSize.width}×{originalSize.height}px</span
        >
      </div>

      <div class="frames-overview">
        {#each frameDirections as dir}
          <div class="direction-row">
            <span class="dir-badge">{dir}</span>
            <div class="mini-frames">
              {#each extractedFrames
                .filter((f) => f.direction === dir)
                .slice(0, 8) as frame}
                <img src={frame.url} alt={frame.name} class="mini-frame" />
              {/each}
              {#if extractedFrames.filter((f) => f.direction === dir).length > 8}
                <span class="more"
                  >+{extractedFrames.filter((f) => f.direction === dir).length -
                    8}</span
                >
              {/if}
            </div>
            <span class="count"
              >{extractedFrames.filter((f) => f.direction === dir).length} frames</span
            >
          </div>
        {/each}
      </div>

      <div class="divider"></div>

      <!-- Original Actions -->
      <div class="section">
        <h3>
          📥 Original Version ({originalSize.width}×{originalSize.height}px)
        </h3>
        <div class="action-row">
          <button
            class="btn btn-secondary"
            on:click={() => downloadZip("original")}>Download ZIP</button
          >
          <button
            class="btn btn-primary"
            on:click={() => (showSaveModal = true)}>Save to Project</button
          >
        </div>
      </div>

      <div class="divider"></div>

      <!-- Resize Section -->
      <div class="section">
        <h3>📐 Create Resized Version</h3>

        <div class="resize-subsection">
          <label>Crop to Aspect Ratio:</label>
          <div class="ratio-presets">
            {#each ["1:1", "4:3", "16:9", "original"] as ar}
              <button
                class:active={resizeAspectRatio === ar}
                on:click={() => (resizeAspectRatio = ar)}
                >{ar === "original" ? "Original" : ar}</button
              >
            {/each}
          </div>
          <p class="hint">
            Auto-crops to fit ratio before resizing. Use 1:1 for game sprites.
          </p>
        </div>

        <div class="resize-subsection">
          <label>Output Size:</label>
          <div class="size-presets">
            {#each [64, 128, 256, 512] as size}
              <button
                class:active={resizeSize === size}
                on:click={() => (resizeSize = size)}>{size}px</button
              >
            {/each}
          </div>
          <div class="custom-size">
            <label>Custom:</label>
            <input
              type="number"
              bind:value={resizeSize}
              min="16"
              max="2048"
              class="input-sm"
            />
            <span>px</span>
          </div>
        </div>

        <button
          class="btn btn-accent full-width"
          on:click={createResizedVersion}
          disabled={resizing}
        >
          {resizing
            ? "Resizing..."
            : `Generate ${resizeSize}×${resizeAspectRatio === "1:1" ? resizeSize : "?"} (${resizeAspectRatio})`}
        </button>

        {#if resizedBlob}
          <div class="resized-actions" transition:slide>
            <p class="success">✅ Resized version ready!</p>
            <div class="action-row">
              <button
                class="btn btn-secondary"
                on:click={() => downloadZip("resized")}
                >Download {resizeSize}px ZIP</button
              >
              <button
                class="btn btn-primary"
                on:click={() => saveToProject("resized")}
                disabled={saving || !selectedProjectId}
              >
                {saving ? "Saving..." : `Save ${resizeSize}px to Project`}
              </button>
            </div>
          </div>
        {/if}
      </div>

      <div class="divider"></div>

      <button class="btn btn-text full-width" on:click={startNew}
        >Start New Extraction</button
      >
    </div>
  {/if}

  <!-- NEW PROJECT MODAL -->
  {#if showNewProjectModal}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>Create Project</h3>
        <input
          type="text"
          bind:value={newProjectName}
          class="input"
          placeholder="Project Name"
        />
        <div class="modal-actions">
          <button
            class="btn btn-secondary"
            on:click={() => (showNewProjectModal = false)}>Cancel</button
          >
          <button
            class="btn btn-primary"
            on:click={createProject}
            disabled={!newProjectName.trim()}>Create</button
          >
        </div>
      </div>
    </div>
  {/if}

  <!-- SAVE MODAL -->
  {#if showSaveModal}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>Save to Project</h3>
        <select bind:value={selectedProjectId} class="input">
          <option value="" disabled>Select Project</option>
          {#each projects as p}
            <option value={p.id}>{p.name}</option>
          {/each}
        </select>
        {#if selectedProjectId && albums.length > 0}
          <select bind:value={selectedAlbumId} class="input">
            <option value="">Root</option>
            {#each albums as a}
              <option value={a.id}>{a.name}</option>
            {/each}
          </select>
        {/if}
        <div class="modal-actions">
          <button
            class="btn btn-secondary"
            on:click={() => (showSaveModal = false)}>Cancel</button
          >
          <button
            class="btn btn-primary"
            on:click={() => saveToProject("original")}
            disabled={saving || !selectedProjectId}
          >
            {saving ? "Saving..." : "Save Original"}
          </button>
        </div>
      </div>
    </div>
  {/if}
</div>

<style>
  .extractor-container {
    display: flex;
    height: 100%;
    overflow: hidden;
    background-color: var(--bg-main);
  }

  /* Panels */
  .config-panel,
  .preview-panel,
  .review-panel {
    width: 360px;
    background-color: var(--bg-card);
    border-right: 1px solid var(--border);
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
    overflow-y: auto;
    flex-shrink: 0;
  }

  .extracting-panel {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 1rem;
    color: var(--text-muted);
  }

  .spinner {
    width: 48px;
    height: 48px;
    border: 4px solid var(--border);
    border-top-color: var(--primary);
    border-radius: 50%;
    animation: spin 1s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }

  .panel-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .panel-header h2 {
    font-size: 1.15rem;
    margin: 0;
  }

  .status {
    font-size: 0.75rem;
    font-weight: 600;
  }

  .status.ready {
    color: #22c55e;
  }
  .status.error {
    color: #ef4444;
  }

  .section {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .section h3 {
    font-size: 0.95rem;
    margin: 0;
    color: var(--text-main);
  }

  .section label {
    font-size: 0.85rem;
    color: var(--text-muted);
  }

  .project-selector {
    display: flex;
    gap: 0.5rem;
  }

  .project-selector select {
    flex: 1;
  }

  .btn-icon {
    width: 38px;
    height: 38px;
    background-color: var(--primary);
    color: white;
    border: none;
    border-radius: var(--radius);
    font-size: 1.2rem;
    cursor: pointer;
  }

  .btn-group {
    display: flex;
    background-color: var(--bg-input);
    border-radius: var(--radius);
    padding: 0.25rem;
  }

  .btn-group button {
    flex: 1;
    padding: 0.5rem;
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    border-radius: 6px;
    transition: all 0.2s;
  }

  .btn-group button.active {
    background-color: var(--bg-card);
    color: var(--primary);
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  }

  .checkbox-label {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    cursor: pointer;
  }

  .error-text {
    color: #ef4444;
    font-size: 0.85rem;
  }

  /* Preview Area */
  .preview-area {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 2rem;
    background-color: rgba(0, 0, 0, 0.2);
  }

  .slots-grid {
    display: grid;
    gap: 0.75rem;
    width: 100%;
    max-width: 600px;
  }

  .slots-grid[data-directions="1"] {
    grid-template-columns: 1fr;
    max-width: 300px;
  }

  .slots-grid[data-directions="4"],
  .slots-grid[data-directions="8"] {
    grid-template-columns: repeat(3, 1fr);
    grid-template-rows: repeat(3, 1fr);
    aspect-ratio: 1;
  }

  .slot {
    background-color: var(--bg-card);
    border: 2px dashed var(--border);
    border-radius: var(--radius);
    min-height: 100px;
    display: flex;
    flex-direction: column;
    transition: all 0.2s;
    overflow: hidden;
  }

  .slot.filled {
    border-style: solid;
    border-color: var(--primary);
  }

  .slot.dragging {
    border-color: #22c55e;
    background-color: rgba(34, 197, 94, 0.1);
  }

  .center-slot {
    grid-area: 2 / 2 / 3 / 3;
    border: none;
    background: none;
    align-items: center;
    justify-content: center;
    color: var(--text-muted);
  }

  .slot-header {
    padding: 0.4rem 0.5rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .badge {
    background-color: var(--bg-input);
    padding: 0.2rem 0.5rem;
    border-radius: 4px;
    font-size: 0.7rem;
    font-weight: 600;
  }

  .badge.lg {
    font-size: 0.85rem;
    padding: 0.3rem 0.6rem;
  }

  .btn-xs {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 1rem;
  }

  .slot-content {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    background: none;
    border: none;
    cursor: pointer;
    padding: 0.5rem;
    color: var(--text-muted);
    font-size: 0.8rem;
  }

  .placeholder {
    opacity: 0.6;
  }

  .file-name {
    font-size: 0.75rem;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  /* Slot Cards in Preview Stage */
  .slots-list {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    flex: 1;
    overflow-y: auto;
  }

  .slot-card {
    background-color: var(--bg-input);
    border-radius: var(--radius);
    padding: 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .slot-card-header {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }

  .slot-card-header .file-name {
    flex: 1;
    color: var(--text-main);
  }

  .flip-btn {
    background: none;
    border: none;
    font-size: 1rem;
    cursor: pointer;
    opacity: 0.5;
    transition: all 0.2s;
  }

  .flip-btn.active {
    opacity: 1;
    background-color: rgba(251, 191, 36, 0.2);
    border-radius: 4px;
  }

  .frame-preview-container {
    width: 100%;
    aspect-ratio: 16/9;
    background-color: var(--bg-card);
    border-radius: 6px;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .frame-preview {
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
  }

  .frame-preview.flipped {
    transform: scaleX(-1);
  }

  .frame-placeholder {
    color: var(--text-muted);
    font-size: 0.85rem;
  }

  /* Dual Range Slider */
  .dual-range-container {
    position: relative;
    height: 24px;
    margin: 0.5rem 0;
  }

  .dual-range-track {
    position: absolute;
    top: 50%;
    left: 0;
    right: 0;
    height: 6px;
    background-color: var(--bg-card);
    border-radius: 3px;
    transform: translateY(-50%);
  }

  .dual-range-selected {
    position: absolute;
    top: 0;
    height: 100%;
    background-color: var(--primary);
    border-radius: 3px;
  }

  .dual-range {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    -webkit-appearance: none;
    appearance: none;
    background: transparent;
    pointer-events: none;
    margin: 0;
  }

  .dual-range::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 18px;
    height: 18px;
    background-color: var(--primary);
    border: 2px solid white;
    border-radius: 50%;
    cursor: pointer;
    pointer-events: auto;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
  }

  .dual-range::-moz-range-thumb {
    width: 18px;
    height: 18px;
    background-color: var(--primary);
    border: 2px solid white;
    border-radius: 50%;
    cursor: pointer;
    pointer-events: auto;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
  }

  .dual-range.start::-webkit-slider-thumb {
    background-color: #22c55e;
  }

  .dual-range.start::-moz-range-thumb {
    background-color: #22c55e;
  }

  .dual-range.end::-webkit-slider-thumb {
    background-color: #ef4444;
  }

  .dual-range.end::-moz-range-thumb {
    background-color: #ef4444;
  }

  .range-labels {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 0.75rem;
    color: var(--text-muted);
  }

  .start-label {
    color: #22c55e;
  }

  .end-label {
    color: #ef4444;
  }

  .frame-counter {
    font-size: 0.75rem;
    color: var(--text-muted);
    text-align: center;
  }

  .range-controls {
    display: flex;
    gap: 0.5rem;
    justify-content: center;
  }

  .range-controls .control {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    align-items: center;
  }

  .range-controls label {
    font-size: 0.7rem;
    color: var(--text-muted);
  }

  .input-sm {
    width: 60px;
    padding: 0.35rem;
    font-size: 0.85rem;
    text-align: center;
  }

  .range-summary {
    font-size: 0.75rem;
    color: var(--text-muted);
    text-align: center;
    background-color: rgba(139, 92, 246, 0.1);
    padding: 0.3rem;
    border-radius: 4px;
  }

  .btn-back {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 0.9rem;
  }

  /* Review Panel */
  .size-info {
    font-size: 0.8rem;
    color: var(--text-muted);
  }

  .frames-overview {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .direction-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }

  .dir-badge {
    background-color: var(--primary);
    color: white;
    padding: 0.2rem 0.5rem;
    border-radius: 4px;
    font-size: 0.7rem;
    font-weight: 600;
    min-width: 30px;
    text-align: center;
  }

  .mini-frames {
    display: flex;
    gap: 2px;
    flex: 1;
    overflow: hidden;
  }

  .mini-frame {
    width: 24px;
    height: 24px;
    object-fit: cover;
    border-radius: 2px;
  }

  .more {
    font-size: 0.7rem;
    color: var(--text-muted);
    padding: 0 0.25rem;
  }

  .count {
    font-size: 0.75rem;
    color: var(--text-muted);
    min-width: 60px;
    text-align: right;
  }

  .divider {
    height: 1px;
    background-color: var(--border);
  }

  .action-row {
    display: flex;
    gap: 0.5rem;
  }

  .action-row button {
    flex: 1;
  }

  .resize-controls {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .size-presets {
    display: flex;
    background-color: var(--bg-input);
    border-radius: var(--radius);
    padding: 0.25rem;
  }

  .size-presets button {
    flex: 1;
    padding: 0.4rem;
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    border-radius: 6px;
    font-size: 0.85rem;
    transition: all 0.2s;
  }

  .size-presets button.active {
    background-color: var(--bg-card);
    color: var(--primary);
  }

  .custom-size {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.85rem;
    color: var(--text-muted);
  }

  .custom-size input {
    width: 70px;
  }

  .resize-subsection {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    margin-bottom: 0.75rem;
  }

  .resize-subsection > label {
    font-size: 0.8rem;
    color: var(--text-muted);
    font-weight: 500;
  }

  .ratio-presets {
    display: flex;
    background-color: var(--bg-input);
    border-radius: var(--radius);
    padding: 0.25rem;
  }

  .ratio-presets button {
    flex: 1;
    padding: 0.4rem;
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    border-radius: 6px;
    font-size: 0.8rem;
    transition: all 0.2s;
  }

  .ratio-presets button.active {
    background-color: var(--primary);
    color: white;
  }

  .hint {
    font-size: 0.7rem;
    color: var(--text-muted);
    opacity: 0.7;
    margin: 0;
  }

  .resized-actions {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    margin-top: 0.5rem;
  }

  .success {
    color: #22c55e;
    font-size: 0.9rem;
    margin: 0;
  }

  .btn-accent {
    background-color: #f59e0b;
    color: white;
  }

  .btn-text {
    background: none;
    border: none;
    color: var(--text-muted);
  }

  /* Modals */
  .modal-overlay {
    position: fixed;
    inset: 0;
    background-color: rgba(0, 0, 0, 0.8);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 300;
  }

  .modal {
    background-color: var(--bg-card);
    padding: 1.5rem;
    border-radius: var(--radius);
    width: 350px;
    border: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .modal h3 {
    margin: 0;
  }

  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 0.75rem;
  }
</style>

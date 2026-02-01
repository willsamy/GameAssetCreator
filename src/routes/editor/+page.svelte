<script>
  import { onMount } from "svelte";
  import { fade, slide } from "svelte/transition";

  // Image State
  /** @type {File|null} */
  let file = null;
  let imageUrl = "";
  let imageWidth = 0;
  let imageHeight = 0;

  // Tool Mode: 'crop' | 'resize' | 'bg-remove'
  let activeTool = "crop";

  // Aspect Ratio
  let aspectRatio = "free"; // "1:1", "4:3", "16:9", "3:2", "9:16", "free"
  const aspectRatios = [
    { value: "1:1", label: "1:1", ratio: 1 },
    { value: "4:3", label: "4:3", ratio: 4 / 3 },
    { value: "16:9", label: "16:9", ratio: 16 / 9 },
    { value: "3:2", label: "3:2", ratio: 3 / 2 },
    { value: "9:16", label: "9:16", ratio: 9 / 16 },
    { value: "free", label: "Free", ratio: 0 },
  ];

  // Output Size Presets
  const sizePresets = [64, 128, 256, 512];
  let outputWidth = 256;
  let outputHeight = 256;

  // Crop State
  let cropX = 0;
  let cropY = 0;
  let cropWidth = 100;
  let cropHeight = 100;
  let isDragging = false;
  let isResizing = false;
  let dragStart = { x: 0, y: 0 };
  let resizeHandle = "";
  let flipHorizontal = false;

  // Canvas refs
  /** @type {HTMLCanvasElement|null} */
  let mainCanvas = null;
  /** @type {HTMLCanvasElement|null} */
  let previewCanvas = null;
  /** @type {HTMLImageElement|null} */
  let loadedImage = null;

  // Display scale
  let displayScale = 1;
  let canvasContainerWidth = 600;
  let canvasContainerHeight = 400;

  // BG Removal
  let bgModel = "u2net";
  let removingBg = false;

  // Projects
  /** @type {{id: number, name: string}[]} */
  let projects = [];
  let selectedProjectId = "";
  /** @type {{id: number, name: string}[]} */
  let albums = [];
  let selectedAlbumId = "";
  let showSaveModal = false;
  let saving = false;

  // Result
  let resultUrl = "";
  let processing = false;
  let error = "";
  let backendReady = false;

  $: if (selectedProjectId) {
    fetch(`http://localhost:8280/projects/${selectedProjectId}/albums`)
      .then((res) => res.json())
      .then((data) => (albums = data))
      .catch(console.error);
  }

  onMount(async () => {
    try {
      const res = await fetch("http://localhost:8280/health");
      if (res.ok) backendReady = true;
      const projRes = await fetch("http://localhost:8280/projects");
      if (projRes.ok) projects = await projRes.json();
    } catch (e) {
      console.error("Backend not available", e);
    }
  });

  /**
   * @param {Event} e
   */
  function handleFileChange(e) {
    const target = /** @type {HTMLInputElement} */ (e.target);
    const f = target.files?.[0];
    if (!f) return;
    loadImage(f);
  }

  /**
   * @param {DragEvent} e
   */
  function handleDrop(e) {
    e.preventDefault();
    const f = e.dataTransfer?.files[0];
    if (f && f.type.startsWith("image/")) {
      loadImage(f);
    }
  }

  /**
   * @param {File} f
   */
  function loadImage(f) {
    file = f;
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = URL.createObjectURL(f);

    const img = new Image();
    img.onload = () => {
      loadedImage = img;
      imageWidth = img.width;
      imageHeight = img.height;

      // Calculate display scale
      const maxW = canvasContainerWidth;
      const maxH = canvasContainerHeight;
      displayScale = Math.min(maxW / img.width, maxH / img.height, 1);

      // Initialize crop to full image
      cropX = 0;
      cropY = 0;
      cropWidth = img.width;
      cropHeight = img.height;

      // Set initial output size based on aspect ratio
      updateCropForAspectRatio();
      drawCanvas();
    };
    img.src = imageUrl;
    resultUrl = "";
  }

  function updateCropForAspectRatio() {
    if (!loadedImage) return;

    if (aspectRatio === "free") {
      cropWidth = imageWidth;
      cropHeight = imageHeight;
      cropX = 0;
      cropY = 0;
    } else {
      const ar = aspectRatios.find((a) => a.value === aspectRatio);
      if (!ar) return;

      const imgAr = imageWidth / imageHeight;
      const targetAr = ar.ratio;

      if (imgAr > targetAr) {
        // Image is wider, crop width
        cropHeight = imageHeight;
        cropWidth = cropHeight * targetAr;
        cropX = (imageWidth - cropWidth) / 2;
        cropY = 0;
      } else {
        // Image is taller, crop height
        cropWidth = imageWidth;
        cropHeight = cropWidth / targetAr;
        cropX = 0;
        cropY = (imageHeight - cropHeight) / 2;
      }
    }

    // Update output dimensions to match aspect ratio
    if (aspectRatio !== "free") {
      const ar = aspectRatios.find((a) => a.value === aspectRatio);
      if (ar && ar.ratio === 1) {
        outputHeight = outputWidth;
      } else if (ar) {
        outputHeight = Math.round(outputWidth / ar.ratio);
      }
    }

    drawCanvas();
    updatePreview();
  }

  /** @param {string} ratio */
  function setAspectRatio(ratio) {
    aspectRatio = ratio;
    updateCropForAspectRatio();
  }

  /** @param {number} size */
  function setPresetSize(size) {
    outputWidth = size;
    if (aspectRatio !== "free") {
      const ar = aspectRatios.find((a) => a.value === aspectRatio);
      if (ar && ar.ratio) {
        outputHeight = Math.round(size / ar.ratio);
      } else {
        outputHeight = size;
      }
    } else {
      outputHeight = size;
    }
    updatePreview();
  }

  function setOriginalSize() {
    outputWidth = Math.round(cropWidth);
    outputHeight = Math.round(cropHeight);
    updatePreview();
  }

  function drawCanvas() {
    if (!mainCanvas || !loadedImage) return;

    const ctx = mainCanvas.getContext("2d");
    if (!ctx) return;

    const displayW = imageWidth * displayScale;
    const displayH = imageHeight * displayScale;

    mainCanvas.width = displayW;
    mainCanvas.height = displayH;

    // Draw image
    ctx.drawImage(loadedImage, 0, 0, displayW, displayH);

    // Draw darkened overlay
    ctx.fillStyle = "rgba(0, 0, 0, 0.5)";
    ctx.fillRect(0, 0, displayW, displayH);

    // Clear crop area
    const cx = cropX * displayScale;
    const cy = cropY * displayScale;
    const cw = cropWidth * displayScale;
    const ch = cropHeight * displayScale;

    ctx.clearRect(cx, cy, cw, ch);
    ctx.drawImage(
      loadedImage,
      cropX,
      cropY,
      cropWidth,
      cropHeight,
      cx,
      cy,
      cw,
      ch,
    );

    // Draw crop border
    ctx.strokeStyle = "#8b5cf6";
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 5]);
    ctx.strokeRect(cx, cy, cw, ch);
    ctx.setLineDash([]);

    // Draw corner handles
    const handleSize = 10;
    ctx.fillStyle = "#8b5cf6";

    // Top-left
    ctx.fillRect(
      cx - handleSize / 2,
      cy - handleSize / 2,
      handleSize,
      handleSize,
    );
    // Top-right
    ctx.fillRect(
      cx + cw - handleSize / 2,
      cy - handleSize / 2,
      handleSize,
      handleSize,
    );
    // Bottom-left
    ctx.fillRect(
      cx - handleSize / 2,
      cy + ch - handleSize / 2,
      handleSize,
      handleSize,
    );
    // Bottom-right
    ctx.fillRect(
      cx + cw - handleSize / 2,
      cy + ch - handleSize / 2,
      handleSize,
      handleSize,
    );
  }

  function updatePreview() {
    if (!previewCanvas || !loadedImage) return;

    const ctx = previewCanvas.getContext("2d");
    if (!ctx) return;

    previewCanvas.width = outputWidth;
    previewCanvas.height = outputHeight;

    // Apply flip if enabled
    if (flipHorizontal) {
      ctx.translate(outputWidth, 0);
      ctx.scale(-1, 1);
    }

    ctx.drawImage(
      loadedImage,
      cropX,
      cropY,
      cropWidth,
      cropHeight,
      0,
      0,
      outputWidth,
      outputHeight,
    );
  }

  /**
   * @param {MouseEvent} e
   */
  function handleCanvasMouseDown(e) {
    if (!mainCanvas) return;

    const rect = mainCanvas.getBoundingClientRect();
    const x = (e.clientX - rect.left) / displayScale;
    const y = (e.clientY - rect.top) / displayScale;

    // Check if clicking on a handle
    const handleSize = 10 / displayScale;
    const handles = [
      { name: "tl", x: cropX, y: cropY },
      { name: "tr", x: cropX + cropWidth, y: cropY },
      { name: "bl", x: cropX, y: cropY + cropHeight },
      { name: "br", x: cropX + cropWidth, y: cropY + cropHeight },
    ];

    for (const h of handles) {
      if (Math.abs(x - h.x) < handleSize && Math.abs(y - h.y) < handleSize) {
        isResizing = true;
        resizeHandle = h.name;
        dragStart = { x, y };
        return;
      }
    }

    // Check if inside crop area
    if (
      x >= cropX &&
      x <= cropX + cropWidth &&
      y >= cropY &&
      y <= cropY + cropHeight
    ) {
      isDragging = true;
      dragStart = { x: x - cropX, y: y - cropY };
    }
  }

  /**
   * @param {MouseEvent} e
   */
  function handleCanvasMouseMove(e) {
    if (!mainCanvas || (!isDragging && !isResizing)) return;

    const rect = mainCanvas.getBoundingClientRect();
    const x = (e.clientX - rect.left) / displayScale;
    const y = (e.clientY - rect.top) / displayScale;

    if (isDragging) {
      cropX = Math.max(0, Math.min(x - dragStart.x, imageWidth - cropWidth));
      cropY = Math.max(0, Math.min(y - dragStart.y, imageHeight - cropHeight));
    } else if (isResizing) {
      const ar =
        aspectRatio !== "free"
          ? aspectRatios.find((a) => a.value === aspectRatio)?.ratio || 0
          : 0;

      if (resizeHandle === "br") {
        let newW = Math.max(20, x - cropX);
        let newH = Math.max(20, y - cropY);

        if (ar > 0) {
          newH = newW / ar;
        }

        if (cropX + newW <= imageWidth && cropY + newH <= imageHeight) {
          cropWidth = newW;
          cropHeight = newH;
        }
      } else if (resizeHandle === "tl") {
        let newX = Math.max(0, x);
        let newY = Math.max(0, y);
        let newW = cropX + cropWidth - newX;
        let newH = cropY + cropHeight - newY;

        if (ar > 0) {
          newH = newW / ar;
          newY = cropY + cropHeight - newH;
        }

        if (newW > 20 && newH > 20 && newY >= 0) {
          cropX = newX;
          cropY = newY;
          cropWidth = newW;
          cropHeight = newH;
        }
      }
    }

    drawCanvas();
    updatePreview();
  }

  function handleCanvasMouseUp() {
    isDragging = false;
    isResizing = false;
    resizeHandle = "";
  }

  async function applyEdit() {
    if (!loadedImage) return;

    processing = true;
    error = "";

    try {
      // Create result canvas
      const canvas = document.createElement("canvas");
      canvas.width = outputWidth;
      canvas.height = outputHeight;
      const ctx = canvas.getContext("2d");

      if (ctx) {
        // Apply flip if enabled
        if (flipHorizontal) {
          ctx.translate(outputWidth, 0);
          ctx.scale(-1, 1);
        }

        ctx.drawImage(
          loadedImage,
          cropX,
          cropY,
          cropWidth,
          cropHeight,
          0,
          0,
          outputWidth,
          outputHeight,
        );

        resultUrl = canvas.toDataURL("image/png");
      }
    } catch (err) {
      console.error(err);
      error = "Failed to apply edit";
    } finally {
      processing = false;
    }
  }

  async function removeBackground() {
    if (!file) return;

    removingBg = true;
    error = "";

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("model", bgModel);

      const response = await fetch("http://localhost:8280/remove-background", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error("Failed to remove background");
      }

      const blob = await response.blob();
      if (imageUrl) URL.revokeObjectURL(imageUrl);
      imageUrl = URL.createObjectURL(blob);

      // Reload image
      const img = new Image();
      img.onload = () => {
        loadedImage = img;
        imageWidth = img.width;
        imageHeight = img.height;
        updateCropForAspectRatio();
        drawCanvas();
      };
      img.src = imageUrl;
    } catch (err) {
      console.error(err);
      error = err instanceof Error ? err.message : "BG removal failed";
    } finally {
      removingBg = false;
    }
  }

  function downloadResult() {
    if (!resultUrl) return;

    const a = document.createElement("a");
    a.href = resultUrl;
    a.download = `edited_${outputWidth}x${outputHeight}.png`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }

  async function saveToProject() {
    if (!selectedProjectId || !resultUrl) return;

    saving = true;
    try {
      // Convert data URL to blob
      const response = await fetch(resultUrl);
      const blob = await response.blob();

      const formData = new FormData();
      formData.append("project_id", selectedProjectId);
      if (selectedAlbumId) formData.append("album_id", selectedAlbumId);
      formData.append("asset_type", "image");
      formData.append(
        "file",
        blob,
        `edited_${outputWidth}x${outputHeight}.png`,
      );
      formData.append(
        "metadata",
        JSON.stringify({
          source: "editor",
          originalSize: `${imageWidth}×${imageHeight}`,
          outputSize: `${outputWidth}×${outputHeight}`,
          aspectRatio,
        }),
      );

      const res = await fetch("http://localhost:8280/save-asset", {
        method: "POST",
        body: formData,
      });

      if (!res.ok) throw new Error("Failed to save");

      showSaveModal = false;
      alert("Saved to project!");
    } catch (e) {
      console.error(e);
      error = "Failed to save";
    } finally {
      saving = false;
    }
  }

  function reset() {
    file = null;
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = "";
    loadedImage = null;
    resultUrl = "";
    cropX = 0;
    cropY = 0;
    cropWidth = 100;
    cropHeight = 100;
  }
</script>

<div class="editor-container">
  <!-- Sidebar -->
  <div class="sidebar-panel">
    <div class="panel-header">
      <h2>✏️ Image Editor</h2>
      {#if backendReady}
        <span class="status ready">● Ready</span>
      {:else}
        <span class="status offline">● Offline</span>
      {/if}
    </div>

    {#if !file}
      <label
        class="upload-area"
        on:drop={handleDrop}
        on:dragover={(e) => e.preventDefault()}
      >
        <input
          type="file"
          accept="image/*"
          on:change={handleFileChange}
          style="display:none"
        />
        <span class="icon">📁</span>
        <span>Drop image or click to upload</span>
      </label>
    {:else}
      <button class="btn btn-text full-width" on:click={reset}>
        ← Upload New Image
      </button>

      <!-- Tools Tabs -->
      <div class="tool-tabs">
        <button
          class:active={activeTool === "crop"}
          on:click={() => (activeTool = "crop")}
        >
          📐 Crop & Resize
        </button>
        <button
          class:active={activeTool === "bg-remove"}
          on:click={() => (activeTool = "bg-remove")}
        >
          ✂️ Remove BG
        </button>
      </div>

      {#if activeTool === "crop"}
        <div class="section" transition:slide>
          <h3>Aspect Ratio</h3>
          <div class="ratio-btns">
            {#each aspectRatios as ar}
              <button
                class:active={aspectRatio === ar.value}
                on:click={() => setAspectRatio(ar.value)}
              >
                {ar.label}
              </button>
            {/each}
          </div>
        </div>

        <div class="section">
          <h3>Output Size</h3>
          <div class="size-presets">
            {#each sizePresets as size}
              <button
                class:active={outputWidth === size}
                on:click={() => setPresetSize(size)}
              >
                {size}
              </button>
            {/each}
            <button
              class:active={outputWidth === Math.round(cropWidth) &&
                outputHeight === Math.round(cropHeight)}
              on:click={setOriginalSize}
            >
              Orig
            </button>
          </div>
          <div class="custom-size">
            <input
              type="number"
              bind:value={outputWidth}
              min="16"
              max="2048"
              class="input-sm"
              on:change={updatePreview}
            />
            <span>×</span>
            <input
              type="number"
              bind:value={outputHeight}
              min="16"
              max="2048"
              class="input-sm"
              on:change={updatePreview}
            />
            <span>px</span>
          </div>
        </div>

        <div class="section">
          <h3>Transform</h3>
          <button
            class="btn-toggle"
            class:active={flipHorizontal}
            on:click={() => {
              flipHorizontal = !flipHorizontal;
              updatePreview();
            }}
          >
            ↔️ Flip Horizontal {flipHorizontal ? "(ON)" : ""}
          </button>
          <p class="hint">Use to mirror left/right sprites</p>
        </div>

        <div class="section">
          <p class="info-text">
            Crop: {Math.round(cropWidth)}×{Math.round(cropHeight)}px<br />
            Output: {outputWidth}×{outputHeight}px
          </p>
        </div>

        <button
          class="btn btn-primary full-width"
          on:click={applyEdit}
          disabled={processing}
        >
          {processing ? "Processing..." : "Apply Crop & Resize"}
        </button>
      {/if}

      {#if activeTool === "bg-remove"}
        <div class="section" transition:slide>
          <h3>Background Removal</h3>
          <select bind:value={bgModel} class="input">
            <option value="u2net">U2Net (Standard)</option>
            <option value="isnet-anime">ISNet (Anime)</option>
            <option value="isnet-general-use">ISNet (General)</option>
          </select>
        </div>

        <button
          class="btn btn-primary full-width"
          on:click={removeBackground}
          disabled={removingBg || !backendReady}
        >
          {removingBg ? "Removing..." : "Remove Background"}
        </button>
      {/if}

      {#if error}
        <p class="error-text">{error}</p>
      {/if}
    {/if}
  </div>

  <!-- Canvas Area -->
  <div class="canvas-area">
    {#if file && loadedImage}
      <div
        class="canvas-container"
        bind:clientWidth={canvasContainerWidth}
        bind:clientHeight={canvasContainerHeight}
      >
        <canvas
          bind:this={mainCanvas}
          on:mousedown={handleCanvasMouseDown}
          on:mousemove={handleCanvasMouseMove}
          on:mouseup={handleCanvasMouseUp}
          on:mouseleave={handleCanvasMouseUp}
        ></canvas>
      </div>
    {:else}
      <div class="empty-state">
        <span class="icon">🖼️</span>
        <p>Upload an image to start editing</p>
      </div>
    {/if}
  </div>

  <!-- Preview & Result Panel -->
  {#if file}
    <div class="preview-panel">
      <div class="panel-header">
        <h3>Preview</h3>
      </div>

      <div class="preview-container">
        <canvas bind:this={previewCanvas}></canvas>
      </div>

      {#if resultUrl}
        <div class="result-section" transition:slide>
          <h3>Result</h3>
          <img src={resultUrl} alt="Result" class="result-img" />

          <div class="result-actions">
            <button class="btn btn-secondary" on:click={downloadResult}>
              Download
            </button>
            <button
              class="btn btn-primary"
              on:click={() => (showSaveModal = true)}
            >
              Save to Project
            </button>
          </div>
        </div>
      {/if}
    </div>
  {/if}

  <!-- Save Modal -->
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
            on:click={saveToProject}
            disabled={saving || !selectedProjectId}
          >
            {saving ? "Saving..." : "Save"}
          </button>
        </div>
      </div>
    </div>
  {/if}
</div>

<style>
  .editor-container {
    display: flex;
    height: 100%;
    overflow: hidden;
  }

  .sidebar-panel {
    width: 300px;
    background-color: var(--bg-card);
    border-right: 1px solid var(--border);
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
    overflow-y: auto;
    flex-shrink: 0;
  }

  .panel-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .panel-header h2,
  .panel-header h3 {
    margin: 0;
    font-size: 1.1rem;
  }

  .status {
    font-size: 0.75rem;
    font-weight: 600;
  }

  .status.ready {
    color: #22c55e;
  }
  .status.offline {
    color: #ef4444;
  }

  .upload-area {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 0.75rem;
    padding: 2rem;
    border: 2px dashed var(--border);
    border-radius: var(--radius);
    cursor: pointer;
    color: var(--text-muted);
    transition: all 0.2s;
  }

  .upload-area:hover {
    border-color: var(--primary);
    color: var(--primary);
  }

  .upload-area .icon {
    font-size: 2rem;
  }

  .tool-tabs {
    display: flex;
    background-color: var(--bg-input);
    border-radius: var(--radius);
    padding: 0.25rem;
  }

  .tool-tabs button {
    flex: 1;
    padding: 0.5rem;
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    border-radius: 6px;
    font-size: 0.85rem;
    transition: all 0.2s;
  }

  .tool-tabs button.active {
    background-color: var(--bg-card);
    color: var(--primary);
  }

  .section {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .section h3 {
    font-size: 0.9rem;
    margin: 0;
    color: var(--text-main);
  }

  .ratio-btns,
  .size-presets {
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem;
  }

  .ratio-btns button,
  .size-presets button {
    flex: 1;
    min-width: 45px;
    padding: 0.4rem 0.5rem;
    border: 1px solid var(--border);
    background: var(--bg-input);
    color: var(--text-muted);
    border-radius: 6px;
    cursor: pointer;
    font-size: 0.8rem;
    transition: all 0.2s;
  }

  .ratio-btns button.active,
  .size-presets button.active {
    background-color: var(--primary);
    border-color: var(--primary);
    color: white;
  }

  .custom-size {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.85rem;
    color: var(--text-muted);
  }

  .input-sm {
    width: 70px;
    padding: 0.35rem;
    font-size: 0.85rem;
  }

  .info-text {
    font-size: 0.8rem;
    color: var(--text-muted);
    margin: 0;
    line-height: 1.5;
  }

  .error-text {
    color: #ef4444;
    font-size: 0.85rem;
    margin: 0;
  }

  .btn-toggle {
    width: 100%;
    padding: 0.6rem;
    border: 1px solid var(--border);
    background-color: var(--bg-input);
    color: var(--text-muted);
    border-radius: var(--radius);
    cursor: pointer;
    font-size: 0.85rem;
    transition: all 0.2s;
    text-align: center;
  }

  .btn-toggle:hover {
    border-color: var(--primary);
  }

  .btn-toggle.active {
    background-color: rgba(139, 92, 246, 0.2);
    border-color: var(--primary);
    color: var(--primary);
  }

  .hint {
    font-size: 0.75rem;
    color: var(--text-muted);
    margin: 0.25rem 0 0 0;
    opacity: 0.7;
  }

  /* Canvas Area */
  .canvas-area {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    background-color: rgba(0, 0, 0, 0.3);
    padding: 2rem;
  }

  .canvas-container {
    max-width: 100%;
    max-height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .canvas-container canvas {
    cursor: crosshair;
    border-radius: var(--radius);
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
  }

  .empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
    color: var(--text-muted);
  }

  .empty-state .icon {
    font-size: 3rem;
    opacity: 0.5;
  }

  /* Preview Panel */
  .preview-panel {
    width: 280px;
    background-color: var(--bg-card);
    border-left: 1px solid var(--border);
    padding: 1rem;
    display: flex;
    flex-direction: column;
    gap: 1rem;
    overflow-y: auto;
  }

  .preview-container {
    background-color: var(--bg-input);
    border-radius: var(--radius);
    padding: 1rem;
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 150px;
  }

  .preview-container canvas {
    max-width: 100%;
    max-height: 200px;
    border: 1px solid var(--border);
    border-radius: 4px;
  }

  .result-section {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .result-section h3 {
    margin: 0;
    font-size: 0.95rem;
  }

  .result-img {
    max-width: 100%;
    max-height: 200px;
    border-radius: var(--radius);
    border: 1px solid var(--border);
  }

  .result-actions {
    display: flex;
    gap: 0.5rem;
  }

  .result-actions button {
    flex: 1;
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

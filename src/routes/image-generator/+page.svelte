<script>
  import { onMount } from "svelte";
  import { fade, slide } from "svelte/transition";

  let prompt =
    "A fantasy landscape with floating islands, waterfalls, and a dragon flying in the distance, digital art, 8k resolution";
  let aspectRatio = "1:1";
  let seed = null;
  let selectedModel = "";
  let availableModels = [];

  // Saving State
  let projects = [];
  let selectedProjectId = "";
  let selectedAlbumId = "";
  let albums = [];
  let showSaveModal = false;
  let saving = false;

  let generating = false;
  let generatedImage = null;
  let generatedBlob = null; // Keep blob for saving
  let error = "";
  let backendReady = false;

  // Simple session history
  let history = [];

  onMount(async () => {
    try {
      const res = await fetch("http://localhost:8280/health");
      if (res.ok) backendReady = true;

      // Fetch models
      const modelRes = await fetch("http://localhost:8280/list-models");
      if (modelRes.ok) {
        const data = await modelRes.json();
        availableModels = data.models || [];
        if (availableModels.length > 0) selectedModel = availableModels[0];
      }

      // Fetch projects
      const projRes = await fetch("http://localhost:8280/projects");
      if (projRes.ok) projects = await projRes.json();
    } catch (e) {
      console.error("Backend not available", e);
      error = "Backend server is not reachable.";
    }
  });

  // Fetch albums when project changes
  $: if (selectedProjectId) {
    fetch(`http://localhost:8280/projects/${selectedProjectId}/albums`)
      .then((res) => res.json())
      .then((data) => (albums = data))
      .catch(console.error);
  } else {
    albums = [];
    selectedAlbumId = "";
  }

  async function generateImage() {
    if (!prompt.trim()) return;

    generating = true;
    error = "";
    generatedImage = null;
    generatedBlob = null;

    try {
      const formData = new FormData();
      formData.append("prompt", prompt);
      formData.append("aspect_ratio", aspectRatio);
      if (seed) formData.append("seed", seed.toString());
      if (selectedModel) formData.append("model", selectedModel);

      const response = await fetch("http://localhost:8280/generate-image", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.detail || "Failed to generate image");
      }

      const blob = await response.blob();
      generatedBlob = blob;
      const url = URL.createObjectURL(blob);

      generatedImage = url;
      history = [
        { url, prompt, aspectRatio, model: selectedModel },
        ...history,
      ];
    } catch (err) {
      console.error(err);
      error = err.message;
    } finally {
      generating = false;
    }
  }

  async function saveToProject() {
    if (!selectedProjectId || !generatedBlob) return;

    saving = true;
    try {
      const formData = new FormData();
      formData.append("project_id", selectedProjectId);
      if (selectedAlbumId) formData.append("album_id", selectedAlbumId);
      formData.append("asset_type", "image");

      // Create a filename
      const filename = `gen_${Date.now()}.png`;
      formData.append("file", generatedBlob, filename);

      // Metadata
      const meta = {
        prompt,
        aspectRatio,
        seed,
        model: selectedModel,
        source: "image-generator",
      };
      formData.append("metadata", JSON.stringify(meta));

      const res = await fetch("http://localhost:8280/save-asset", {
        method: "POST",
        body: formData,
      });

      if (!res.ok) throw new Error("Failed to save asset");

      showSaveModal = false;
      alert("Saved to project!");
    } catch (e) {
      console.error(e);
      error = "Failed to save to project";
    } finally {
      saving = false;
    }
  }

  function downloadImage(url) {
    const a = document.createElement("a");
    a.href = url;
    a.download = `gen_${Date.now()}.png`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }
</script>

<div class="generator-container">
  <div class="sidebar">
    <div class="panel-header">
      <h2>Image Generator</h2>
      {#if !backendReady && !error}
        <span class="status connecting">● Connecting</span>
      {:else if backendReady}
        <span class="status ready">● Ready</span>
      {:else}
        <span class="status error">● Offline</span>
      {/if}
    </div>

    <div class="control-group">
      <label for="prompt">Prompt</label>
      <textarea
        id="prompt"
        bind:value={prompt}
        rows="6"
        placeholder="Describe your image..."
      ></textarea>
    </div>

    <div class="control-group">
      <label>Model</label>
      {#if availableModels.length > 0}
        <select bind:value={selectedModel} class="input">
          {#each availableModels as model}
            <option value={model}>{model}</option>
          {/each}
        </select>
      {:else}
        <p class="text-muted text-sm">No models found in ComfyUI</p>
      {/if}
    </div>

    <div class="control-group">
      <label>Aspect Ratio</label>
      <div class="ratio-selector">
        <button
          class:active={aspectRatio === "1:1"}
          on:click={() => (aspectRatio = "1:1")}
        >
          <span class="icon">⬜</span> 1:1
        </button>
        <button
          class:active={aspectRatio === "16:9"}
          on:click={() => (aspectRatio = "16:9")}
        >
          <span class="icon">▭</span> 16:9
        </button>
        <button
          class:active={aspectRatio === "9:16"}
          on:click={() => (aspectRatio = "9:16")}
        >
          <span class="icon">▯</span> 9:16
        </button>
      </div>
    </div>

    <div class="control-group">
      <label for="seed">Seed (Optional)</label>
      <input type="number" id="seed" bind:value={seed} placeholder="Random" />
    </div>

    <button
      class="btn btn-primary full-width"
      on:click={generateImage}
      disabled={generating || !backendReady}
    >
      {#if generating}
        Generating...
      {:else}
        Generate Image
      {/if}
    </button>

    {#if error}
      <div class="error-msg" transition:slide>
        {error}
      </div>
    {/if}
  </div>

  <div class="main-view">
    {#if generating}
      <div class="loading-overlay" transition:fade>
        <div class="spinner"></div>
        <p>Dreaming up your image...</p>
        <small>This may take a few seconds depending on your GPU.</small>
      </div>
    {/if}

    {#if generatedImage}
      <div class="result-view" transition:fade>
        <img src={generatedImage} alt="Generated Result" />
        <div class="result-actions">
          <button
            class="btn btn-secondary"
            on:click={() => downloadImage(generatedImage)}
          >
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
    {:else if !generating}
      <div class="placeholder">
        <span class="icon">✨</span>
        <h3>Ready to Create</h3>
        <p>Enter a prompt and click Generate to start.</p>
      </div>
    {/if}

    <!-- SAVE MODAL -->
    {#if showSaveModal}
      <div class="modal-overlay" transition:fade>
        <div class="modal">
          <h3>Save to Project</h3>

          <div class="control-group">
            <label>Project</label>
            <select bind:value={selectedProjectId} class="input">
              <option value="" disabled>Select Project</option>
              {#each projects as p}
                <option value={p.id}>{p.name}</option>
              {/each}
            </select>
          </div>

          {#if selectedProjectId}
            <div class="control-group">
              <label>Album (Optional)</label>
              <select bind:value={selectedAlbumId} class="input">
                <option value="">None (Root)</option>
                {#each albums as a}
                  <option value={a.id}>{a.name}</option>
                {/each}
              </select>
            </div>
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

  {#if history.length > 0}
    <div class="history-bar">
      <h3>Session History</h3>
      <div class="history-grid">
        {#each history as item}
          <div
            class="history-item"
            on:click={() => (generatedImage = item.url)}
          >
            <img src={item.url} alt="History" />
          </div>
        {/each}
      </div>
    </div>
  {/if}
</div>

<style>
  .generator-container {
    display: grid;
    grid-template-columns: 320px 1fr;
    grid-template-rows: 1fr auto;
    height: 100%;
    gap: 0;
    overflow: hidden;
  }

  .sidebar {
    background-color: var(--bg-card);
    border-right: 1px solid var(--border);
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    gap: 1.5rem;
    grid-row: 1 / -1;
  }

  .panel-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .panel-header h2 {
    font-size: 1.1rem;
    margin: 0;
  }

  .status {
    font-size: 0.75rem;
    font-weight: 600;
    text-transform: uppercase;
  }
  .status.ready {
    color: #22c55e;
  }
  .status.connecting {
    color: var(--accent);
  }
  .status.error {
    color: #ef4444;
  }

  .control-group {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .control-group label {
    font-size: 0.9rem;
    color: var(--text-muted);
  }

  textarea {
    background-color: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 0.75rem;
    color: var(--text-main);
    resize: vertical;
    font-family: inherit;
  }

  textarea:focus {
    outline: none;
    border-color: var(--primary);
  }

  .ratio-selector {
    display: flex;
    gap: 0.5rem;
  }

  .ratio-selector button {
    flex: 1;
    background-color: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 0.5rem;
    color: var(--text-muted);
    cursor: pointer;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.25rem;
    font-size: 0.8rem;
    transition: all 0.2s;
  }

  .ratio-selector button.active {
    background-color: rgba(139, 92, 246, 0.1);
    border-color: var(--primary);
    color: var(--primary);
  }

  .ratio-selector .icon {
    font-size: 1.2rem;
  }

  .full-width {
    width: 100%;
    margin-top: 1rem;
  }

  .main-view {
    position: relative;
    background-color: #000;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
    padding: 2rem;
  }

  .placeholder {
    text-align: center;
    color: var(--text-muted);
  }

  .placeholder .icon {
    font-size: 3rem;
    display: block;
    margin-bottom: 1rem;
  }

  .result-view {
    width: 100%;
    height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 1rem;
  }

  .result-view img {
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
    border-radius: 4px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
  }

  .result-actions {
    display: flex;
    gap: 1rem;
  }

  .loading-overlay {
    position: absolute;
    inset: 0;
    background-color: rgba(0, 0, 0, 0.8);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    z-index: 10;
    color: white;
    gap: 1rem;
  }

  .spinner {
    width: 50px;
    height: 50px;
    border: 4px solid rgba(255, 255, 255, 0.1);
    border-top-color: var(--primary);
    border-radius: 50%;
    animation: spin 1s linear infinite;
  }

  .history-bar {
    grid-column: 2;
    background-color: var(--bg-input);
    padding: 1rem;
    border-top: 1px solid var(--border);
    height: 150px;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .history-bar h3 {
    font-size: 0.9rem;
    margin: 0;
    color: var(--text-muted);
  }

  .history-grid {
    display: flex;
    gap: 0.5rem;
    overflow-x: auto;
    height: 100%;
    padding-bottom: 0.5rem;
  }

  .history-item {
    height: 100%;
    aspect-ratio: 1;
    border-radius: var(--radius);
    overflow: hidden;
    cursor: pointer;
    border: 2px solid transparent;
    transition: all 0.2s;
    flex-shrink: 0;
  }

  .history-item:hover {
    border-color: var(--primary);
  }

  .history-item img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  .error-msg {
    color: #ef4444;
    font-size: 0.9rem;
    background-color: rgba(239, 68, 68, 0.1);
    padding: 0.75rem;
    border-radius: var(--radius);
  }

  .modal-overlay {
    position: absolute;
    inset: 0;
    background-color: rgba(0, 0, 0, 0.8);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 20;
  }

  .modal {
    background-color: var(--bg-card);
    padding: 1.5rem;
    border-radius: var(--radius);
    width: 400px;
    display: flex;
    flex-direction: column;
    gap: 1.5rem;
    border: 1px solid var(--border);
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.5);
  }

  .modal h3 {
    margin: 0;
    font-size: 1.2rem;
  }

  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 1rem;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
</style>

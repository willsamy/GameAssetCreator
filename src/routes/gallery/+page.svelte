<script>
  import { onMount } from "svelte";
  import { fade, scale, slide } from "svelte/transition";
  import { quintOut } from "svelte/easing";
  import { crossfade } from "svelte/transition";

  const [send, receive] = crossfade({
    duration: 400,
    easing: quintOut,
    fallback: scale,
  });

  /** @type {{id: number, name: string, description?: string, updated_at: string}[]} */
  let projects = [];
  /** @type {{id: number, name: string}|null} */
  let selectedProject = null;
  /** @type {{id: number, name: string}[]} */
  let albums = [];
  /** @type {{id: number, filename: string, path: string, type: string, album_id?: number, metadata?: any}[]} */
  let assets = [];
  let loading = false;
  /** @type {number|null} */
  let selectedAlbumId = null;

  // UI State
  let viewMode = "grid"; // 'grid' | 'list'
  /** @type {{id: number, filename: string, path: string, type: string}|null} */
  let lightboxAsset = null;

  // Selection State
  /** @type {Set<number>} */
  let selectedAssets = new Set();
  let selectMode = false;

  // Modals
  let showNewProjectModal = false;
  let newProjectName = "";
  let showNewAlbumModal = false;
  let newAlbumName = "";
  let showDeleteProjectConfirm = false;
  let showDeleteAlbumConfirm = null;
  let showMoveModal = false;
  let showDeleteConfirm = null;

  // Context Menu
  /** @type {{x: number, y: number, asset: any}|null} */
  let contextMenu = null;

  $: filteredAssets = selectedAlbumId
    ? assets.filter((a) => a.album_id === selectedAlbumId)
    : assets;

  $: selectedCount = selectedAssets.size;

  onMount(async () => {
    await fetchProjects();
    document.addEventListener("click", closeContextMenu);
    return () => document.removeEventListener("click", closeContextMenu);
  });

  function closeContextMenu() {
    contextMenu = null;
  }

  async function fetchProjects() {
    try {
      const res = await fetch("http://localhost:8280/projects");
      if (res.ok) projects = await res.json();
    } catch (e) {
      console.error(e);
    }
  }

  async function openProject(project) {
    selectedProject = project;
    loading = true;
    selectedAlbumId = null;
    selectedAssets = new Set();
    selectMode = false;
    try {
      const [albumsRes, assetsRes] = await Promise.all([
        fetch(`http://localhost:8280/projects/${project.id}/albums`),
        fetch(`http://localhost:8280/projects/${project.id}/assets`),
      ]);
      if (albumsRes.ok) albums = await albumsRes.json();
      if (assetsRes.ok) assets = await assetsRes.json();
    } catch (e) {
      console.error(e);
    } finally {
      loading = false;
    }
  }

  async function createProject() {
    if (!newProjectName.trim()) return;
    const formData = new FormData();
    formData.append("name", newProjectName);
    const res = await fetch("http://localhost:8280/projects", {
      method: "POST",
      body: formData,
    });
    if (res.ok) {
      await fetchProjects();
      showNewProjectModal = false;
      newProjectName = "";
    }
  }

  async function deleteProject() {
    if (!selectedProject) return;
    try {
      const res = await fetch(
        `http://localhost:8280/projects/${selectedProject.id}`,
        { method: "DELETE" },
      );
      if (res.ok) {
        closeProject();
        await fetchProjects();
        showDeleteProjectConfirm = false;
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function createAlbum() {
    if (!newAlbumName.trim() || !selectedProject) return;
    const formData = new FormData();
    formData.append("name", newAlbumName);
    const res = await fetch(
      `http://localhost:8280/projects/${selectedProject.id}/albums`,
      { method: "POST", body: formData },
    );
    if (res.ok) {
      const albumsRes = await fetch(
        `http://localhost:8280/projects/${selectedProject.id}/albums`,
      );
      if (albumsRes.ok) albums = await albumsRes.json();
      showNewAlbumModal = false;
      newAlbumName = "";
    }
  }

  async function deleteAlbum(albumId) {
    try {
      const res = await fetch(`http://localhost:8280/albums/${albumId}`, {
        method: "DELETE",
      });
      if (res.ok) {
        albums = albums.filter((a) => a.id !== albumId);
        assets = assets.filter((a) => a.album_id !== albumId);
        if (selectedAlbumId === albumId) selectedAlbumId = null;
        showDeleteAlbumConfirm = null;
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function deleteAsset(asset) {
    try {
      const res = await fetch(`http://localhost:8280/assets/${asset.id}`, {
        method: "DELETE",
      });
      if (res.ok) {
        assets = assets.filter((a) => a.id !== asset.id);
        selectedAssets.delete(asset.id);
        selectedAssets = selectedAssets;
        showDeleteConfirm = null;
        if (lightboxAsset?.id === asset.id) lightboxAsset = null;
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function bulkDeleteAssets() {
    if (selectedAssets.size === 0) return;
    try {
      const formData = new FormData();
      [...selectedAssets].forEach((id) =>
        formData.append("asset_ids", id.toString()),
      );
      const res = await fetch("http://localhost:8280/assets/bulk", {
        method: "DELETE",
        body: formData,
      });
      if (res.ok) {
        assets = assets.filter((a) => !selectedAssets.has(a.id));
        selectedAssets = new Set();
        selectMode = false;
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function duplicateAsset(asset) {
    try {
      const formData = new FormData();
      formData.append("asset_ids", asset.id.toString());
      const res = await fetch("http://localhost:8280/assets/duplicate", {
        method: "POST",
        body: formData,
      });
      if (res.ok) {
        await openProject(selectedProject);
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function bulkDuplicateAssets() {
    if (selectedAssets.size === 0) return;
    try {
      const formData = new FormData();
      [...selectedAssets].forEach((id) =>
        formData.append("asset_ids", id.toString()),
      );
      const res = await fetch("http://localhost:8280/assets/duplicate", {
        method: "POST",
        body: formData,
      });
      if (res.ok) {
        await openProject(selectedProject);
        selectedAssets = new Set();
        selectMode = false;
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function moveAssets(targetAlbumId) {
    if (selectedAssets.size === 0) return;
    try {
      const formData = new FormData();
      [...selectedAssets].forEach((id) =>
        formData.append("asset_ids", id.toString()),
      );
      if (targetAlbumId !== null) {
        formData.append("target_album_id", targetAlbumId.toString());
      }
      const res = await fetch("http://localhost:8280/assets/move", {
        method: "PATCH",
        body: formData,
      });
      if (res.ok) {
        await openProject(selectedProject);
        selectedAssets = new Set();
        selectMode = false;
        showMoveModal = false;
      }
    } catch (e) {
      console.error(e);
    }
  }

  function downloadAsset(asset) {
    const url = getAssetUrl(asset.path);
    const a = document.createElement("a");
    a.href = url;
    a.download = asset.filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }

  function closeProject() {
    selectedProject = null;
    albums = [];
    assets = [];
    selectedAssets = new Set();
    selectMode = false;
  }

  function getAssetUrl(path) {
    return `http://localhost:8280/files/${path}`;
  }

  function toggleSelect(assetId) {
    if (selectedAssets.has(assetId)) {
      selectedAssets.delete(assetId);
    } else {
      selectedAssets.add(assetId);
    }
    selectedAssets = selectedAssets;
  }

  function selectAll() {
    filteredAssets.forEach((a) => selectedAssets.add(a.id));
    selectedAssets = selectedAssets;
  }

  function deselectAll() {
    selectedAssets = new Set();
  }

  function openContextMenu(e, asset) {
    e.preventDefault();
    e.stopPropagation();
    contextMenu = { x: e.clientX, y: e.clientY, asset };
  }
</script>

<div class="gallery-container">
  {#if !selectedProject}
    <!-- PROJECTS LIST -->
    <section in:fade>
      <div class="section-header">
        <h2>My Projects</h2>
        <button
          class="btn btn-primary"
          on:click={() => (showNewProjectModal = true)}
        >
          + New Project
        </button>
      </div>

      <div class="projects-grid">
        {#each projects as project}
          <button class="project-card" on:click={() => openProject(project)}>
            <div class="icon">📁</div>
            <div class="info">
              <h3>{project.name}</h3>
              <p>{project.description || "No description"}</p>
            </div>
            <span class="date"
              >{new Date(project.updated_at).toLocaleDateString()}</span
            >
          </button>
        {:else}
          <div class="empty-state">
            <p>No projects yet. Create one to start organizing your assets!</p>
          </div>
        {/each}
      </div>
    </section>
  {:else}
    <!-- PROJECT DETAIL -->
    <section in:fade class="project-view">
      <div class="breadcrumb">
        <button class="back-btn" on:click={closeProject}>← Projects</button>
        <span class="separator">/</span>
        <span class="current">{selectedProject.name}</span>
        <button
          class="btn btn-danger btn-sm"
          on:click={() => (showDeleteProjectConfirm = true)}
          >🗑️ Delete Project</button
        >
      </div>

      <div class="project-content">
        <!-- Sidebar: Albums -->
        <aside class="albums-sidebar">
          <div class="sidebar-header">
            <h3>Albums</h3>
            <button class="btn-icon" on:click={() => (showNewAlbumModal = true)}
              >+</button
            >
          </div>

          {#if showNewAlbumModal}
            <div class="inline-form small" transition:scale>
              <input
                type="text"
                bind:value={newAlbumName}
                placeholder="Album Name"
                class="input"
              />
              <button class="btn btn-xs btn-primary" on:click={createAlbum}
                >Add</button
              >
            </div>
          {/if}

          <ul class="album-list">
            <li
              class:active={selectedAlbumId === null}
              on:click={() => (selectedAlbumId = null)}
            >
              All Assets ({assets.length})
            </li>
            {#each albums as album}
              <li
                class:active={selectedAlbumId === album.id}
                on:click={() => (selectedAlbumId = album.id)}
              >
                <span>{album.name}</span>
                <button
                  class="btn-xs btn-danger"
                  on:click|stopPropagation={() =>
                    (showDeleteAlbumConfirm = album.id)}>×</button
                >
              </li>
            {/each}
          </ul>
        </aside>

        <!-- Main: Assets Area -->
        <main class="assets-area">
          <div class="toolbar">
            <div class="toolbar-left">
              <label class="select-toggle">
                <input type="checkbox" bind:checked={selectMode} />
                Select Mode
              </label>
              {#if selectMode && selectedCount > 0}
                <span class="selection-info">
                  {selectedCount} selected
                  <button class="btn-link" on:click={selectAll}>All</button>
                  <button class="btn-link" on:click={deselectAll}>None</button>
                </span>
              {/if}
            </div>

            <div class="toolbar-right">
              {#if selectMode && selectedCount > 0}
                <div class="bulk-actions" transition:slide>
                  <button
                    class="btn btn-sm"
                    on:click={() => (showMoveModal = true)}>📂 Move</button
                  >
                  <button class="btn btn-sm" on:click={bulkDuplicateAssets}
                    >📋 Duplicate</button
                  >
                  <button
                    class="btn btn-sm btn-danger"
                    on:click={bulkDeleteAssets}>🗑️ Delete</button
                  >
                </div>
              {/if}

              <div class="view-toggles">
                <button
                  class:active={viewMode === "grid"}
                  on:click={() => (viewMode = "grid")}>⊞</button
                >
                <button
                  class:active={viewMode === "list"}
                  on:click={() => (viewMode = "list")}>☰</button
                >
              </div>
              <span class="count">{filteredAssets.length} items</span>
            </div>
          </div>

          {#if loading}
            <div class="loading">Loading assets...</div>
          {:else if filteredAssets.length === 0}
            <div class="empty-state">
              <p>
                No assets in this {selectedAlbumId ? "album" : "project"} yet.
              </p>
              <small
                >Use the tools (Generator, Extractor) to create and save assets
                here.</small
              >
            </div>
          {:else}
            <div class="assets-container" class:list-mode={viewMode === "list"}>
              {#each filteredAssets as asset (asset.id)}
                <div
                  class="asset-card"
                  class:selected={selectedAssets.has(asset.id)}
                  on:click={() =>
                    selectMode
                      ? toggleSelect(asset.id)
                      : (lightboxAsset = asset)}
                  on:contextmenu={(e) => openContextMenu(e, asset)}
                >
                  {#if selectMode}
                    <div
                      class="checkbox"
                      on:click|stopPropagation={() => toggleSelect(asset.id)}
                    >
                      {selectedAssets.has(asset.id) ? "☑" : "☐"}
                    </div>
                  {/if}

                  <div class="asset-preview">
                    {#if asset.type === "image"}
                      <img src={getAssetUrl(asset.path)} alt={asset.filename} />
                    {:else}
                      <div class="file-icon">
                        {asset.type === "archive" ? "📦" : "📄"}
                      </div>
                    {/if}

                    {#if !selectMode}
                      <div class="overlay-actions">
                        <button
                          class="action-btn"
                          on:click|stopPropagation={() => downloadAsset(asset)}
                          title="Download">⬇</button
                        >
                        <button
                          class="action-btn"
                          on:click|stopPropagation={() => duplicateAsset(asset)}
                          title="Duplicate">📋</button
                        >
                        <button
                          class="action-btn"
                          on:click|stopPropagation={() =>
                            (showDeleteConfirm = asset)}
                          title="Delete">🗑️</button
                        >
                      </div>
                    {/if}
                  </div>

                  <div class="asset-info">
                    <span class="filename">{asset.filename}</span>
                    <span class="type">{asset.type}</span>
                  </div>
                </div>
              {/each}
            </div>
          {/if}
        </main>
      </div>
    </section>
  {/if}

  <!-- Context Menu -->
  {#if contextMenu}
    <div
      class="context-menu"
      style="left: {contextMenu.x}px; top: {contextMenu.y}px"
      transition:scale={{ duration: 150 }}
    >
      <button
        on:click={() => {
          lightboxAsset = contextMenu.asset;
          contextMenu = null;
        }}>👁️ View</button
      >
      <button
        on:click={() => {
          downloadAsset(contextMenu.asset);
          contextMenu = null;
        }}>⬇ Download</button
      >
      <button
        on:click={() => {
          duplicateAsset(contextMenu.asset);
          contextMenu = null;
        }}>📋 Duplicate</button
      >
      <hr />
      <button
        class="danger"
        on:click={() => {
          showDeleteConfirm = contextMenu.asset;
          contextMenu = null;
        }}>🗑️ Delete</button
      >
    </div>
  {/if}

  <!-- Lightbox -->
  {#if lightboxAsset}
    <div
      class="lightbox"
      transition:fade
      on:click={() => (lightboxAsset = null)}
    >
      <div class="lightbox-content" on:click|stopPropagation>
        {#if lightboxAsset.type === "image"}
          <img
            src={getAssetUrl(lightboxAsset.path)}
            alt={lightboxAsset.filename}
            in:receive={{ key: lightboxAsset.id }}
            out:send={{ key: lightboxAsset.id }}
          />
        {:else}
          <div class="file-preview">
            <span class="icon"
              >{lightboxAsset.type === "archive" ? "📦" : "📄"}</span
            >
            <span>{lightboxAsset.filename}</span>
          </div>
        {/if}
        <div class="lightbox-actions">
          <button class="btn" on:click={() => downloadAsset(lightboxAsset)}
            >Download</button
          >
          <button class="btn btn-danger" on:click={() => (lightboxAsset = null)}
            >Close</button
          >
        </div>
      </div>
    </div>
  {/if}

  <!-- Delete Asset Confirm -->
  {#if showDeleteConfirm}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>Delete Asset?</h3>
        <p>Are you sure you want to delete "{showDeleteConfirm.filename}"?</p>
        <div class="modal-actions">
          <button class="btn" on:click={() => (showDeleteConfirm = null)}
            >Cancel</button
          >
          <button
            class="btn btn-danger"
            on:click={() => deleteAsset(showDeleteConfirm)}>Delete</button
          >
        </div>
      </div>
    </div>
  {/if}

  <!-- Delete Project Confirm -->
  {#if showDeleteProjectConfirm}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>Delete Project?</h3>
        <p>
          This will delete ALL albums and assets in "{selectedProject?.name}".
          This cannot be undone!
        </p>
        <div class="modal-actions">
          <button
            class="btn"
            on:click={() => (showDeleteProjectConfirm = false)}>Cancel</button
          >
          <button class="btn btn-danger" on:click={deleteProject}
            >Delete Project</button
          >
        </div>
      </div>
    </div>
  {/if}

  <!-- Delete Album Confirm -->
  {#if showDeleteAlbumConfirm}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>Delete Album?</h3>
        <p>This will delete all assets in this album. Continue?</p>
        <div class="modal-actions">
          <button class="btn" on:click={() => (showDeleteAlbumConfirm = null)}
            >Cancel</button
          >
          <button
            class="btn btn-danger"
            on:click={() => deleteAlbum(showDeleteAlbumConfirm)}
            >Delete Album</button
          >
        </div>
      </div>
    </div>
  {/if}

  <!-- Move Modal -->
  {#if showMoveModal}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>Move {selectedCount} assets to:</h3>
        <div class="album-options">
          <button class="album-option" on:click={() => moveAssets(null)}>
            📁 Root (No Album)
          </button>
          {#each albums as album}
            <button class="album-option" on:click={() => moveAssets(album.id)}>
              📂 {album.name}
            </button>
          {/each}
        </div>
        <button class="btn" on:click={() => (showMoveModal = false)}
          >Cancel</button
        >
      </div>
    </div>
  {/if}

  <!-- New Project Modal -->
  {#if showNewProjectModal}
    <div class="modal-overlay" transition:fade>
      <div class="modal">
        <h3>New Project</h3>
        <input
          type="text"
          bind:value={newProjectName}
          placeholder="Project Name"
          class="input"
        />
        <div class="modal-actions">
          <button class="btn" on:click={() => (showNewProjectModal = false)}
            >Cancel</button
          >
          <button class="btn btn-primary" on:click={createProject}
            >Create</button
          >
        </div>
      </div>
    </div>
  {/if}
</div>

<style>
  .gallery-container {
    padding: 1rem;
    height: 100%;
    overflow-y: auto;
  }

  .section-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 1.5rem;
  }

  .projects-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 1rem;
  }

  .project-card {
    display: flex;
    align-items: center;
    gap: 1rem;
    padding: 1rem;
    background-color: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    cursor: pointer;
    transition: all 0.2s;
    text-align: left;
  }

  .project-card:hover {
    border-color: var(--primary);
    transform: translateY(-2px);
  }

  .project-card .icon {
    font-size: 2rem;
  }

  .project-card .info {
    flex: 1;
  }

  .project-card h3 {
    margin: 0;
    font-size: 1rem;
  }

  .project-card p {
    margin: 0;
    font-size: 0.8rem;
    color: var(--text-muted);
  }

  .project-card .date {
    font-size: 0.75rem;
    color: var(--text-muted);
  }

  .breadcrumb {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 1rem;
  }

  .back-btn {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 0.9rem;
  }

  .separator {
    color: var(--text-muted);
  }

  .current {
    font-weight: 600;
    flex: 1;
  }

  .project-content {
    display: flex;
    gap: 1.5rem;
    height: calc(100% - 50px);
  }

  .albums-sidebar {
    width: 200px;
    flex-shrink: 0;
    background-color: var(--bg-card);
    border-radius: var(--radius);
    padding: 1rem;
  }

  .sidebar-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.75rem;
  }

  .sidebar-header h3 {
    margin: 0;
    font-size: 0.9rem;
  }

  .album-list {
    list-style: none;
    padding: 0;
    margin: 0;
  }

  .album-list li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.5rem;
    border-radius: 4px;
    cursor: pointer;
    font-size: 0.85rem;
    color: var(--text-muted);
  }

  .album-list li:hover {
    background-color: rgba(255, 255, 255, 0.05);
  }

  .album-list li.active {
    background-color: rgba(139, 92, 246, 0.1);
    color: var(--primary);
  }

  .assets-area {
    flex: 1;
    display: flex;
    flex-direction: column;
  }

  .toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 1rem;
    padding: 0.5rem;
    background-color: var(--bg-card);
    border-radius: var(--radius);
  }

  .toolbar-left,
  .toolbar-right {
    display: flex;
    align-items: center;
    gap: 0.75rem;
  }

  .select-toggle {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.85rem;
    cursor: pointer;
  }

  .selection-info {
    font-size: 0.85rem;
    color: var(--primary);
  }

  .btn-link {
    background: none;
    border: none;
    color: var(--primary);
    cursor: pointer;
    font-size: 0.8rem;
    text-decoration: underline;
  }

  .bulk-actions {
    display: flex;
    gap: 0.5rem;
  }

  .view-toggles {
    display: flex;
    background-color: var(--bg-input);
    border-radius: 4px;
  }

  .view-toggles button {
    padding: 0.35rem 0.6rem;
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 1rem;
  }

  .view-toggles button.active {
    background-color: var(--primary);
    color: white;
    border-radius: 4px;
  }

  .count {
    font-size: 0.8rem;
    color: var(--text-muted);
  }

  .assets-container {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 1rem;
    flex: 1;
    overflow-y: auto;
  }

  .assets-container.list-mode {
    grid-template-columns: 1fr;
  }

  .assets-container.list-mode .asset-card {
    flex-direction: row;
    height: auto;
  }

  .assets-container.list-mode .asset-preview {
    width: 80px;
    height: 80px;
    flex-shrink: 0;
  }

  .asset-card {
    position: relative;
    background-color: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    cursor: pointer;
    transition: all 0.2s;
    display: flex;
    flex-direction: column;
  }

  .asset-card:hover {
    border-color: var(--primary);
  }

  .asset-card.selected {
    border-color: var(--primary);
    box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.3);
  }

  .checkbox {
    position: absolute;
    top: 0.5rem;
    left: 0.5rem;
    font-size: 1.25rem;
    z-index: 10;
    background-color: rgba(0, 0, 0, 0.5);
    border-radius: 4px;
    padding: 0.1rem 0.3rem;
  }

  .asset-preview {
    position: relative;
    aspect-ratio: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    background-color: rgba(0, 0, 0, 0.2);
    overflow: hidden;
  }

  .asset-preview img {
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
  }

  .file-icon {
    font-size: 3rem;
    opacity: 0.7;
  }

  .overlay-actions {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.5rem;
    background-color: rgba(0, 0, 0, 0.7);
    opacity: 0;
    transition: opacity 0.2s;
  }

  .asset-card:hover .overlay-actions {
    opacity: 1;
  }

  .action-btn {
    padding: 0.5rem;
    border: none;
    background-color: rgba(255, 255, 255, 0.1);
    border-radius: 50%;
    cursor: pointer;
    font-size: 1rem;
    transition: all 0.2s;
  }

  .action-btn:hover {
    background-color: var(--primary);
  }

  .asset-info {
    padding: 0.5rem;
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
  }

  .filename {
    font-size: 0.75rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .type {
    font-size: 0.7rem;
    color: var(--text-muted);
  }

  /* Context Menu */
  .context-menu {
    position: fixed;
    background-color: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
    z-index: 1000;
    min-width: 150px;
  }

  .context-menu button {
    display: block;
    width: 100%;
    padding: 0.6rem 1rem;
    border: none;
    background: none;
    text-align: left;
    cursor: pointer;
    color: var(--text-main);
    font-size: 0.85rem;
  }

  .context-menu button:hover {
    background-color: rgba(255, 255, 255, 0.05);
  }

  .context-menu button.danger {
    color: #ef4444;
  }

  .context-menu hr {
    border: none;
    border-top: 1px solid var(--border);
    margin: 0;
  }

  /* Lightbox */
  .lightbox {
    position: fixed;
    inset: 0;
    background-color: rgba(0, 0, 0, 0.9);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 500;
  }

  .lightbox-content {
    max-width: 90vw;
    max-height: 90vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
  }

  .lightbox-content img {
    max-width: 100%;
    max-height: 80vh;
    border-radius: var(--radius);
  }

  .lightbox-actions {
    display: flex;
    gap: 0.5rem;
  }

  .file-preview {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1rem;
    padding: 2rem;
    background-color: var(--bg-card);
    border-radius: var(--radius);
  }

  .file-preview .icon {
    font-size: 4rem;
  }

  /* Modals */
  .modal-overlay {
    position: fixed;
    inset: 0;
    background-color: rgba(0, 0, 0, 0.8);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 600;
  }

  .modal {
    background-color: var(--bg-card);
    padding: 1.5rem;
    border-radius: var(--radius);
    max-width: 400px;
    width: 90%;
    border: 1px solid var(--border);
  }

  .modal h3 {
    margin: 0 0 1rem 0;
  }

  .modal p {
    margin: 0 0 1rem 0;
    color: var(--text-muted);
  }

  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
    margin-top: 1rem;
  }

  .album-options {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    margin-bottom: 1rem;
  }

  .album-option {
    padding: 0.75rem;
    border: 1px solid var(--border);
    background-color: var(--bg-input);
    border-radius: var(--radius);
    cursor: pointer;
    text-align: left;
    font-size: 0.9rem;
  }

  .album-option:hover {
    border-color: var(--primary);
  }

  .inline-form {
    display: flex;
    gap: 0.5rem;
    margin-bottom: 0.75rem;
  }

  .inline-form.small input {
    flex: 1;
    padding: 0.35rem;
    font-size: 0.85rem;
  }

  .empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 3rem;
    text-align: center;
    color: var(--text-muted);
  }

  .loading {
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 3rem;
    color: var(--text-muted);
  }

  .btn-icon {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 1.25rem;
  }

  .btn-xs {
    font-size: 0.75rem;
    padding: 0.2rem 0.4rem;
  }

  .btn-sm {
    font-size: 0.8rem;
    padding: 0.35rem 0.6rem;
  }

  .btn-danger {
    background-color: #ef4444;
    color: white;
    border-color: #ef4444;
  }
</style>

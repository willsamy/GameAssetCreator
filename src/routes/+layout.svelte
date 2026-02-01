<script>
  import "./app.css";
  import { page } from "$app/stores";

  const navItems = [
    { href: "/", label: "Dashboard", icon: "🏠" },
    { href: "/editor", label: "Editor", icon: "✏️" },
    { href: "/image-generator", label: "Generator", icon: "🎨" },
    { href: "/frame-extractor", label: "Frame Extractor", icon: "🎞️" },
    { href: "/gallery", label: "Gallery", icon: "📁" },
  ];
</script>

<div class="app-container">
  <aside class="sidebar">
    <div class="logo">
      <h1>GameAsset<span>Creator</span></h1>
    </div>
    <nav>
      {#each navItems as item}
        <a href={item.href} class:active={$page.url.pathname === item.href}>
          <span class="icon">{item.icon}</span>
          <span class="label">{item.label}</span>
        </a>
      {/each}
    </nav>

    <div class="user-profile">
      <div class="avatar">U</div>
      <div class="info">
        <span class="name">User</span>
        <span class="role">Pro Plan</span>
      </div>
    </div>
  </aside>

  <main class="content">
    <slot />
  </main>
</div>

<style>
  .app-container {
    display: flex;
    height: 100vh;
  }

  .sidebar {
    width: 260px;
    background-color: var(--bg-sidebar);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    padding: 1.5rem;
    flex-shrink: 0;
  }

  .logo h1 {
    font-size: 1.25rem;
    font-weight: 700;
    margin-bottom: 2rem;
    color: var(--text-main);
    display: flex;
    align-items: center;
    gap: 0.25rem;
  }

  .logo span {
    color: var(--primary);
  }

  nav {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    flex: 1;
  }

  nav a {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.75rem 1rem;
    border-radius: var(--radius);
    color: var(--text-muted);
    transition: all 0.2s;
    text-decoration: none;
  }

  nav a:hover {
    background-color: rgba(255, 255, 255, 0.05);
    color: var(--text-main);
  }

  nav a.active {
    background-color: rgba(139, 92, 246, 0.1);
    color: var(--primary);
    font-weight: 500;
  }

  .user-profile {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding-top: 1rem;
    border-top: 1px solid var(--border);
  }

  .avatar {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: linear-gradient(135deg, var(--accent), var(--primary));
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 600;
    color: white;
  }

  .info {
    display: flex;
    flex-direction: column;
  }

  .name {
    font-size: 0.9rem;
    font-weight: 500;
  }

  .role {
    font-size: 0.75rem;
    color: var(--text-muted);
  }

  .content {
    flex: 1;
    overflow-y: auto;
    padding: 2rem;
    background: radial-gradient(
      circle at top right,
      rgba(139, 92, 246, 0.05),
      transparent 40%
    );
    position: relative;
  }
</style>

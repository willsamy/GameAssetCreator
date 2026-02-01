<script>
  const tools = [
    { title: 'Background Remover', desc: 'Remove backgrounds instantly with AI', href: '/background-remover', icon: '✂️', color: '#ef4444' },
    { title: 'Image Generator', desc: 'Create assets with Nano Banana & Flux 2', href: '/image-generator', icon: '🎨', color: '#8b5cf6' },
    { title: 'Frame Extractor', desc: 'Extract animation frames from videos', href: '/frame-extractor', icon: '🎞️', color: '#06b6d4' },
    { title: 'Asset Gallery', desc: 'Manage your albums and projects', href: '/gallery', icon: '📁', color: '#f59e0b' }
  ];
</script>

<div class="dashboard">
  <header>
    <h1>Welcome back, Creator</h1>
    <p>What would you like to create today?</p>
  </header>
  
  <div class="tools-grid">
    {#each tools as tool}
      <a href={tool.href} class="tool-card">
        <div class="icon-wrapper" style="background-color: {tool.color}20; color: {tool.color}">
          {tool.icon}
        </div>
        <h3>{tool.title}</h3>
        <p>{tool.desc}</p>
        <div class="arrow">→</div>
      </a>
    {/each}
  </div>
  
  <section class="recent-activity">
    <h2>Recent Projects</h2>
    <div class="empty-state">
      <p>No recent projects found. Start creating!</p>
    </div>
  </section>
</div>

<style>
  .dashboard {
    max-width: 1200px;
    margin: 0 auto;
  }
  
  header {
    margin-bottom: 3rem;
  }
  
  header h1 {
    font-size: 2rem;
    margin-bottom: 0.5rem;
  }
  
  header p {
    color: var(--text-muted);
  }
  
  .tools-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 1.5rem;
    margin-bottom: 3rem;
  }
  
  .tool-card {
    background-color: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    gap: 1rem;
    transition: all 0.2s;
    position: relative;
    overflow: hidden;
    text-decoration: none;
    color: var(--text-main);
  }
  
  .tool-card:hover {
    transform: translateY(-4px);
    border-color: var(--primary);
    box-shadow: var(--shadow);
  }
  
  .icon-wrapper {
    width: 48px;
    height: 48px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.5rem;
  }
  
  .tool-card h3 {
    font-size: 1.1rem;
    font-weight: 600;
  }
  
  .tool-card p {
    font-size: 0.9rem;
    color: var(--text-muted);
    line-height: 1.4;
  }
  
  .arrow {
    margin-top: auto;
    align-self: flex-end;
    opacity: 0;
    transform: translateX(-10px);
    transition: all 0.2s;
    color: var(--primary);
    font-weight: bold;
  }
  
  .tool-card:hover .arrow {
    opacity: 1;
    transform: translateX(0);
  }
  
  .recent-activity h2 {
    margin-bottom: 1rem;
  }
  
  .empty-state {
    background-color: var(--bg-card);
    border: 1px dashed var(--border);
    border-radius: var(--radius);
    padding: 3rem;
    text-align: center;
    color: var(--text-muted);
  }
</style>

<template>
  <div class="app-shell">
    <header class="brand-header">
      <div class="header-content">
        <a class="brand" href="/" aria-label="JoyFit 工程首页">
          <span class="brand-mark" aria-hidden="true"></span>
          <span>JoyFit</span>
        </a>
        <span class="stage-label">重构工程 · 步骤 02</span>
      </div>
    </header>
    <main class="page-container"><slot /></main>
    <footer class="page-footer">Vue 3 · FastAPI · SQLite · 当前为工程骨架</footer>
  </div>
</template>

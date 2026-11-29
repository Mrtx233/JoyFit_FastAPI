<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { useSessionStore } from '../stores/session'
import { isRoleId, roleHomes } from '../router/access'

const session = useSessionStore()
const home = computed(() =>
  session.phase === 'authenticated' && session.user && isRoleId(session.user.roleId)
    ? roleHomes[session.user.roleId]
    : null,
)
</script>

<template>
  <div class="app-shell">
    <a class="skip-link" href="#main-content">跳到主要内容</a>
    <header class="brand-header">
      <div class="header-content">
        <RouterLink class="brand" to="/" aria-label="JoyFit 首页">
          <span class="brand-mark" aria-hidden="true"></span><span>JoyFit</span>
        </RouterLink>
        <nav aria-label="主导航">
          <RouterLink to="/">服务检查</RouterLink>
          <RouterLink to="/session">当前会话</RouterLink>
          <RouterLink v-if="home" :to="home">我的入口</RouterLink>
        </nav>
      </div>
    </header>
    <main id="main-content" class="page-container" tabindex="-1"><slot /></main>
    <footer class="page-footer">JoyFit · 前端基础已接通，业务页面按阶段交付</footer>
  </div>
</template>

<style scoped>
nav {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 20px;
}
nav a {
  color: #dedee4;
  font-size: 14px;
  text-decoration: none;
  padding-block: 8px;
}
nav a.router-link-exact-active {
  color: #ff986f;
}
.skip-link {
  position: absolute;
  left: 12px;
  top: -60px;
  padding: 10px;
  background: #fff;
  z-index: 10;
}
.skip-link:focus {
  top: 12px;
}
@media (max-width: 640px) {
  nav {
    gap: 12px;
  }
  nav a {
    font-size: 12px;
  }
}
</style>

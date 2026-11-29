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
const links = [
  { to: '/', label: '首页' },
  { to: '/stores', label: '门店' },
  { to: '/actions', label: '动作库' },
  { to: '/courses', label: '课程' },
  { to: '/forum', label: '社区' },
  { to: '/activities', label: '活动' },
]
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
          <RouterLink v-for="link in links" :key="link.to" :to="link.to">{{
            link.label
          }}</RouterLink>
        </nav>
        <div class="account-links">
          <template v-if="home"
            ><RouterLink :to="home">我的</RouterLink
            ><RouterLink to="/session">当前会话</RouterLink></template
          >
          <RouterLink
            v-else-if="session.phase === 'restoring' || session.phase === 'unavailable'"
            to="/session"
            >恢复会话</RouterLink
          >
          <template v-else
            ><RouterLink to="/login">登录</RouterLink
            ><RouterLink to="/register">加入乐练</RouterLink></template
          >
        </div>
      </div>
    </header>
    <main id="main-content" class="page-container" tabindex="-1"><slot /></main>
    <footer class="page-footer">
      JoyFit · 乐练健身 · 把运动放进日常。 <RouterLink to="/health">服务检查</RouterLink>
    </footer>
  </div>
</template>

<style scoped>
nav {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 20px;
}
nav a,
.account-links a {
  color: #dedee4;
  font-size: 14px;
  text-decoration: none;
  padding-block: 8px;
}
nav a.router-link-active,
.account-links a.router-link-active {
  color: #ff986f;
}
.account-links {
  display: flex;
  gap: 18px;
  flex-shrink: 0;
}
.header-content nav {
  flex: 1;
  justify-content: center;
}
.brand {
  flex-shrink: 0;
}
@media (max-width: 960px) {
  .header-content {
    flex-wrap: wrap;
    padding-block: 16px 0;
  }
  .account-links {
    margin-left: auto;
  }
  .header-content nav {
    order: 3;
    flex-basis: 100%;
    justify-content: flex-start;
    gap: 24px;
    padding-block: 4px 8px;
  }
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
  nav a,
  .account-links a {
    font-size: 12px;
  }
}
</style>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { useSessionStore } from '../stores/session'
import { isRoleId, roleLabels } from '../router/access'

const session = useSessionStore()
const roleLabel = computed(() =>
  session.user && isRoleId(session.user.roleId) ? roleLabels[session.user.roleId] : '',
)
const businessStep = computed(() => {
  const role = session.user?.roleId
  return isRoleId(role) ? { 1: '20', 2: '19', 3: '18', 4: '18' }[role] : '18'
})
</script>

<template>
  <section
    v-if="session.phase === 'authenticated' && session.user"
    aria-labelledby="workspace-heading"
  >
    <p class="eyebrow">JOYFIT / 已核验入口</p>
    <h1 id="workspace-heading">{{ roleLabel }}入口</h1>
    <p class="page-description">
      {{ session.user.realName || session.user.username }}，当前身份已由服务器核验。
    </p>
    <div class="identity-card">
      <h2>当前授权</h2>
      <p>
        此账号当前持有
        {{ session.permissions.length }} 项功能授权。所有业务请求仍由后端检查功能权限和对象归属。
      </p>
      <p>本步骤交付路由与会话基础；此角色业务面板将在步骤 {{ businessStep }} 接入。</p>
      <RouterLink to="/session">查看或重新核验当前会话</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.identity-card {
  margin-top: 28px;
  max-width: 760px;
  padding: 24px;
  background: #fff;
  border: 1px solid #e6e7ec;
  border-radius: 10px;
}
.identity-card h2 {
  margin-top: 0;
  font-size: 20px;
}
.identity-card p {
  color: #686873;
  line-height: 1.8;
}
</style>

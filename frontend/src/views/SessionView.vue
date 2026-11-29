<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, RouterLink } from 'vue-router'
import { ElButton } from 'element-plus'
import { LogoutUnconfirmedError, useSessionStore } from '../stores/session'
import { isRoleId, roleHomes, roleLabels } from '../router/access'
import { safeRedirect } from '../router/guards'

const session = useSessionStore()
const route = useRoute()
const pending = ref(false)
const notice = ref('')
const destination = computed(() => {
  const role = session.user?.roleId
  if (!isRoleId(role)) return '/'
  const requested = safeRedirect(route.query.redirect)
  const requestedPath = requested?.split(/[?#]/, 1)[0]
  if (
    !requested ||
    (requestedPath &&
      Object.values(roleHomes).includes(requestedPath) &&
      requestedPath !== roleHomes[role])
  ) {
    return roleHomes[role]
  }
  return requested
})
const roleLabel = computed(() =>
  session.user && isRoleId(session.user.roleId) ? roleLabels[session.user.roleId] : '',
)
watch(
  () => session.generation,
  () => {
    notice.value = ''
  },
)

async function reload() {
  if (pending.value) return
  pending.value = true
  notice.value = ''
  const snapshot = session.capture()
  try {
    await session.reload()
  } catch {
    if (session.isCurrent(snapshot)) notice.value = '身份暂时无法验证，请稍后重试。'
  } finally {
    pending.value = false
  }
}
async function logout() {
  if (pending.value) return
  pending.value = true
  notice.value = ''
  try {
    await session.logout()
  } catch (failure) {
    if (
      failure instanceof LogoutUnconfirmedError &&
      failure.clearedSnapshot &&
      !session.user &&
      session.phase === 'anonymous' &&
      session.isCurrent(failure.clearedSnapshot)
    ) {
      notice.value = '本地已退出，服务端注销未确认。请稍后重试登录，勿将此提示视为旧会话已吊销。'
    }
  } finally {
    pending.value = false
  }
}
onMounted(() => {
  void session.ensureReady().catch(() => undefined)
})
</script>

<template>
  <section
    aria-labelledby="session-heading"
    aria-live="polite"
    :aria-busy="pending || session.phase === 'restoring'"
  >
    <p class="eyebrow">JOYFIT / 会话状态</p>
    <h1 id="session-heading">当前会话</h1>
    <p v-if="session.phase === 'restoring'" class="page-description">
      正在向服务器核验当前身份与权限……
    </p>
    <div v-else-if="session.phase === 'authenticated' && session.user" class="session-card">
      <h2>{{ session.user.realName || session.user.username }}</h2>
      <p>当前身份：{{ roleLabel }}</p>
      <p>身份与权限来自服务器的当前校验。</p>
      <RouterLink :to="destination">进入已授权入口</RouterLink>
    </div>
    <p v-else-if="session.phase === 'unavailable'" class="page-description" role="alert">
      暂时无法核验会话，受限页面保持关闭。请重试或先使用公开服务。
    </p>
    <p v-else class="page-description">
      当前未登录。登录与注册表单将在步骤 17 接入；本页提供会话恢复、重新核验和安全退出状态。
    </p>
    <p v-if="session.storageAvailable === false" class="page-description" role="status">
      浏览器存储不可用，本次会话仅保留在当前页面；刷新后需要重新登录。
    </p>
    <p v-if="notice" role="alert" class="notice">{{ notice }}</p>
    <div class="session-actions">
      <ElButton
        :loading="pending"
        :disabled="pending || session.phase === 'restoring'"
        @click="reload"
        >重新核验</ElButton
      >
      <ElButton
        v-if="session.phase === 'authenticated' || session.phase === 'unavailable'"
        :disabled="pending"
        @click="logout"
        >退出当前会话</ElButton
      >
      <RouterLink to="/">返回服务检查</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.session-card {
  max-width: 640px;
  margin-top: 28px;
  padding: 24px;
  background: #fff;
  border: 1px solid #e6e7ec;
  border-radius: 10px;
}
.session-card h2 {
  margin-top: 0;
  font-size: 20px;
}
.session-card p {
  line-height: 1.8;
  color: #686873;
}
.session-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
  margin-top: 28px;
}
.notice {
  color: #a03c1d;
  line-height: 1.8;
}
</style>

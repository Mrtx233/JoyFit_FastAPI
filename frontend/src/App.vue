<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import AppLayout from './layouts/AppLayout.vue'
import { useSessionStore } from './stores/session'
import { canAccess } from './router/access'
import { createAccessGuard, isProtected } from './router/guards'

const session = useSessionStore()
const route = useRoute()
const router = useRouter()
const visible = computed(() => !isProtected(route.meta) || canAccess(session, route.meta))
let check = 0
watch(
  () => [
    route.fullPath,
    session.generation,
    session.phase,
    session.user?.roleId,
    session.permissions.join('\0'),
  ],
  async () => {
    const current = ++check
    if (!isProtected(route.meta)) return
    const guard = createAccessGuard(() => session)
    const result = await guard(route)
    if (current === check && result && result !== true) await router.replace(result)
  },
  { immediate: true },
)
</script>

<template>
  <ElConfigProvider :locale="zhCn">
    <AppLayout>
      <RouterView v-if="visible" />
      <p v-else role="status" aria-live="polite">正在核验当前会话……</p>
    </AppLayout>
  </ElConfigProvider>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getFavoriteStatus, setFavorite } from '../../api/favorites'
import { StaleSessionError } from '../../api/http'
import type { FavoriteKind } from '../../api/favorites'
import { useSessionStore } from '../../stores/session'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { useSubmitLock } from '../../composables/useSubmitLock'
const props = defineProps<{ kind: FavoriteKind; id: number }>()
const session = useSessionStore()
const scope = computed(() => `${props.kind}:${props.id}`)
const known = ref<boolean | null>(null)
const reader = useLatestRequest<boolean>()
const writer = useSubmitLock(scope)
const canWrite = computed(
  () => session.authenticated && session.permissions.includes('profile:favorite:write'),
)
const canRead = computed(
  () =>
    session.authenticated &&
    (session.permissions.includes('profile:all') ||
      (session.user?.roleId === 2 && session.permissions.includes('manager:select')) ||
      ([3, 4].includes(session.user?.roleId ?? 0) &&
        session.permissions.includes('member:select'))),
)
async function reload() {
  known.value = null
  reader.reset()
  writer.cancel()
  const snapshot = session.capture()
  if (!canRead.value) return
  const original = scope.value
  const result = await reader.run((signal) => getFavoriteStatus(props.kind, props.id, signal))
  if (typeof result === 'boolean' && session.isCurrent(snapshot) && scope.value === original)
    known.value = result
}
async function toggle() {
  const initiatingGeneration = session.generation
  const original = scope.value
  const snapshot = session.capture()
  if (
    snapshot.generation !== initiatingGeneration ||
    scope.value !== original ||
    !canWrite.value ||
    reader.loading.value ||
    writer.pending.value
  )
    return
  const kind = props.kind
  const id = props.id
  const desired = known.value !== true
  const result = await writer.run(
    (signal) => {
      if (!canWrite.value || !session.isCurrent(snapshot) || scope.value !== original)
        throw new StaleSessionError()
      return setFavorite(kind, id, desired, signal)
    },
    {
      validate: () => canWrite.value && session.isCurrent(snapshot) && scope.value === original,
    },
  )
  if (typeof result === 'boolean' && session.isCurrent(snapshot) && scope.value === original)
    known.value = result
}
watch(
  [scope, () => session.generation, () => session.phase, () => session.permissions.join(',')],
  () => void reload(),
  { immediate: true },
)
</script>

<template>
  <div class="favorite-control">
    <RouterLink
      v-if="!session.authenticated"
      :to="{ path: '/login', query: { redirect: `/${kind}/${id}` } }"
      >登录后收藏</RouterLink
    >
    <template v-else>
      <button
        v-if="canWrite"
        type="button"
        :disabled="reader.loading.value || writer.pending.value"
        :aria-pressed="known === true"
        @click="toggle"
      >
        {{ writer.pending.value ? '正在保存…' : known === true ? '取消收藏' : '收藏' }}
      </button>
      <span v-else-if="known === true">已收藏</span>
      <p v-else-if="!canWrite">当前账号没有收藏写入权限。</p>
      <p v-if="!canRead && canWrite" class="hint">暂无读取收藏状态的授权，可明确收藏此内容。</p>
      <p v-if="reader.error.value" role="alert">
        {{ reader.error.value }} <button type="button" @click="reload">重查收藏状态</button>
      </p>
      <p v-if="writer.error.value" role="alert">{{ writer.error.value }}</p>
    </template>
  </div>
</template>

<style scoped>
.favorite-control {
  margin-top: 20px;
}
button {
  padding: 9px 16px;
  border: 1px solid #c64d20;
  border-radius: 4px;
  background: #fff1eb;
  color: #a73e18;
  cursor: pointer;
}
button:disabled {
  cursor: wait;
  opacity: 0.65;
}
.hint {
  font-size: 13px;
  color: #686873;
}
[role='alert'] {
  color: #a03c1d;
}
</style>

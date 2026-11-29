<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getForumLikeStatuses, getForumLikes, setForumLike } from '../../api/forum'
import { useSessionStore } from '../../stores/session'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { useSubmitLock } from '../../composables/useSubmitLock'
import { usePagedQuery } from '../../composables/usePagedQuery'
import PageState from '../PageState.vue'
import AppPagination from '../AppPagination.vue'
import type { ForumLike, ForumLikeState, ForumLikeStatus } from '../../types/forum'
const props = defineProps<{ postId: number; count: number }>()
const emit = defineEmits<{ changed: [ForumLikeState] }>()
const session = useSessionStore()
const route = useRoute()
const status = useLatestRequest<ForumLikeStatus[]>()
const accepted = ref<ForumLikeState | null>(null)
const save = useSubmitLock(() => props.postId)
const canWrite = computed(() => session.hasPermission('profile:like:write'))
const canRead = computed(() => {
  if (!session.authenticated || !session.user) return false
  const role = session.user.roleId
  return (
    session.hasPermission('profile:all') ||
    (role === 2 && session.hasPermission('manager:select')) ||
    ((role === 3 || role === 4) && session.hasPermission('member:select'))
  )
})
const liked = computed(() =>
  accepted.value?.postId === props.postId
    ? accepted.value.liked
    : status.data.value?.find((row) => row.postId === props.postId)?.liked,
)
const filters = computed(() => ({ postId: props.postId }))
const likes = usePagedQuery<ForumLike, { postId: number }>(
  (query) => getForumLikes(query.filters.postId, query),
  { filters },
)
function loadStatus() {
  status.reset()
  if (canRead.value) void status.run((signal) => getForumLikeStatuses([props.postId], signal))
}
watch(
  [
    () => props.postId,
    () => session.generation,
    () => session.phase,
    () => session.permissions.join('\0'),
  ],
  () => {
    accepted.value = null
    loadStatus()
  },
  { immediate: true, flush: 'post' },
)
watch(
  () => session.generation,
  () => {
    void likes.refresh()
  },
  { flush: 'post' },
)
async function choose(desired: boolean) {
  const initiatingGeneration = session.generation
  if (!canWrite.value) return
  const snapshot = session.capture()
  if (snapshot.generation !== initiatingGeneration) return
  const postId = props.postId
  status.reset()
  const result = await save.run((signal) => setForumLike(postId, desired, signal), {
    validate: () => canWrite.value,
  })
  if (result && session.isCurrent(snapshot) && props.postId === postId) {
    accepted.value = result
    emit('changed', result)
    void likes.refresh()
  }
}
</script>

<template>
  <section aria-label="点赞名单" class="forum-likes">
    <div class="like-actions">
      <h2>
        点赞 <span>（{{ count }}）</span>
      </h2>
      <template v-if="canWrite">
        <button
          v-if="liked !== undefined"
          type="button"
          :disabled="save.pending.value"
          :aria-pressed="liked"
          @click="choose(!liked)"
        >
          {{ liked ? '取消点赞' : '点赞' }}
        </button>
        <template v-else>
          <button type="button" :disabled="save.pending.value" @click="choose(true)">
            设为点赞
          </button>
          <button type="button" :disabled="save.pending.value" @click="choose(false)">
            取消点赞
          </button>
        </template>
      </template>
    </div>
    <p v-if="!session.authenticated" class="hint">
      <RouterLink :to="{ path: '/login', query: { redirect: route.fullPath } }">登录</RouterLink
      >后可按授权点赞。
    </p>
    <p v-else-if="!canWrite" class="hint">当前账号未获点赞修改权限。</p>
    <p v-if="canWrite && !canRead" class="hint">
      当前账号无本人点赞读取权限，可明确设置或取消点赞。
    </p>
    <p v-if="status.loading.value" role="status">正在读取本人点赞状态…</p>
    <p v-if="status.error.value" role="alert">
      {{ status.error.value }} <button type="button" @click="loadStatus">重试本人点赞状态</button>
    </p>
    <p v-if="save.error.value" role="alert">{{ save.error.value }}</p>
    <PageState
      :loading="likes.loading.value"
      :error="likes.error.value"
      :empty="likes.records.value.length === 0"
      empty-text="暂无点赞。"
      @retry="likes.refresh"
    >
      <ul class="nickname-list">
        <li v-for="like in likes.records.value" :key="like.likeId">{{ like.authorNickname }}</li>
      </ul>
    </PageState>
    <div aria-label="点赞名单分页">
      <AppPagination
        :page="likes.page.value"
        :size="likes.size.value"
        :total="likes.total.value"
        :disabled="likes.loading.value || save.pending.value"
        @update:page="likes.setPage"
        @update:size="likes.setSize"
      />
    </div>
  </section>
</template>

<style scoped>
.forum-likes {
  padding-top: 24px;
  margin-top: 30px;
  border-top: 1px solid #e6e7ec;
}
.like-actions {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
h2 {
  font-size: 22px;
  margin: 0;
}
h2 span {
  font-size: 14px;
  color: #73737f;
  font-weight: 400;
}
button {
  padding: 9px 16px;
  border: 1px solid #d95122;
  border-radius: 6px;
  background: #fff1eb;
  color: #a03c1d;
  font: inherit;
  cursor: pointer;
}
button:disabled {
  opacity: 0.6;
  cursor: wait;
}
.hint {
  color: #73737f;
  line-height: 1.8;
}
.nickname-list {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  list-style: none;
  padding: 0;
}
.nickname-list li {
  border-radius: 4px;
  padding: 6px 10px;
  background: #f4f6f9;
  overflow-wrap: anywhere;
}
[role='alert'] {
  color: #a03c1d;
}
</style>

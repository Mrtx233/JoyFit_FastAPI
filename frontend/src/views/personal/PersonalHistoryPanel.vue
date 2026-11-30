<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppPagination from '../../components/AppPagination.vue'
import PageState from '../../components/PageState.vue'
import { getPersonalHistory } from '../../api/personalHistory'
import type { HistoryKind, PersonalHistoryItem } from '../../api/personalHistory'
import { usePagedQuery } from '../../composables/usePagedQuery'
import { useSessionStore } from '../../stores/session'

const session = useSessionStore()
const kind = ref<HistoryKind>('posts')
const kinds: { key: HistoryKind; label: string }[] = [
  { key: 'posts', label: '我的帖子' },
  { key: 'comments', label: '我的评论' },
  { key: 'likes', label: '我的点赞' },
  { key: 'stores', label: '门店历史' },
]
const profileReadable = computed(() => session.permissions.includes('profile:all'))
const legacyReadable = computed(
  () =>
    profileReadable.value ||
    (session.user?.roleId === 2 && session.permissions.includes('manager:select')) ||
    ([3, 4].includes(session.user?.roleId ?? 0) && session.permissions.includes('member:select')),
)
const readable = computed(
  () =>
    session.authenticated &&
    (kind.value === 'likes' ? legacyReadable.value : profileReadable.value),
)
const filters = computed(() => ({ kind: kind.value, allowed: readable.value }))
const history = usePagedQuery<PersonalHistoryItem, { kind: HistoryKind; allowed: boolean }>(
  ({ page, size, filters, signal }) =>
    filters.allowed
      ? getPersonalHistory(filters.kind, { page, size, signal }, session.user?.userId)
      : Promise.resolve({ records: [], page, size, total: 0, totalPages: 0 }),
  { filters, immediate: false },
)

watch(
  () => session.generation,
  () => {
    if (readable.value) void history.setPage(1)
    else history.reset()
  },
  { flush: 'post' },
)
onMounted(() => {
  if (readable.value) void history.refresh()
})
function key(item: PersonalHistoryItem) {
  if (item.kind === 'posts') return `post:${item.postId}`
  if (item.kind === 'comments') return `comment:${item.commentId}`
  if (item.kind === 'likes') return `like:${item.likeId}`
  return `store:${item.id}`
}
function time(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}
</script>

<template>
  <section class="history-panel" aria-labelledby="history-heading">
    <p class="eyebrow">YOUR HISTORY</p>
    <h2 id="history-heading">个人历史</h2>
    <div class="history-tabs" role="tablist" aria-label="个人历史类别">
      <button
        v-for="tab in kinds"
        :key="tab.key"
        type="button"
        role="tab"
        :aria-selected="kind === tab.key"
        @click="kind = tab.key"
      >
        {{ tab.label }}
      </button>
    </div>
    <p v-if="!readable" role="status" class="history-note">当前授权不包含此类本人历史读取。</p>
    <template v-else>
      <p class="history-note">
        历史记录按服务端分页读取；已隐藏或删除的论坛内容可能无法公开查看。门店历史不代表当前归属。
      </p>
      <PageState
        :loading="history.loading.value"
        :error="history.error.value"
        :empty="history.records.value.length === 0"
        empty-text="暂无此类历史记录。"
        @retry="history.refresh"
      >
        <ul class="history-list">
          <li v-for="item in history.records.value" :key="key(item)">
            <template v-if="item.kind === 'posts'">
              <h3>
                <RouterLink v-if="item.status === 1" :to="`/forum/posts/${item.postId}`">{{
                  item.title
                }}</RouterLink>
                <span v-else>{{ item.title }}（已隐藏）</span>
              </h3>
              <p class="history-content">{{ item.content }}</p>
              <small>{{ item.likeCount }} 次点赞 · {{ item.commentCount }} 条评论</small>
            </template>
            <template v-else-if="item.kind === 'comments'">
              <h3>
                <RouterLink :to="`/forum/posts/${item.postId}`"
                  >查看原帖 #{{ item.postId }}</RouterLink
                >
                <span v-if="item.status === 0">（评论已隐藏）</span>
              </h3>
              <p class="history-content">{{ item.content }}</p>
              <small v-if="item.parentId !== null">回复评论 #{{ item.parentId }}</small>
            </template>
            <template v-else-if="item.kind === 'likes'">
              <h3>
                <RouterLink v-if="item.postTitle !== null" :to="`/forum/posts/${item.postId}`">{{
                  item.postTitle
                }}</RouterLink>
                <span v-else>原帖 #{{ item.postId }} 当前不可公开查看</span>
              </h3>
            </template>
            <template v-else>
              <h3>
                <RouterLink v-if="item.storeId !== null" :to="`/stores/${item.storeId}`">
                  门店 #{{ item.storeId }}
                </RouterLink>
                <span v-else>未绑定门店标记</span>
              </h3>
              <p>关联记录 #{{ item.id }} · 当时角色编号 {{ item.roleId }}</p>
            </template>
            <time :datetime="item.createdAt">{{ time(item.createdAt) }}（上海时间）</time>
          </li>
        </ul>
      </PageState>
      <AppPagination
        :page="history.page.value"
        :size="history.size.value"
        :total="history.total.value"
        :disabled="history.loading.value"
        @update:page="history.setPage"
        @update:size="history.setSize"
      />
    </template>
  </section>
</template>

<style scoped>
.history-panel {
  padding: clamp(18px, 3vw, 30px);
  background: #fff;
  border: 1px solid #e3e4e9;
  border-radius: 10px;
  min-width: 0;
}
.history-tabs {
  display: flex;
  flex-wrap: wrap;
  border-bottom: 1px solid #dddde3;
  gap: 8px;
}
.history-tabs button {
  padding: 10px 14px;
  border: 0;
  background: transparent;
  cursor: pointer;
  color: #33333b;
}
.history-tabs button[aria-selected='true'] {
  color: #a7411c;
  border-bottom: 2px solid #a7411c;
}
.history-list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.history-list li {
  padding: 18px 0;
  border-bottom: 1px solid #e6e6eb;
  overflow-wrap: anywhere;
}
.history-list h3 {
  margin: 0 0 10px;
}
.history-list a {
  color: #a7411c;
}
.history-content {
  white-space: pre-wrap;
}
.history-list time {
  display: block;
  margin-top: 10px;
  font-size: 13px;
}
.history-note,
.history-list time,
.history-list small {
  color: #686873;
  line-height: 1.7;
}
</style>

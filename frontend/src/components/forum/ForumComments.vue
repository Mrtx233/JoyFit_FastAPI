<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getForumComments } from '../../api/forum'
import { useSessionStore } from '../../stores/session'
import { usePagedQuery } from '../../composables/usePagedQuery'
import PageState from '../PageState.vue'
import AppPagination from '../AppPagination.vue'
import ForumCommentComposer from './ForumCommentComposer.vue'
import type { ForumComment } from '../../types/forum'
import { forumTime } from './format'
const props = defineProps<{ postId: number }>()
const emit = defineEmits<{ changed: [] }>()
const session = useSessionStore()
const filters = computed(() => ({ postId: props.postId }))
const comments = usePagedQuery<ForumComment, { postId: number }>(
  (query) => getForumComments(query.filters.postId, query),
  { filters },
)
const reply = ref<ForumComment | null>(null)
const composing = ref(false)
const notice = ref('')
const canComment = computed(() => session.hasPermission('profile:comment:create'))
watch(
  [() => props.postId, () => session.generation],
  () => {
    reply.value = null
    notice.value = ''
    void comments.refresh()
  },
  { flush: 'post' },
)
function parentOnPage(parentId: number | null) {
  return (
    parentId !== null && comments.records.value.some((comment) => comment.commentId === parentId)
  )
}
function published() {
  reply.value = null
  notice.value = '评论已发布。'
  void comments.refresh()
  emit('changed')
}
</script>

<template>
  <section aria-label="评论" class="forum-comments">
    <h2>
      评论 <span>（{{ comments.total.value }}）</span>
    </h2>
    <p class="hint">按发布时间分页展示全部可见评论；回复无论层级都独立保留。</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <ForumCommentComposer
      :post-id="postId"
      :reply-to="reply"
      @cancel-reply="reply = null"
      @busy-change="composing = $event"
      @published="published"
    />
    <PageState
      :loading="comments.loading.value"
      :error="comments.error.value"
      :empty="comments.records.value.length === 0"
      empty-text="暂无评论，欢迎分享你的想法。"
      @retry="comments.refresh"
    >
      <ol class="comment-list">
        <li
          v-for="comment in comments.records.value"
          :id="`forum-comment-${comment.commentId}`"
          :key="comment.commentId"
          :data-comment-id="comment.commentId"
          class="comment-row"
        >
          <div class="comment-heading">
            <strong>{{ comment.authorNickname }}</strong><span>#{{ comment.commentId }}</span
            ><time :datetime="comment.createdAt"
              >{{ forumTime(comment.createdAt) }}（上海时间）</time
            >
          </div>
          <p v-if="comment.parentId" class="parent-reference">
            <a v-if="parentOnPage(comment.parentId)" :href="`#forum-comment-${comment.parentId}`"
              >回复评论 #{{ comment.parentId }}（本页）</a
            >
            <span v-else>回复评论 #{{ comment.parentId }}（位于其他分页）</span>
          </p>
          <p class="plain-text">{{ comment.content }}</p>
          <button v-if="canComment" type="button" :disabled="composing" @click="reply = comment">
            回复评论 #{{ comment.commentId }}
          </button>
        </li>
      </ol>
    </PageState>
    <div aria-label="评论分页">
      <AppPagination
        :page="comments.page.value"
        :size="comments.size.value"
        :total="comments.total.value"
        :disabled="comments.loading.value || composing"
        @update:page="comments.setPage"
        @update:size="comments.setSize"
      />
    </div>
  </section>
</template>

<style scoped>
.forum-comments {
  margin-top: 32px;
  padding-top: 24px;
  border-top: 1px solid #e6e7ec;
}
h2 {
  font-size: 22px;
}
h2 span,
.hint {
  color: #73737f;
  font-size: 14px;
  font-weight: 400;
}
.comment-list {
  list-style: none;
  padding: 0;
  margin: 0;
}
.comment-row {
  padding: 22px 0;
  border-bottom: 1px solid #e6e7ec;
  scroll-margin-top: 24px;
  overflow-wrap: anywhere;
}
.comment-row:target {
  background: #fff1eb;
}
.comment-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 12px;
}
.comment-heading span,
time {
  font-size: 12px;
  color: #73737f;
}
.parent-reference {
  font-size: 13px;
  color: #73737f;
}
.plain-text {
  white-space: pre-wrap;
  line-height: 1.9;
}
button {
  padding: 6px 12px;
  border: 1px solid #c8c8d2;
  border-radius: 6px;
  background: #fff;
  color: #a03c1d;
  cursor: pointer;
}
button:disabled {
  opacity: 0.6;
  cursor: wait;
}
</style>

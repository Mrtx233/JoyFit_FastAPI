<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { createForumComment } from '../../api/forum'
import { useSessionStore } from '../../stores/session'
import { useSubmitLock } from '../../composables/useSubmitLock'
import type { ForumComment } from '../../types/forum'
import { forumTextError } from './format'
const props = defineProps<{ postId: number; replyTo: ForumComment | null }>()
const emit = defineEmits<{
  published: [ForumComment]
  'cancel-reply': []
  'busy-change': [boolean]
}>()
const session = useSessionStore()
const route = useRoute()
const content = ref('')
const validation = ref<string | null>(null)
const canComment = computed(() => session.hasPermission('profile:comment:create'))
const save = useSubmitLock(() => `${props.postId}:${props.replyTo?.commentId ?? 'root'}`)
watch(save.pending, (busy) => emit('busy-change', busy), { flush: 'sync' })
onBeforeUnmount(() => emit('busy-change', false))
watch(
  [() => session.generation, () => props.postId],
  () => {
    content.value = ''
    validation.value = null
  },
  { flush: 'sync' },
)
async function publish() {
  const initiatingGeneration = session.generation
  if (!canComment.value) return
  const snapshot = session.capture()
  if (snapshot.generation !== initiatingGeneration) return
  const postId = props.postId
  const parentId = props.replyTo?.commentId ?? null
  const input = { content: content.value, parentId }
  const result = await save.run((signal) => createForumComment(postId, input, signal), {
    validate: () => {
      validation.value = forumTextError(input.content, '评论', 20000)
      return !validation.value && canComment.value
    },
  })
  if (
    result &&
    session.isCurrent(snapshot) &&
    props.postId === postId &&
    (props.replyTo?.commentId ?? null) === parentId
  ) {
    content.value = ''
    emit('published', result)
  }
}
</script>

<template>
  <form v-if="canComment" class="comment-editor" aria-label="发表评论" @submit.prevent="publish">
    <p v-if="replyTo" class="reply-hint">
      回复 {{ replyTo.authorNickname }} 的评论 #{{ replyTo.commentId }}
      <button type="button" :disabled="save.pending.value" @click="emit('cancel-reply')">
        取消回复
      </button>
    </p>
    <label
      >评论内容<textarea v-model="content" rows="4" :disabled="save.pending.value" required />
    </label>
    <p v-if="validation || save.error.value" role="alert">{{ validation || save.error.value }}</p>
    <button type="submit" class="primary" :disabled="save.pending.value">
      {{ save.pending.value ? '正在发布…' : '发布评论' }}
    </button>
  </form>
  <p v-else-if="!session.authenticated" class="hint">
    <RouterLink :to="{ path: '/login', query: { redirect: route.fullPath } }">登录</RouterLink
    >后可按授权参与讨论。
  </p>
  <p v-else class="hint">当前账号未获评论权限，仍可阅读公开讨论。</p>
</template>

<style scoped>
.comment-editor {
  margin-block: 24px;
  padding: 20px;
  background: #f8f9fb;
  border: 1px solid #e6e7ec;
  border-radius: 8px;
}
label {
  display: grid;
  gap: 10px;
  font-weight: 600;
}
textarea {
  width: 100%;
  min-width: 0;
  resize: vertical;
  padding: 12px;
  border: 1px solid #c8c8d2;
  border-radius: 6px;
  font: inherit;
  line-height: 1.6;
}
button {
  padding: 10px 16px;
  margin-top: 12px;
  border: 1px solid #c8c8d2;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font: inherit;
}
button.primary {
  background: #d95122;
  border-color: #d95122;
  color: #fff;
}
button:disabled {
  opacity: 0.6;
  cursor: wait;
}
.reply-hint,
.hint {
  color: #686873;
  line-height: 1.8;
}
.reply-hint button {
  padding: 4px 8px;
  margin: 0 0 0 8px;
  font-size: 13px;
}
[role='alert'] {
  color: #a03c1d;
}
</style>

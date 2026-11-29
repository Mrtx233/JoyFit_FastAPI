<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { createForumPost } from '../../api/forum'
import { useSessionStore } from '../../stores/session'
import { useSubmitLock } from '../../composables/useSubmitLock'
import type { ForumPost } from '../../types/forum'
import { forumTextError } from './format'
const emit = defineEmits<{ published: [ForumPost]; cancel: [] }>()
const session = useSessionStore()
const title = ref('')
const content = ref('')
const validation = ref<string | null>(null)
const canPost = computed(() => session.hasPermission('profile:post:create'))
const save = useSubmitLock(() => `post:${session.generation}`)
watch(
  () => session.generation,
  () => {
    title.value = ''
    content.value = ''
    validation.value = null
  },
  { flush: 'sync' },
)
async function publish() {
  const initiatingGeneration = session.generation
  if (!canPost.value) return
  const snapshot = session.capture()
  if (snapshot.generation !== initiatingGeneration) return
  const input = { title: title.value, content: content.value }
  const result = await save.run((signal) => createForumPost(input, signal), {
    validate: () => {
      validation.value =
        forumTextError(input.title, '标题', 255) ?? forumTextError(input.content, '正文', 20000)
      return !validation.value && canPost.value
    },
  })
  if (result && session.isCurrent(snapshot)) {
    title.value = ''
    content.value = ''
    emit('published', result)
  }
}
</script>

<template>
  <form v-if="canPost" class="forum-editor" aria-label="分享动态" @submit.prevent="publish">
    <h2>分享训练日常</h2>
    <label>动态标题<input v-model="title" :disabled="save.pending.value" required /></label>
    <label
      >动态正文<textarea v-model="content" :disabled="save.pending.value" rows="6" required />
    </label>
    <p class="hint">标题最多255字，正文最多20000字；内容按纯文本展示。</p>
    <p v-if="validation || save.error.value" role="alert">{{ validation || save.error.value }}</p>
    <div class="actions">
      <button type="submit" class="primary" :disabled="save.pending.value">
        {{ save.pending.value ? '正在发布…' : '发布动态' }}
      </button>
      <button type="button" :disabled="save.pending.value" @click="emit('cancel')">取消</button>
    </div>
  </form>
</template>

<style scoped>
.forum-editor {
  padding: 24px;
  border: 1px solid #e6e7ec;
  border-radius: 10px;
  background: #fff;
  margin-block: 24px;
}
h2 {
  margin-top: 0;
  font-size: 20px;
}
label {
  display: grid;
  gap: 8px;
  margin-block: 16px;
  font-weight: 600;
}
input,
textarea {
  width: 100%;
  min-width: 0;
  padding: 12px;
  border: 1px solid #c8c8d2;
  border-radius: 6px;
  font: inherit;
  line-height: 1.6;
}
textarea {
  resize: vertical;
}
.hint {
  color: #73737f;
  font-size: 13px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
button {
  padding: 10px 18px;
  border: 1px solid #c8c8d2;
  border-radius: 6px;
  background: #fff;
  color: #33333f;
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
[role='alert'] {
  color: #a03c1d;
}
</style>

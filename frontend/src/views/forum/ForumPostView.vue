<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getForumPost } from '../../api/forum'
import { useSessionStore } from '../../stores/session'
import { useLatestRequest } from '../../composables/useLatestRequest'
import PageState from '../../components/PageState.vue'
import ForumComments from '../../components/forum/ForumComments.vue'
import ForumLikes from '../../components/forum/ForumLikes.vue'
import { forumTime } from '../../components/forum/format'
import type { ForumLikeState, ForumPost } from '../../types/forum'
const route = useRoute()
const session = useSessionStore()
const postId = computed(() => {
  const value = route.params.postId
  if (typeof value !== 'string' || !/^[1-9][0-9]*$/.test(value)) return null
  const number = Number(value)
  return Number.isSafeInteger(number) ? number : null
})
const post = useLatestRequest<ForumPost>()
async function refresh() {
  const id = postId.value
  if (id !== null) await post.run((signal) => getForumPost(id, signal))
}
watch(
  postId,
  () => {
    post.reset()
    void refresh()
  },
  { immediate: true, flush: 'sync' },
)
watch(
  () => session.generation,
  () => {
    void refresh()
  },
  { flush: 'post' },
)
function likeChanged(state: ForumLikeState) {
  if (post.data.value?.postId === state.postId)
    post.data.value = { ...post.data.value, likeCount: state.likeCount }
}
</script>

<template>
  <section aria-label="动态详情">
    <RouterLink to="/forum">← 返回训练日常</RouterLink>
    <p v-if="postId === null" role="alert" class="invalid-id">动态编号无效，请返回列表选择。</p>
    <PageState
      v-else
      :loading="post.loading.value"
      :error="post.error.value"
      :empty="!post.data.value"
      empty-text="暂无动态内容。"
      @retry="refresh"
    >
      <article v-if="post.data.value && post.data.value.postId === postId" class="forum-post">
        <p class="eyebrow">JOYFIT / 训练日常</p>
        <h1>{{ post.data.value.title }}</h1>
        <p class="post-meta">
          {{ post.data.value.authorNickname }} ·
          <time :datetime="post.data.value.createdAt"
            >{{ forumTime(post.data.value.createdAt) }}（上海时间）</time
          >
        </p>
        <p class="plain-text">{{ post.data.value.content }}</p>
        <ForumLikes
          :key="`likes-${postId}`"
          :post-id="post.data.value.postId"
          :count="post.data.value.likeCount"
          @changed="likeChanged"
        />
        <ForumComments
          :key="`comments-${postId}`"
          :post-id="post.data.value.postId"
          @changed="refresh"
        />
      </article>
    </PageState>
  </section>
</template>

<style scoped>
.forum-post {
  padding: 32px;
  margin-top: 24px;
  border: 1px solid #e6e7ec;
  border-radius: 10px;
  background: #fff;
  overflow-wrap: anywhere;
}
.post-meta {
  color: #73737f;
  font-size: 13px;
  line-height: 1.8;
  margin-top: 18px;
}
.plain-text {
  white-space: pre-wrap;
  line-height: 2;
  margin-block: 30px;
}
.invalid-id {
  margin-block: 24px;
  color: #a03c1d;
}
@media (max-width: 640px) {
  .forum-post {
    padding: 20px;
  }
}
</style>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { getForumPosts } from '../../api/forum'
import { useSessionStore } from '../../stores/session'
import { usePagedQuery } from '../../composables/usePagedQuery'
import PageState from '../../components/PageState.vue'
import AppPagination from '../../components/AppPagination.vue'
import ForumPostComposer from '../../components/forum/ForumPostComposer.vue'
import { forumTime } from '../../components/forum/format'
import type { ForumPost, ForumPostSummary } from '../../types/forum'
const session = useSessionStore()
const router = useRouter()
const route = useRoute()
const filters = ref({})
const posts = usePagedQuery<ForumPostSummary, Record<string, never>>(getForumPosts, { filters })
const composing = ref(false)
const canPost = computed(() => session.hasPermission('profile:post:create'))
watch(
  () => session.generation,
  () => {
    composing.value = false
    void posts.refresh()
  },
  { flush: 'post' },
)
function published(post: ForumPost) {
  composing.value = false
  void router.push(`/forum/posts/${post.postId}`)
}
</script>

<template>
  <section aria-labelledby="forum-heading">
    <div class="page-heading">
      <div>
        <p class="eyebrow">JOYFIT / 论坛</p>
        <h1 id="forum-heading">训练日常</h1>
        <p class="page-description">
          分享训练体验，一起交流与进步。当前共 {{ posts.total.value }} 条动态。
        </p>
      </div>
      <button
        v-if="canPost"
        type="button"
        :aria-expanded="composing"
        @click="composing = !composing"
      >
        {{ composing ? '收起分享' : '分享动态' }}
      </button>
      <RouterLink
        v-else-if="!session.authenticated"
        :to="{ path: '/login', query: { redirect: route.fullPath } }"
        >登录后分享动态</RouterLink
      >
      <p v-else class="hint">当前账号未获发布权限。</p>
    </div>
    <ForumPostComposer
      v-if="composing && canPost"
      @published="published"
      @cancel="composing = false"
    />
    <PageState
      :loading="posts.loading.value"
      :error="posts.error.value"
      :empty="posts.records.value.length === 0"
      empty-text="暂无公开动态。"
      @retry="posts.refresh"
    >
      <div class="forum-feed">
        <article v-for="post in posts.records.value" :key="post.postId" class="forum-card">
          <div class="post-meta">
            <strong>{{ post.authorNickname }}</strong><time :datetime="post.createdAt"
              >{{ forumTime(post.createdAt) }}（上海时间）</time
            >
          </div>
          <h2>
            <RouterLink :to="`/forum/posts/${post.postId}`">{{ post.title }}</RouterLink>
          </h2>
          <p class="post-excerpt">{{ post.excerpt }}</p>
          <div class="post-footer">
            <span>{{ post.likeCount }} 人点赞 · {{ post.commentCount }} 条评论</span
            ><RouterLink :to="`/forum/posts/${post.postId}`">查看讨论</RouterLink>
          </div>
        </article>
      </div>
    </PageState>
    <div aria-label="动态分页">
      <AppPagination
        :page="posts.page.value"
        :size="posts.size.value"
        :total="posts.total.value"
        :disabled="posts.loading.value"
        @update:page="posts.setPage"
        @update:size="posts.setSize"
      />
    </div>
  </section>
</template>

<style scoped>
.forum-feed {
  display: grid;
  gap: 20px;
}
.forum-card {
  padding: 26px;
  background: #fff;
  border: 1px solid #e6e7ec;
  border-radius: 10px;
  overflow-wrap: anywhere;
}
.post-meta,
.post-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
}
.post-meta time,
.post-footer span,
.hint {
  font-size: 13px;
  color: #73737f;
}
h2 {
  font-size: 21px;
  margin-block: 20px 12px;
}
h2 a {
  color: #282831;
  text-decoration: none;
}
.post-excerpt {
  white-space: pre-wrap;
  line-height: 1.9;
  color: #5c5c68;
}
.post-footer {
  margin-top: 24px;
}
button {
  padding: 11px 20px;
  border: 1px solid #d95122;
  border-radius: 6px;
  background: #d95122;
  color: #fff;
  cursor: pointer;
  font: inherit;
}
@media (max-width: 640px) {
  .forum-card {
    padding: 20px;
  }
}
</style>

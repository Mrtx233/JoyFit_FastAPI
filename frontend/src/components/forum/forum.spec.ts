/* eslint-disable vue/one-component-per-file -- 测试使用独立路由宿主和分页桩。 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, reactive } from 'vue'
import type { Component } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '../../api/http'
import {
  createForumComment,
  createForumPost,
  getForumComments,
  getForumLikeStatuses,
  getForumLikes,
  setForumLike,
} from '../../api/forum'
import ForumPostComposer from './ForumPostComposer.vue'
import ForumCommentComposer from './ForumCommentComposer.vue'
import ForumComments from './ForumComments.vue'
import ForumLikes from './ForumLikes.vue'
import { forumTextError, forumTime } from './format'
import type { ForumComment, ForumLikeState, ForumPost } from '../../types/forum'

const state = reactive({
  generation: 0,
  token: 'synthetic-a' as string | null,
  phase: 'authenticated',
  authenticated: true,
  user: { roleId: 3, status: 1 },
  permissions: [] as string[],
})
const session = {
  get generation() {
    return state.generation
  },
  get phase() {
    return state.phase
  },
  get authenticated() {
    return state.authenticated
  },
  get user() {
    return state.user
  },
  get permissions() {
    return state.permissions
  },
  hasPermission: (code: string) => state.authenticated && state.permissions.includes(code),
  capture: () => ({ generation: state.generation, token: state.token }),
  isCurrent: (snapshot: { generation: number; token: string | null }) =>
    snapshot.generation === state.generation && snapshot.token === state.token,
}
vi.mock('../../stores/session', () => ({ useSessionStore: () => session }))
vi.mock('../../api/forum', () => ({
  createForumComment: vi.fn(),
  createForumPost: vi.fn(),
  getForumComments: vi.fn(),
  getForumLikeStatuses: vi.fn(),
  getForumLikes: vi.fn(),
  setForumLike: vi.fn(),
}))
const Paging = defineComponent({
  props: {
    page: { type: Number, required: true },
    size: { type: Number, required: true },
    total: { type: Number, required: true },
    disabled: Boolean,
  },
  emits: ['update:page', 'update:size'],
  template: '<button :disabled="disabled" @click="$emit(\'update:page\', 2)">翻到第二页</button>',
})
const createdAt = '2026-11-29T04:00:00Z'
const post: ForumPost = {
  postId: 1,
  userId: 2,
  authorNickname: '合成',
  title: '标题',
  content: '正文',
  createdAt,
  status: 1,
  likeCount: 0,
  commentCount: 0,
}
const comment = (id = 1, parentId: number | null = null): ForumComment => ({
  commentId: id,
  postId: 1,
  userId: 2,
  authorNickname: '<script>字面昵称</script>',
  parentId,
  content: `回复内容${id}<img src=x onerror=alert(1)>`,
  createdAt,
  status: 1,
})
const page = <T>(records: T[], total = records.length, currentPage = 1) => ({
  records,
  total,
  totalPages: Math.ceil(total / 10),
  page: currentPage,
  size: 10,
})
function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (value: unknown) => void
  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { resolve, reject, promise }
}
const mounted: VueWrapper[] = []
afterEach(() => {
  for (const wrapper of mounted.splice(0)) wrapper.unmount()
  vi.restoreAllMocks()
})
async function render(component: Component, props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: defineComponent({ template: '<p />' }) }],
  })
  await router.push('/forum/posts/1')
  await router.isReady()
  const wrapper = mount(component, {
    props,
    global: { plugins: [router], stubs: { AppPagination: Paging } },
  })
  mounted.push(wrapper)
  await flushPromises()
  return wrapper
}
beforeEach(() => {
  vi.resetAllMocks()
  state.generation = 0
  state.token = 'synthetic-a'
  state.phase = 'authenticated'
  state.authenticated = true
  state.user = { roleId: 3, status: 1 }
  state.permissions = [
    'profile:post:create',
    'profile:comment:create',
    'profile:like:write',
    'member:select',
  ]
  vi.mocked(getForumComments).mockResolvedValue(page([]))
  vi.mocked(getForumLikes).mockResolvedValue(page([]))
  vi.mocked(getForumLikeStatuses).mockResolvedValue([{ postId: 1, liked: false }])
})

describe('论坛纯文本与原目标提交', () => {
  it('发布前即时上锁，双提交只发送一次并仅成功后清草稿', async () => {
    const pending = deferred<ForumPost>()
    vi.mocked(createForumPost).mockReturnValueOnce(pending.promise)
    const wrapper = await render(ForumPostComposer)
    await wrapper.get('input').setValue('真实标题')
    await wrapper.get('textarea').setValue('  保留原稿  ')
    void wrapper.get('form').trigger('submit')
    void wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(createForumPost).toHaveBeenCalledTimes(1)
    expect(createForumPost).toHaveBeenCalledWith(
      { title: '真实标题', content: '  保留原稿  ' },
      expect.any(AbortSignal),
    )
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('  保留原稿  ')
    pending.resolve(post)
    await flushPromises()
    expect(wrapper.emitted('published')).toEqual([[post]])
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('')
  })
  it('当前403保留草稿和身份，不伪报发布成功', async () => {
    vi.mocked(createForumPost).mockRejectedValueOnce(new ApiError(403, '没有发布权限'))
    const wrapper = await render(ForumPostComposer)
    await wrapper.get('input').setValue('草稿标题')
    await wrapper.get('textarea').setValue('草稿正文')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('没有发布权限')
    expect(wrapper.emitted('published')).toBeUndefined()
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('草稿正文')
    expect(state.authenticated).toBe(true)
  })
  it('换号后旧发布成功不能导航或清新账号草稿', async () => {
    const pending = deferred<ForumPost>()
    vi.mocked(createForumPost).mockReturnValueOnce(pending.promise)
    const wrapper = await render(ForumPostComposer)
    await wrapper.get('input').setValue('A标题')
    await wrapper.get('textarea').setValue('A正文')
    await wrapper.get('form').trigger('submit')
    state.token = 'synthetic-b'
    state.generation++
    await wrapper.vm.$nextTick()
    await wrapper.get('input').setValue('B标题')
    await wrapper.get('textarea').setValue('B正文')
    pending.resolve(post)
    await flushPromises()
    expect(wrapper.emitted('published')).toBeUndefined()
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('B正文')
  })
  it.each(['post', 'comment', 'like'] as const)(
    'capture同步收敛为同权限新账号时，旧%s操作不发给新身份',
    async (kind) => {
      const component =
        kind === 'post' ? ForumPostComposer : kind === 'comment' ? ForumCommentComposer : ForumLikes
      const props =
        kind === 'post'
          ? {}
          : kind === 'comment'
            ? { postId: 1, replyTo: null }
            : { postId: 1, count: 0 }
      const wrapper = await render(component, props)
      if (kind === 'post') await wrapper.get('input').setValue('旧账号标题')
      if (kind !== 'like') await wrapper.get('textarea').setValue('旧账号草稿')
      vi.spyOn(session, 'capture').mockImplementationOnce(() => {
        state.token = 'synthetic-b'
        state.generation++
        return { generation: state.generation, token: state.token }
      })
      if (kind === 'like')
        await wrapper
          .findAll('button')
          .find((item) => item.text() === '点赞')!
          .trigger('click')
      else await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(createForumPost).not.toHaveBeenCalled()
      expect(createForumComment).not.toHaveBeenCalled()
      expect(setForumLike).not.toHaveBeenCalled()
      expect(state.generation).toBe(1)
    },
  )
  it('缺权限或空白输入不发送发帖请求', async () => {
    const wrapper = await render(ForumPostComposer)
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('请填写标题')
    expect(createForumPost).not.toHaveBeenCalled()
    state.permissions = []
    await wrapper.vm.$nextTick()
    expect(wrapper.find('form').exists()).toBe(false)
  })
  it('评论绑定原post与parent，切回复目标后晚到成功不污染新草稿', async () => {
    const pending = deferred<ForumComment>()
    vi.mocked(createForumComment).mockReturnValueOnce(pending.promise)
    const wrapper = await render(ForumCommentComposer, { postId: 1, replyTo: comment(10) })
    await wrapper.get('textarea').setValue('给10的回复')
    await wrapper.get('form').trigger('submit')
    expect(createForumComment).toHaveBeenCalledWith(
      1,
      { content: '给10的回复', parentId: 10 },
      expect.any(AbortSignal),
    )
    await wrapper.setProps({ replyTo: comment(11, 10) })
    await wrapper.get('textarea').setValue('给11的新草稿')
    pending.resolve(comment(12, 10))
    await flushPromises()
    expect(wrapper.emitted('published')).toBeUndefined()
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('给11的新草稿')
  })
  it('匿名评论显示安全登录返回地址，不渲染写入表单', async () => {
    state.authenticated = false
    state.token = null
    const wrapper = await render(ForumCommentComposer, { postId: 1, replyTo: null })
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.get('a').attributes('href')).toContain('/login?redirect=/forum/posts/1')
    expect(createForumComment).not.toHaveBeenCalled()
  })
})

describe('跨页深层评论的平铺可见性', () => {
  it('超过固定嵌套深度的回复始终呈现，跨页父引用保留ID', async () => {
    const first = Array.from({ length: 10 }, (_, index) =>
      comment(index + 1, index === 0 ? null : index),
    )
    vi.mocked(getForumComments)
      .mockResolvedValueOnce(page(first, 12))
      .mockResolvedValueOnce(page([comment(11, 10), comment(12, 11)], 12, 2))
    const wrapper = await render(ForumComments, { postId: 1 })
    expect(wrapper.findAll('[data-comment-id]')).toHaveLength(10)
    expect(wrapper.get('[data-comment-id="10"]').text()).toContain('回复内容10')
    expect(wrapper.get('[data-comment-id="10"] a').attributes('href')).toBe('#forum-comment-9')
    await wrapper.get('[aria-label="评论分页"] button').trigger('click')
    await flushPromises()
    expect(getForumComments).toHaveBeenLastCalledWith(
      1,
      expect.objectContaining({ page: 2, size: 10 }),
    )
    expect(wrapper.findAll('[data-comment-id]')).toHaveLength(2)
    expect(wrapper.get('[data-comment-id="11"]').text()).toContain('回复评论 #10（位于其他分页）')
    expect(wrapper.get('[data-comment-id="12"] a').attributes('href')).toBe('#forum-comment-11')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toContain('<img src=x onerror=alert(1)>')
  })
  it('换号后重取公开评论，旧页面不永久清空', async () => {
    vi.mocked(getForumComments).mockResolvedValue(page([comment()]))
    const wrapper = await render(ForumComments, { postId: 1 })
    state.token = 'synthetic-b'
    state.generation++
    await flushPromises()
    expect(getForumComments).toHaveBeenCalledTimes(2)
    expect(wrapper.findAll('[data-comment-id]')).toHaveLength(1)
  })
})

describe('本人点赞读取权限与幂等期望状态', () => {
  it('按服务端状态选择明确操作，并防止异步重复提交', async () => {
    const pending = deferred<ForumLikeState>()
    vi.mocked(setForumLike).mockReturnValueOnce(pending.promise)
    const wrapper = await render(ForumLikes, { postId: 1, count: 4 })
    const button = wrapper.findAll('button').find((item) => item.text() === '点赞')!
    void button.trigger('click')
    void button.trigger('click')
    await flushPromises()
    expect(setForumLike).toHaveBeenCalledTimes(1)
    expect(setForumLike).toHaveBeenCalledWith(1, true, expect.any(AbortSignal))
    pending.resolve({ postId: 1, liked: true, likeCount: 9 })
    await flushPromises()
    expect(wrapper.emitted('changed')).toEqual([[{ postId: 1, liked: true, likeCount: 9 }]])
    expect(wrapper.findAll('button').some((item) => item.text() === '取消点赞')).toBe(true)
  })
  it('仅写权限不附加读权限：明确设为/取消而不猜现有状态', async () => {
    state.permissions = ['profile:like:write']
    vi.mocked(setForumLike).mockResolvedValueOnce({ postId: 1, liked: false, likeCount: 0 })
    const wrapper = await render(ForumLikes, { postId: 1, count: 0 })
    expect(getForumLikeStatuses).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('无本人点赞读取权限')
    await wrapper
      .findAll('button')
      .find((item) => item.text() === '取消点赞')!
      .trigger('click')
    await flushPromises()
    expect(setForumLike).toHaveBeenCalledWith(1, false, expect.any(AbortSignal))
  })
  it.each([
    [1, ['admin:select'], false],
    [2, ['manager:select'], true],
    [3, ['manager:select'], false],
    [4, ['member:select'], true],
    [1, ['profile:all'], true],
  ] as const)('role%s的精确读取并集，不给管理员隐式通配', async (role, permissions, permitted) => {
    state.user.roleId = role
    state.permissions = [...permissions]
    await render(ForumLikes, { postId: 1, count: 0 })
    expect(getForumLikeStatuses).toHaveBeenCalledTimes(permitted ? 1 : 0)
    expect(setForumLike).not.toHaveBeenCalled()
  })
  it('换帖后旧点赞成功不发changed污染新帖', async () => {
    const pending = deferred<ForumLikeState>()
    vi.mocked(setForumLike).mockReturnValueOnce(pending.promise)
    const wrapper = await render(ForumLikes, { postId: 1, count: 0 })
    await wrapper
      .findAll('button')
      .find((item) => item.text() === '点赞')!
      .trigger('click')
    vi.mocked(getForumLikeStatuses).mockResolvedValue([{ postId: 2, liked: false }])
    await wrapper.setProps({ postId: 2 })
    pending.resolve({ postId: 1, liked: true, likeCount: 1 })
    await flushPromises()
    expect(wrapper.emitted('changed')).toBeUndefined()
  })
  it('写入403仅报真实错误，保留登录状态', async () => {
    vi.mocked(setForumLike).mockRejectedValueOnce(new ApiError(403, '权限不足'))
    const wrapper = await render(ForumLikes, { postId: 1, count: 0 })
    await wrapper
      .findAll('button')
      .find((item) => item.text() === '点赞')!
      .trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('权限不足')
    expect(state.authenticated).toBe(true)
    expect(wrapper.emitted('changed')).toBeUndefined()
  })
})

describe('论坛输入和业务时间', () => {
  it('空白、NUL及UTF8超限明确拒绝，字面HTML不作为代码', () => {
    expect(forumTextError(' ', '评论', 20000)).toContain('请填写')
    expect(forumTextError('a\0b', '评论', 20000)).toContain('空字符')
    expect(forumTextError('😀'.repeat(19000), '评论', 20000)).toContain('长度限制')
    expect(forumTextError('<script>text</script>', '评论', 20000)).toBeNull()
    expect(forumTextError('😀'.repeat(255), '标题', 255)).toBeNull()
    expect(forumTextError('😀'.repeat(256), '标题', 255)).toContain('长度限制')
    expect(forumTime('2026-11-29T16:05:00Z')).toContain('30')
    expect(forumTime('2026-11-29T16:05:00Z')).toContain('00:05')
  })
})

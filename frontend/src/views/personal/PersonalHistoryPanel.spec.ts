import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/http'
import AppPagination from '../../components/AppPagination.vue'
import PersonalHistoryPanel from './PersonalHistoryPanel.vue'

const mocks = vi.hoisted(() => ({ session: null as unknown, getPersonalHistory: vi.fn() }))
vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/personalHistory', () => ({ getPersonalHistory: mocks.getPersonalHistory }))
const post = {
  kind: 'posts',
  postId: 1,
  userId: 7,
  authorNickname: '合成昵称',
  title: '历史标题',
  content: '<img src=x onerror=alert(1)>',
  likeCount: 0,
  commentCount: 1,
  createdAt: '2026-11-29T02:00:00Z',
  status: 0,
}
function paged(records = [post], page = 1) {
  return { records, total: 11, totalPages: 2, page, size: 10 }
}
async function setup(permissions = ['profile:all', 'member:select']) {
  const session = reactive({
    generation: 1,
    token: 'synthetic-session',
    user: { userId: 7, roleId: 3 },
    authenticated: true,
    permissions,
    capture() {
      return { generation: this.generation, token: this.token }
    },
    isCurrent(snapshot: { generation: number; token: string }) {
      return this.generation === snapshot.generation && this.token === snapshot.token
    },
  })
  mocks.session = session
  const wrapper = mount(PersonalHistoryPanel, {
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        AppPagination: true,
      },
    },
  })
  await flushPromises()
  return { session, wrapper }
}
beforeEach(() => {
  mocks.getPersonalHistory
    .mockReset()
    .mockImplementation(async (_kind, query) => paged([post], query.page))
})

describe('个人历史面板', () => {
  it('隐藏帖子历史按纯文本展示，不伪造公开访问或编辑删除', async () => {
    const { wrapper } = await setup()
    expect(wrapper.text()).toContain('历史标题（已隐藏）')
    expect(wrapper.text()).toContain('<img src=x onerror=alert(1)>')
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('.history-list a').exists()).toBe(false)
    expect(wrapper.find('.history-list button').exists()).toBe(false)
    expect(mocks.getPersonalHistory).toHaveBeenCalledWith(
      'posts',
      expect.objectContaining({ page: 1, size: 10 }),
      7,
    )
    wrapper.unmount()
  })

  it('精确区分Rprofile与Rlegacy，member:select只放行点赞历史', async () => {
    const { wrapper } = await setup(['member:select'])
    expect(mocks.getPersonalHistory).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('当前授权不包含')
    mocks.getPersonalHistory.mockResolvedValueOnce({
      records: [
        { kind: 'likes', likeId: 2, postId: 1, postTitle: null, createdAt: post.createdAt },
      ],
      total: 1,
      totalPages: 1,
      page: 1,
      size: 10,
    })
    await wrapper.get('button:nth-child(3)').trigger('click')
    await flushPromises()
    expect(mocks.getPersonalHistory).toHaveBeenCalledWith('likes', expect.anything(), 7)
    expect(wrapper.text()).toContain('当前不可公开查看')
    await wrapper.get('button:nth-child(4)').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('当前授权不包含')
    expect(mocks.getPersonalHistory).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('页码从服务器重取且tab切换回第一页', async () => {
    const { wrapper } = await setup()
    wrapper.getComponent(AppPagination).vm.$emit('update:page', 2)
    await flushPromises()
    expect(mocks.getPersonalHistory).toHaveBeenLastCalledWith(
      'posts',
      expect.objectContaining({ page: 2 }),
      7,
    )
    mocks.getPersonalHistory.mockResolvedValueOnce(paged([], 1))
    await wrapper.get('button:nth-child(2)').trigger('click')
    await flushPromises()
    expect(mocks.getPersonalHistory).toHaveBeenLastCalledWith(
      'comments',
      expect.objectContaining({ page: 1 }),
      7,
    )
    wrapper.unmount()
  })

  it('权限撤销立即隐藏缓存，旧读取晚到不能恢复已撤销内容', async () => {
    let resolve: (value: unknown) => void = () => undefined
    mocks.getPersonalHistory.mockReturnValueOnce(new Promise((done) => (resolve = done)))
    const { wrapper, session } = await setup()
    session.permissions = []
    await flushPromises()
    resolve(paged())
    await flushPromises()
    expect(wrapper.text()).not.toContain('历史标题')
    expect(wrapper.text()).toContain('当前授权不包含')
    wrapper.unmount()
  })

  it('换号清理旧请求，只显示新账号结果', async () => {
    let resolve: (value: unknown) => void = () => undefined
    mocks.getPersonalHistory.mockReturnValueOnce(new Promise((done) => (resolve = done)))
    const { wrapper, session } = await setup()
    mocks.getPersonalHistory.mockResolvedValueOnce(paged([{ ...post, title: '新账号历史' }]))
    session.generation += 1
    session.token = 'new-synthetic-session'
    session.user.userId = 8
    await flushPromises()
    resolve(paged())
    await flushPromises()
    expect(wrapper.text()).toContain('新账号历史')
    expect(wrapper.text()).not.toContain('历史标题')
    expect(mocks.getPersonalHistory).toHaveBeenLastCalledWith('posts', expect.anything(), 8)
    wrapper.unmount()
  })

  it('403只显示读取错误且保留登录，会话不能被历史错误清空', async () => {
    mocks.getPersonalHistory.mockRejectedValueOnce(new ApiError(403))
    const { wrapper, session } = await setup()
    expect(wrapper.get('[role="alert"]').text()).toContain('权限')
    expect(session.authenticated).toBe(true)
    expect(session.token).toBe('synthetic-session')
    wrapper.unmount()
  })
})

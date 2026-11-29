import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import FavoriteButton from './FavoriteButton.vue'
import { getFavoriteStatus, setFavorite } from '../../api/favorites'
import { ApiError } from '../../api/http'
import { deferred } from './fixtures'
let session: ReturnType<typeof createSession>
function createSession() {
  const state = reactive({
    generation: 1,
    token: 'synthetic-a',
    authenticated: true,
    phase: 'authenticated',
    user: { roleId: 3 },
    permissions: ['member:select', 'profile:favorite:write'],
  })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
vi.mock('../../stores/session', () => ({ useSessionStore: () => session }))
vi.mock('../../api/favorites', () => ({ getFavoriteStatus: vi.fn(), setFavorite: vi.fn() }))
beforeEach(() => {
  session = createSession()
  vi.mocked(getFavoriteStatus).mockReset().mockResolvedValue(false)
  vi.mocked(setFavorite).mockReset()
})
async function field() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/actions/1')
  await router.isReady()
  const wrapper = mount(FavoriteButton, {
    props: { kind: 'actions', id: 1 },
    global: { plugins: [router] },
  })
  await flushPromises()
  return wrapper
}
describe('收藏按钮权限与上下文', () => {
  it('匿名只提供真实登录返回地址，不发收藏请求', async () => {
    session.authenticated = false
    const wrapper = await field()
    expect(getFavoriteStatus).not.toHaveBeenCalled()
    expect(wrapper.get('a').attributes('href')).toBe('/login?redirect=/actions/1')
    wrapper.unmount()
  })
  it.each([
    [1, ['profile:all']],
    [2, ['manager:select']],
    [3, ['member:select']],
    [4, ['member:select']],
  ] as const)('角色%s使用契约读取并集而非管理员通配授权', async (role, permissions) => {
    session.user.roleId = role
    session.permissions = [...permissions]
    const wrapper = await field()
    expect(getFavoriteStatus).toHaveBeenCalledWith('actions', 1, expect.any(AbortSignal))
    expect(wrapper.find('button').exists()).toBe(false)
    wrapper.unmount()
  })
  it('仅写权限不擅自读取状态，仍可明确幂等收藏', async () => {
    session.permissions = ['profile:favorite:write']
    vi.mocked(setFavorite).mockResolvedValueOnce(true)
    const wrapper = await field()
    expect(getFavoriteStatus).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('暂无读取收藏状态的授权')
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(setFavorite).toHaveBeenCalledWith('actions', 1, true, expect.any(AbortSignal))
    expect(wrapper.get('button').text()).toBe('取消收藏')
    wrapper.unmount()
  })
  it('点击前同步加锁，重复点击只发送一次，成功后才改状态', async () => {
    const pending = deferred<boolean>()
    vi.mocked(setFavorite).mockReturnValueOnce(pending.promise)
    const wrapper = await field()
    const button = wrapper.get('button')
    button.element.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    button.element.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await flushPromises()
    expect(setFavorite).toHaveBeenCalledOnce()
    expect(button.attributes('aria-pressed')).toBe('false')
    pending.resolve(true)
    await flushPromises()
    expect(button.text()).toBe('取消收藏')
    expect(button.attributes('aria-pressed')).toBe('true')
    wrapper.unmount()
  })
  it.each(['account', 'target'] as const)(
    '保存期间切换%s忽略旧结果，不能把旧收藏写到新目标',
    async (change) => {
      const pending = deferred<boolean>()
      vi.mocked(setFavorite).mockReturnValueOnce(pending.promise)
      const wrapper = await field()
      await wrapper.get('button').trigger('click')
      if (change === 'account') {
        session.token = 'synthetic-b'
        session.generation++
      } else await wrapper.setProps({ id: 2 })
      await flushPromises()
      pending.resolve(true)
      await flushPromises()
      expect(wrapper.get('button').text()).toBe('收藏')
      expect(wrapper.get('button').attributes('aria-pressed')).toBe('false')
      expect(setFavorite).toHaveBeenCalledTimes(1)
      wrapper.unmount()
    },
  )
  it('capture同步发现跨标签新会话时，不把原账号点击发送给新Token', async () => {
    const wrapper = await field()
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.token = 'synthetic-new'
      session.generation++
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(setFavorite).not.toHaveBeenCalled()
    expect(wrapper.get('button').text()).toBe('收藏')
    wrapper.unmount()
  })
  it('点击后校验时撤销写权限也不会发送mutation', async () => {
    const wrapper = await field()
    wrapper.get('button').element.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    session.permissions = ['member:select']
    await flushPromises()
    expect(setFavorite).not.toHaveBeenCalled()
    wrapper.unmount()
  })
  it('服务端403显示真实错误并保留登录，不乐观变更收藏', async () => {
    vi.mocked(setFavorite).mockRejectedValueOnce(new ApiError(403, '没有权限执行此操作'))
    const wrapper = await field()
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('没有权限执行此操作')
    expect(wrapper.get('button').text()).toBe('收藏')
    expect(session.authenticated).toBe(true)
    wrapper.unmount()
  })
})

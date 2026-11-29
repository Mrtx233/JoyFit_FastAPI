import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { createAppRouter } from './index'
import type { GuardSession } from './guards'

beforeEach(() => vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined))
afterEach(() => vi.restoreAllMocks())

function identity(roleId: number): GuardSession {
  return {
    user: { roleId, status: 1 },
    permissions: [],
    phase: 'authenticated',
    capture: () => ({ generation: 1, token: 'synthetic-role-token' }),
    isCurrent: () => true,
    ensureReady: vi.fn().mockResolvedValue(undefined),
  }
}
describe('步骤17真实路由表', () => {
  it.each([
    ['/', 'home'],
    ['/health', 'setup'],
    ['/login', 'login'],
    ['/register', 'register'],
    ['/stores', 'stores'],
    ['/stores/1', 'store-detail'],
    ['/actions', 'actions'],
    ['/actions/2', 'action-detail'],
    ['/courses', 'courses'],
    ['/courses/3', 'course-detail'],
    ['/activities', 'activities'],
    ['/activities/4', 'activity-detail'],
    ['/forum', 'forum'],
    ['/forum/posts/5', 'post-detail'],
  ])('%s映射真实组件且不强制游客身份核验', async (path, name) => {
    const session = identity(3)
    const router = createAppRouter(createMemoryHistory(), () => session)
    await router.push(path!)
    expect(router.currentRoute.value.name).toBe(name)
    expect(session.ensureReady).not.toHaveBeenCalled()
    expect(router.currentRoute.value.matched[0]?.components?.default).toBeTruthy()
  })
  it('已有四角色入口仍由服务器当前身份守卫，403不清有效会话', async () => {
    const session = identity(4)
    const router = createAppRouter(createMemoryHistory(), () => session)
    await router.push('/coach')
    expect(router.currentRoute.value.name).toBe('coach')
    await router.push('/admin')
    expect(router.currentRoute.value.name).toBe('forbidden')
    expect(session.user?.roleId).toBe(4)
    expect(session.phase).toBe('authenticated')
  })
})

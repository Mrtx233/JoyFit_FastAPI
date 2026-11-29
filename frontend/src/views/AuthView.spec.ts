import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import AuthView from './AuthView.vue'
import * as auth from '../api/auth'
import type * as AuthModule from '../api/auth'
import { ApiError } from '../api/http'
import { SESSION_STORAGE_KEY, useSessionStore } from '../stores/session'
import type { AuthSession, RoleId } from '../types/session'

vi.mock('../api/auth', async (original) => ({
  ...(await original<typeof AuthModule>()),
  login: vi.fn(),
  register: vi.fn(),
  getMe: vi.fn(),
}))
let store: ReturnType<typeof useSessionStore>
const wrappers: VueWrapper[] = []
const result = (roleId: RoleId = 3): AuthSession => ({
  token: `synthetic-${roleId}`,
  expiresAt: new Date(Date.now() + 60_000).toISOString(),
  tokenType: 'Bearer',
  user: { userId: roleId, roleId, username: '合成', realName: null, phone: null, status: 1 },
  permissions: [],
})
function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}
beforeEach(() => {
  localStorage.clear()
  vi.mocked(auth.login).mockReset()
  vi.mocked(auth.register).mockReset()
  vi.mocked(auth.getMe).mockReset()
  setActivePinia(createPinia())
  store = useSessionStore()
})
afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount())
  store.$dispose()
})
async function page(mode: 'login' | 'register' = 'login', query = '') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', component: AuthView, props: { mode: 'login' } },
      { path: '/register', component: AuthView, props: { mode: 'register' } },
      ...['/', '/admin', '/manager', '/user', '/coach', '/courses/:courseId'].map((path) => ({
        path,
        component: { template: '<p>destination</p>' },
      })),
    ],
  })
  await router.push(`/${mode}${query}`)
  const wrapper = mount(AuthView, { props: { mode }, global: { plugins: [router] } })
  wrappers.push(wrapper)
  await wrapper.get('#auth-username').setValue('  合成  ')
  await wrapper.get('#auth-password').setValue('  合成密码  ')
  if (mode === 'register') {
    await wrapper.get('#auth-phone').setValue('13900000001')
    await wrapper.get('#auth-confirm').setValue('  合成密码  ')
  }
  return { wrapper, router }
}

describe('真实认证store与登录注册表单（HTTP Mock）', () => {
  it.each([1, 2, 3, 4] as const)('真实接受角色%s后进入对应入口，密码空格保持原样', async (role) => {
    vi.mocked(auth.login).mockResolvedValueOnce(result(role))
    const { wrapper, router } = await page()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(
      { 1: '/admin', 2: '/manager', 3: '/user', 4: '/coach' }[role],
    )
    expect(auth.login).toHaveBeenCalledWith(
      { username: '合成', password: '  合成密码  ' },
      expect.any(AbortSignal),
    )
    expect(store.user?.roleId).toBe(role)
    expect((wrapper.get('#auth-password').element as HTMLInputElement).value).toBe('')
  })
  it.each([
    ['https://evil.invalid', '/user'],
    ['/admin', '/user'],
    ['/courses/5?page=2', '/courses/5'],
  ])('安全返回%s为%s', async (redirect, expected) => {
    vi.mocked(auth.login).mockResolvedValueOnce(result())
    const { wrapper, router } = await page('login', '?redirect=' + encodeURIComponent(redirect!))
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(expected)
  })
  it('首个await前上锁，立即双提交只发一次；401失败可修改后重试', async () => {
    const pending = deferred<AuthSession>()
    vi.mocked(auth.login).mockReturnValueOnce(pending.promise)
    const { wrapper, router } = await page()
    void wrapper.get('form').trigger('submit')
    void wrapper.get('form').trigger('submit')
    expect(auth.login).toHaveBeenCalledOnce()
    pending.reject(new ApiError(401, '账号或密码错误'))
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toBe('账号或密码错误')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeUndefined()
    expect((wrapper.get('#auth-password').element as HTMLInputElement).value).toBe('  合成密码  ')
  })
  it('注册按实际契约投影、允许空姓名，不注入角色或会员期限，不自动登录', async () => {
    vi.mocked(auth.register).mockResolvedValueOnce(result().user)
    const { wrapper, router } = await page('register')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(auth.register).toHaveBeenCalledWith(
      {
        username: '合成',
        password: '  合成密码  ',
        confirmPassword: '  合成密码  ',
        phone: '13900000001',
        realName: null,
      },
      expect.any(AbortSignal),
    )
    expect(auth.login).not.toHaveBeenCalled()
    expect(store.phase).toBe('anonymous')
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull()
    expect(wrapper.get('[role="status"]').text()).toContain('注册成功，请登录')
    expect(wrapper.get('a[href="/login"]').text()).toBe('前往登录')
    expect(router.currentRoute.value.path).toBe('/register')
  })
  it('后端400字段提示纯文本显示，409不伪报注册成功', async () => {
    vi.mocked(auth.register).mockRejectedValueOnce(
      new ApiError(409, '用户名或手机号已占用', [
        { field: 'phone', message: '<script>合成错误</script>' },
      ]),
    )
    const { wrapper } = await page('register')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('<script>合成错误</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('注册成功，请登录')
  })
  it('未派发storage事件的换号也不会发送旧密码表单', async () => {
    const { wrapper } = await page()
    localStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({
        version: 1,
        token: 'another-session',
        expiresAt: new Date(Date.now() + 60_000).toISOString(),
      }),
    )
    await wrapper.get('form').trigger('submit')
    expect(auth.login).not.toHaveBeenCalled()
    expect((wrapper.get('#auth-password').element as HTMLInputElement).value).toBe('')
  })
  it.each(['success', 'error'] as const)(
    '其他账号登录后，旧登录%s不能覆盖或跳转',
    async (outcome) => {
      const pending = deferred<AuthSession>()
      vi.mocked(auth.login).mockReturnValueOnce(pending.promise)
      const { wrapper, router } = await page()
      await wrapper.get('form').trigger('submit')
      const next = result(4)
      localStorage.setItem(
        SESSION_STORAGE_KEY,
        JSON.stringify({ version: 1, token: next.token, expiresAt: next.expiresAt }),
      )
      vi.mocked(auth.getMe).mockResolvedValueOnce({ user: next.user, permissions: [] })
      await store.ensureReady()
      if (outcome === 'success') pending.resolve(result())
      else pending.reject(new ApiError(401, '旧账号失败'))
      await flushPromises()
      expect(store.user?.roleId).toBe(4)
      expect(router.currentRoute.value.path).toBe('/login')
      expect(wrapper.find('[role="alert"]').exists()).toBe(false)
      expect((wrapper.get('#auth-password').element as HTMLInputElement).value).toBe('')
    },
  )
  it('离开页面中止请求，即便忽略abort的旧登录成功也不接受会话', async () => {
    const pending = deferred<AuthSession>()
    vi.mocked(auth.login).mockReturnValueOnce(pending.promise)
    const { wrapper } = await page()
    await wrapper.get('form').trigger('submit')
    const signal = vi.mocked(auth.login).mock.calls[0]?.[1]
    wrapper.unmount()
    expect(signal?.aborted).toBe(true)
    pending.resolve(result())
    await flushPromises()
    expect(store.phase).toBe('anonymous')
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull()
  })
})

import { describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { RouteLocationNormalized, RouteRecordRaw } from 'vue-router'
import { createAccessGuard, loginDestination, safeRedirect } from './guards'
import type { GuardSession } from './guards'
import { canAccess, isRoleId, roleHomes } from './access'

function session(roleId = 3, permissions: string[] = []): GuardSession & { generation: number } {
  return {
    generation: 1,
    phase: 'authenticated',
    user: { roleId, status: 1 },
    permissions,
    capture() {
      return { generation: this.generation, token: 'opaque-test-token' }
    },
    isCurrent(snapshot) {
      return this.generation === snapshot.generation
    },
    ensureReady: vi.fn().mockResolvedValue(undefined),
  }
}

function location(
  path = '/user',
  meta = { requiresAuth: true, roles: [3] },
): RouteLocationNormalized {
  return {
    fullPath: path,
    path,
    name: undefined,
    params: {},
    query: {},
    hash: '',
    matched: [],
    meta,
    redirectedFrom: undefined,
  }
}

describe('safe redirect destinations', () => {
  it.each([
    '/',
    '/health',
    '/admin',
    '/manager',
    '/user',
    '/coach',
    '/user?page=2#profile',
    '/stores',
    '/actions?keyword=%E8%AE%AD%E7%BB%83',
    '/courses/7',
    '/stores/9223372036854775807',
    '/activities/1',
    '/forum/posts/12?page=2#comments',
  ])('accepts registered internal destination %s', (path) => {
    expect(safeRedirect(path)).toBe(path)
  })
  it.each([
    null,
    undefined,
    12,
    [],
    ['/user'],
    '',
    'https://evil.invalid',
    '//evil.invalid',
    '/\\evil.invalid',
    '/%2f%2fevil.invalid',
    '/%252f%252fevil.invalid',
    '/user/../admin',
    '/session',
    '/session?redirect=/user',
    '/missing',
    '/user\n',
    '/user path',
    '/user/' + 'a'.repeat(2050),
    '/stores/0',
    '/courses/-1',
    '/actions/1e2',
    '/activities/01',
    '/forum/posts/9223372036854775808',
    '/login?redirect=/user',
  ])('rejects unsafe or unknown destination %s', (path) => {
    expect(safeRedirect(path)).toBeNull()
  })
  it('登录成功仅回到安全公开内容或本人角色入口', () => {
    expect(safeRedirect('/actions?keyword=训练')).toBe('/actions?keyword=%E8%AE%AD%E7%BB%83')
    expect(loginDestination('/admin', 3)).toBe('/user')
    expect(loginDestination('/forum/posts/12?page=2', 4)).toBe('/forum/posts/12?page=2')
    expect(loginDestination('https://evil.invalid', 2)).toBe('/manager')
    expect(loginDestination('/', '3')).toBe('/')
  })
})

describe('role and exact permission decisions', () => {
  it('keeps four role entry routes and rejects unknown role/status', () => {
    expect(roleHomes).toEqual({ 1: '/admin', 2: '/manager', 3: '/user', 4: '/coach' })
    expect(isRoleId('1')).toBe(false)
    expect(canAccess(session(9))).toBe(false)
    const disabled = session()
    disabled.user!.status = 0
    expect(canAccess(disabled)).toBe(false)
  })
  it('does not grant admin a wildcard or make an OR permission an AND rule', () => {
    const admin = session(1, ['admin:users:update'])
    expect(canAccess(admin, { permissions: ['admin:select'] })).toBe(false)
    expect(
      canAccess(admin, {
        permissions: ['admin:select', 'admin:users:update'],
        permissionMode: 'any',
      }),
    ).toBe(true)
    expect(canAccess(admin, { permissions: ['admin:select', 'admin:users:update'] })).toBe(false)
    expect(canAccess(admin, { roles: [2], permissions: ['admin:users:update'] })).toBe(false)
  })
  it('does not trust an identity while bootstrap is pending or unavailable', () => {
    const store = session()
    for (const phase of ['restoring', 'unavailable', 'anonymous']) {
      store.phase = phase
      expect(canAccess(store, { roles: [3] })).toBe(false)
    }
  })
})

describe('trusted asynchronous navigation', () => {
  it('does not consult identity on public pages', async () => {
    const resolve = vi.fn(() => session())
    const guard = createAccessGuard(resolve)
    expect(await guard(location('/', { requiresAuth: false, roles: [] }))).toBe(true)
    expect(resolve).not.toHaveBeenCalled()
  })
  it('waits for bootstrap before allowing a cached identity', async () => {
    const store = session()
    let finish!: () => void
    store.ensureReady = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          finish = resolve
        }),
    )
    let settled = false
    const navigation = createAccessGuard(() => store)(location()).then((result) => {
      settled = true
      return result
    })
    await Promise.resolve()
    expect(settled).toBe(false)
    store.user = null
    store.phase = 'anonymous'
    finish()
    expect(await navigation).toEqual({
      path: '/session',
      replace: true,
      query: { redirect: '/user' },
    })
  })
  it('rechecks account B after account A bootstrap resolves late', async () => {
    const store = session(1)
    store.ensureReady = vi
      .fn()
      .mockImplementationOnce(async () => {
        store.generation += 1
        store.user = { roleId: 3, status: 1 }
      })
      .mockResolvedValueOnce(undefined)
    expect(
      await createAccessGuard(() => store)(location('/admin', { requiresAuth: true, roles: [1] })),
    ).toEqual({ path: '/forbidden', replace: true })
    expect(store.ensureReady).toHaveBeenCalledTimes(2)
    expect(store.user?.roleId).toBe(3)
  })
  it('fails closed with retryable session page when bootstrap is unavailable', async () => {
    const store = session()
    store.ensureReady = vi.fn().mockRejectedValue(new Error('network'))
    expect(await createAccessGuard(() => store)(location())).toEqual({
      path: '/session',
      replace: true,
      query: { redirect: '/user', reason: 'unavailable' },
    })
    expect(store.user).not.toBeNull()
  })
  it('does not clear a valid session when exact permission or role is missing', async () => {
    const store = session(1, [])
    const guard = createAccessGuard(() => store)
    const target = location('/admin', { requiresAuth: true, roles: [1] })
    target.meta.permissions = ['admin:select']
    expect(await guard(target)).toEqual({ path: '/forbidden', replace: true })
    expect(store.phase).toBe('authenticated')
    expect(store.user?.roleId).toBe(1)
  })
  it('bounds repeated session changes without allowing an unstable identity', async () => {
    const store = session()
    store.ensureReady = vi.fn(async () => {
      store.generation += 1
    })
    expect(await createAccessGuard(() => store)(location())).toEqual({
      path: '/session',
      replace: true,
      query: { redirect: '/user', reason: 'changed' },
    })
    expect(store.ensureReady).toHaveBeenCalledTimes(3)
  })
  it('runs the same guard with actual Vue memory navigation', async () => {
    const store = session(4)
    const routes: RouteRecordRaw[] = [
      { path: '/', component: { template: '<div />' } },
      { path: '/session', component: { template: '<div />' } },
      { path: '/forbidden', component: { template: '<div />' } },
      {
        path: '/coach',
        component: { template: '<div />' },
        meta: { requiresAuth: true, roles: [4] },
      },
      {
        path: '/admin',
        component: { template: '<div />' },
        meta: { requiresAuth: true, roles: [1] },
      },
    ]
    const router = createRouter({ history: createMemoryHistory(), routes })
    router.beforeEach(createAccessGuard(() => store))
    await router.push('/coach')
    expect(router.currentRoute.value.path).toBe('/coach')
    await router.push('/admin')
    expect(router.currentRoute.value.path).toBe('/forbidden')
    store.user = null
    store.phase = 'anonymous'
    await router.push('/coach')
    expect(router.currentRoute.value.path).toBe('/session')
    expect(router.currentRoute.value.query.redirect).toBe('/coach')
  })
})

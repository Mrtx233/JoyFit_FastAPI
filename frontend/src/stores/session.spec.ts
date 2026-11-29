import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import * as auth from '../api/auth'
import { ApiError, StaleSessionError } from '../api/http'
import { LogoutUnconfirmedError, SESSION_STORAGE_KEY, useSessionStore } from './session'
import type { AuthSession, Me, RoleId } from '../types/session'

vi.mock('../api/auth', async (original) => ({
  ...(await original<typeof auth>()),
  getMe: vi.fn(),
  login: vi.fn(),
  refresh: vi.fn(),
  logout: vi.fn(),
}))
const expiry = () => new Date(Date.now() + 3_600_000).toISOString()
const me = (userId = 1, roleId: RoleId = 3): Me => ({
  user: { userId, roleId, username: `合成账号${userId}`, realName: null, phone: null, status: 1 },
  permissions: ['profile:all'],
})
const session = (id = 1): AuthSession => ({
  ...me(id),
  token: `synthetic-token-${id}`,
  tokenType: 'Bearer',
  expiresAt: expiry(),
})
const cache = (id = 1, extra = {}) =>
  localStorage.setItem(
    SESSION_STORAGE_KEY,
    JSON.stringify({ version: 1, token: `synthetic-token-${id}`, expiresAt: expiry(), ...extra }),
  )
function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}
let store: ReturnType<typeof useSessionStore>
beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
  setActivePinia(createPinia())
  store = useSessionStore()
})
afterEach(() => {
  store.$dispose()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('Pinia会话：服务端权威与本地世代隔离（HTTP层单独测试）', () => {
  it('缺失缓存为游客，不请求身份', async () => {
    await store.ensureReady()
    expect(store.phase).toBe('anonymous')
    expect(auth.getMe).not.toHaveBeenCalled()
  })
  it.each([
    'bad json',
    'null',
    '[]',
    '{"version":1,"token":""}',
    '{"version":1,"token":"bad token"}',
  ])('拒绝坏缓存%s', async (raw) => {
    localStorage.setItem(SESSION_STORAGE_KEY, raw)
    await store.ensureReady()
    expect(store.user).toBeNull()
    expect(store.phase).toBe('anonymous')
    expect(auth.getMe).not.toHaveBeenCalled()
  })
  it('缓存角色/权限不权威，GET/me完成前不放行，且只持久必要凭据', async () => {
    cache(1, { user: { roleId: 1 }, permissions: ['admin:select'] })
    const result = deferred<Me>()
    vi.mocked(auth.getMe).mockReturnValueOnce(result.promise)
    const pending = store.ensureReady()
    expect(store.phase).toBe('restoring')
    expect(store.user).toBeNull()
    expect(store.hasPermission('admin:select')).toBe(false)
    result.resolve(me(1, 3))
    await pending
    expect(store.user?.roleId).toBe(3)
    vi.mocked(auth.login).mockResolvedValueOnce(session(2))
    await store.login({ username: '合成', password: '  合成密码  ' })
    expect(Object.keys(JSON.parse(localStorage.getItem(SESSION_STORAGE_KEY)!)).sort()).toEqual([
      'expiresAt',
      'token',
      'version',
    ])
  })
  it('bootstrap同代single-flight，重试503且不清Token、不信旧身份', async () => {
    cache()
    const result = deferred<Me>()
    vi.mocked(auth.getMe).mockReturnValueOnce(result.promise)
    const a = store.ensureReady()
    const b = store.ensureReady()
    expect(auth.getMe).toHaveBeenCalledOnce()
    result.reject(new ApiError(503))
    await Promise.all([a, b])
    expect(store.phase).toBe('unavailable')
    expect(store.token).toBe('synthetic-token-1')
    expect(store.user).toBeNull()
    vi.mocked(auth.getMe).mockResolvedValueOnce(me())
    await store.reload()
    expect(store.phase).toBe('authenticated')
  })
  it.each([403, 503])('身份核验%s保持关闭受限页但保留可重试凭据', async (status) => {
    cache()
    vi.mocked(auth.getMe).mockRejectedValueOnce(new ApiError(status))
    await store.ensureReady()
    expect(store.phase).toBe('unavailable')
    expect(store.token).not.toBeNull()
    expect(store.permissions).toEqual([])
  })
  it('身份401只清当前缓存', async () => {
    cache()
    vi.mocked(auth.getMe).mockRejectedValueOnce(new ApiError(401))
    await store.ensureReady()
    expect(store.phase).toBe('anonymous')
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull()
  })
  it.each(['success', '401', '503'])(
    '无storage事件的换账号也隔离旧bootstrap %s',
    async (outcome) => {
      cache(1)
      const old = deferred<Me>()
      vi.mocked(auth.getMe).mockReturnValueOnce(old.promise)
      const pending = store.ensureReady()
      cache(2)
      vi.mocked(auth.getMe).mockResolvedValueOnce(me(2))
      await store.ensureReady()
      if (outcome === 'success') old.resolve(me(1, 1))
      else old.reject(new ApiError(Number(outcome)))
      await pending
      expect(store.user?.userId).toBe(2)
      expect(store.phase).toBe('authenticated')
      expect(store.token).toBe('synthetic-token-2')
    },
  )
  it('storage事件从实际存储恢复，不相信事件自带身份/伪缓存', async () => {
    await store.startSync()
    cache(2)
    vi.mocked(auth.getMe).mockResolvedValueOnce(me(2, 4))
    window.dispatchEvent(
      new StorageEvent('storage', { key: SESSION_STORAGE_KEY, newValue: '{"user":{"roleId":1}}' }),
    )
    await vi.waitFor(() => expect(store.phase).toBe('authenticated'))
    expect(store.user?.roleId).toBe(4)
    localStorage.clear()
    window.dispatchEvent(new StorageEvent('storage', { key: null }))
    expect(store.phase).toBe('anonymous')
  })
  it('注销网络失败仅退出本地并抛安全错误，401正常结束', async () => {
    vi.mocked(auth.login).mockResolvedValueOnce(session())
    await store.login({ username: '合成', password: '  合成密码  ' })
    vi.mocked(auth.logout).mockRejectedValueOnce(new ApiError(0, '网络连接失败'))
    await expect(store.logout()).rejects.toMatchObject({ status: 0 })
    expect(store.phase).toBe('anonymous')
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull()
    vi.mocked(auth.login).mockResolvedValueOnce(session())
    await store.login({ username: '合成', password: '  合成密码  ' })
    vi.mocked(auth.logout).mockRejectedValueOnce(new ApiError(401))
    await expect(store.logout()).resolves.toBeUndefined()
    expect(store.phase).toBe('anonymous')
  })
  it.each([true, false])('旧注销%s不能清新账号，失败也不重置新身份', async (success) => {
    cache(1)
    vi.mocked(auth.getMe).mockResolvedValueOnce(me(1))
    await store.ensureReady()
    const old = deferred<null>()
    vi.mocked(auth.logout).mockReturnValueOnce(old.promise)
    const pending = store.logout().catch(() => undefined)
    cache(2)
    vi.mocked(auth.getMe).mockResolvedValueOnce(me(2))
    await store.ensureReady()
    if (success) old.resolve(null)
    else old.reject(new ApiError(0))
    await pending
    expect(store.user?.userId).toBe(2)
    expect(store.token).toBe('synthetic-token-2')
  })
  it('刷新同代仅一次消费，换新后旧快照失效且不重放其他请求', async () => {
    cache()
    vi.mocked(auth.getMe).mockResolvedValueOnce(me())
    await store.ensureReady()
    const snapshot = store.capture()
    const result = deferred<AuthSession>()
    vi.mocked(auth.refresh).mockReturnValueOnce(result.promise)
    const a = store.refresh()
    const b = store.refresh()
    expect(auth.refresh).toHaveBeenCalledOnce()
    result.resolve({ ...session(1), token: 'synthetic-rotated' })
    await Promise.all([a, b])
    expect(auth.refresh).toHaveBeenCalledOnce()
    expect(store.token).toBe('synthetic-rotated')
    expect(store.isCurrent(snapshot)).toBe(false)
  })
  it('旧刷新晚回不能覆盖跨标签新账号', async () => {
    cache()
    vi.mocked(auth.getMe).mockResolvedValueOnce(me())
    await store.ensureReady()
    const old = deferred<AuthSession>()
    vi.mocked(auth.refresh).mockReturnValueOnce(old.promise)
    const pending = store.refresh()
    cache(2)
    vi.mocked(auth.getMe).mockResolvedValueOnce(me(2))
    await store.ensureReady()
    old.resolve({ ...session(1), token: 'synthetic-rotated-A' })
    await expect(pending).rejects.toBeInstanceOf(StaleSessionError)
    expect(store.user?.userId).toBe(2)
  })
  it('存储不可用时保持当前内存会话，不读回旧缓存', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('unavailable')
    })
    vi.mocked(auth.login).mockResolvedValueOnce(session(2))
    await store.login({ username: '合成', password: '  合成密码  ' })
    expect(store.storageAvailable).toBe(false)
    expect(store.capture().token).toBe('synthetic-token-2')
    expect(store.user?.userId).toBe(2)
  })
  it('到期计时器关闭受限身份并清理缓存', async () => {
    vi.useFakeTimers()
    vi.mocked(auth.login).mockResolvedValueOnce({
      ...session(),
      expiresAt: new Date(Date.now() + 1000).toISOString(),
    })
    await store.login({ username: '合成', password: '  合成密码  ' })
    await nextTick()
    await vi.advanceTimersByTimeAsync(1001)
    expect(store.phase).toBe('anonymous')
    expect(store.user).toBeNull()
  })
  it('登录失败保留原身份；重复登录不发第二个请求；原密码空格保留', async () => {
    cache()
    vi.mocked(auth.getMe).mockResolvedValueOnce(me())
    await store.ensureReady()
    const result = deferred<AuthSession>()
    vi.mocked(auth.login).mockReturnValueOnce(result.promise)
    const pending = store.login({ username: '合成', password: '  合成密码  ' })
    await expect(store.login({ username: '合成', password: '其他密码' })).rejects.toMatchObject({
      status: 409,
    })
    result.reject(new ApiError(401))
    await expect(pending).rejects.toMatchObject({ status: 401 })
    expect(store.user?.userId).toBe(1)
    expect(auth.login).toHaveBeenCalledWith({ username: '合成', password: '  合成密码  ' })
  })
})

describe('登录旧响应与长过期定时器', () => {
  it('旧登录响应不能覆盖未派发storage事件的新账号', async () => {
    const old = deferred<AuthSession>()
    vi.mocked(auth.login).mockReturnValueOnce(old.promise)
    const pending = store.login({ username: '合成A', password: '合成密码' })
    cache(2)
    vi.mocked(auth.getMe).mockResolvedValueOnce(me(2))
    await store.ensureReady()
    old.resolve(session(1))
    await expect(pending).rejects.toBeInstanceOf(StaleSessionError)
    expect(store.user?.userId).toBe(2)
  })
  it('长过期时间分段安排，不因setTimeout整数上限提前退出', async () => {
    vi.useFakeTimers()
    vi.mocked(auth.login).mockResolvedValueOnce({
      ...session(),
      expiresAt: new Date(Date.now() + 2_147_484_647).toISOString(),
    })
    await store.login({ username: '合成', password: '合成密码' })
    await nextTick()
    await vi.advanceTimersByTimeAsync(2_147_483_647)
    expect(store.phase).toBe('authenticated')
    await vi.advanceTimersByTimeAsync(1001)
    expect(store.phase).toBe('anonymous')
  })
})

describe('退出意图与在途刷新串行化', () => {
  beforeEach(() => {
    vi.mocked(auth.getMe).mockReset()
    vi.mocked(auth.login).mockReset()
    vi.mocked(auth.refresh).mockReset()
    vi.mocked(auth.logout).mockReset()
  })
  async function signIn() {
    vi.mocked(auth.login).mockResolvedValueOnce(session())
    await store.login({ username: '合成', password: '合成密码' })
  }
  it('退出等待原会话刷新完成，吊销明确的新Token，且不被刷新复活', async () => {
    await signIn()
    const rotating = deferred<AuthSession>()
    const ending = deferred<null>()
    const sentTokens: (string | null)[] = []
    vi.mocked(auth.refresh).mockReturnValueOnce(rotating.promise)
    vi.mocked(auth.logout).mockImplementationOnce(() => {
      sentTokens.push(store.capture().token)
      return ending.promise
    })
    const refreshPending = store.refresh()
    const logoutPending = store.logout()
    const logoutCallsBeforeRotation = vi.mocked(auth.logout).mock.calls.length
    await expect(store.refresh()).rejects.toMatchObject({ status: 409 })
    rotating.resolve({ ...session(), token: 'synthetic-rotated' })
    await refreshPending
    await vi.waitFor(() => expect(auth.logout).toHaveBeenCalledOnce())
    const repeatedLogout = store.logout()
    ending.resolve(null)
    await Promise.all([logoutPending, repeatedLogout])
    expect(logoutCallsBeforeRotation).toBe(0)
    expect(sentTokens).toEqual(['synthetic-rotated'])
    expect(store.phase).toBe('anonymous')
    expect(store.token).toBeNull()
  })
  it('退出已发出时拒绝同会话新刷新，并合并重复退出', async () => {
    await signIn()
    const ending = deferred<null>()
    vi.mocked(auth.logout).mockReturnValueOnce(ending.promise)
    vi.mocked(auth.refresh).mockResolvedValueOnce({ ...session(), token: 'synthetic-rotated' })
    const first = store.logout()
    const second = store.logout()
    const refreshOutcome = store.refresh().catch((failure: unknown) => failure)
    await Promise.resolve()
    ending.resolve(null)
    const [failure] = await Promise.all([refreshOutcome, first, second])
    expect(failure).toMatchObject({ status: 409 })
    expect(auth.refresh).not.toHaveBeenCalled()
    expect(auth.logout).toHaveBeenCalledOnce()
    expect(store.phase).toBe('anonymous')
  })
  it.each(['storage', 'login'])('等待刷新期间%s换号使旧退出失效，不吊销新账号', async (mode) => {
    await signIn()
    const rotating = deferred<AuthSession>()
    vi.mocked(auth.refresh).mockReturnValueOnce(rotating.promise)
    vi.mocked(auth.logout).mockResolvedValue(null)
    const refreshPending = store.refresh().catch((failure: unknown) => failure)
    const logoutPending = store.logout()
    if (mode === 'storage') {
      cache(2)
      vi.mocked(auth.getMe).mockResolvedValueOnce(me(2))
      await store.ensureReady()
    } else {
      vi.mocked(auth.login).mockResolvedValueOnce(session(2))
      await store.login({ username: '合成2', password: '合成密码' })
    }
    rotating.resolve({ ...session(), token: 'synthetic-rotated' })
    await Promise.all([refreshPending, logoutPending])
    expect(auth.logout).not.toHaveBeenCalled()
    expect(store.user?.userId).toBe(2)
    expect(store.token).toBe('synthetic-token-2')
  })
  it('刷新网络失败后仍尝试退出原会话，不重放刷新', async () => {
    await signIn()
    const rotating = deferred<AuthSession>()
    vi.mocked(auth.refresh).mockReturnValueOnce(rotating.promise)
    vi.mocked(auth.logout).mockResolvedValueOnce(null)
    const refreshPending = store.refresh().catch((failure: unknown) => failure)
    const logoutPending = store.logout()
    const logoutCallsBeforeRotation = vi.mocked(auth.logout).mock.calls.length
    rotating.reject(new ApiError(503))
    await Promise.all([refreshPending, logoutPending])
    expect(logoutCallsBeforeRotation).toBe(0)
    expect(auth.logout).toHaveBeenCalledOnce()
    expect(auth.refresh).toHaveBeenCalledOnce()
    expect(store.phase).toBe('anonymous')
  })
  it('在途刷新401已清会话时退出正常结束，不再发无身份注销', async () => {
    await signIn()
    const original = store.capture()
    const rotating = deferred<AuthSession>()
    vi.mocked(auth.refresh).mockReturnValueOnce(rotating.promise)
    const refreshPending = store.refresh().catch((failure: unknown) => failure)
    const logoutPending = store.logout()
    // 模拟真实HTTP边界收到当前401后的定向清理。
    store.clearIfCurrent(original)
    rotating.reject(new ApiError(401))
    await expect(logoutPending).resolves.toBeUndefined()
    await refreshPending
    expect(auth.logout).not.toHaveBeenCalled()
    expect(store.phase).toBe('anonymous')
  })
  it('跟随刷新后的注销网络失败仍清本地，并保留未确认吊销错误', async () => {
    await signIn()
    const original = store.capture()
    const rotating = deferred<AuthSession>()
    vi.mocked(auth.refresh).mockReturnValueOnce(rotating.promise)
    vi.mocked(auth.logout).mockRejectedValueOnce(new ApiError(0, '网络连接失败'))
    const refreshPending = store.refresh()
    const logoutPending = store.logout().catch((failure: unknown) => failure)
    rotating.resolve({ ...session(), token: 'synthetic-rotated' })
    const [failure] = await Promise.all([logoutPending, refreshPending])
    expect(failure).toBeInstanceOf(LogoutUnconfirmedError)
    expect(failure).toMatchObject({ status: 0, message: '网络连接失败' })
    const error = failure as LogoutUnconfirmedError
    expect(error.clearedSnapshot).toEqual({ generation: original.generation + 2, token: null })
    expect(store.isCurrent(error.clearedSnapshot!)).toBe(true)
    expect(auth.logout).toHaveBeenCalledOnce()
    expect(store.phase).toBe('anonymous')
    expect(store.token).toBeNull()
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull()
  })
  it('旧注销网络失败不清换号后的身份，且不携带可在新会话显示的清理快照', async () => {
    await signIn()
    const ending = deferred<null>()
    vi.mocked(auth.logout).mockReturnValueOnce(ending.promise)
    const pending = store.logout().catch((failure: unknown) => failure)
    cache(2)
    vi.mocked(auth.getMe).mockResolvedValueOnce(me(2))
    await store.ensureReady()
    ending.reject(new ApiError(0, '网络连接失败'))
    const failure = await pending
    expect(failure).toBeInstanceOf(LogoutUnconfirmedError)
    expect(failure).toMatchObject({ status: 0, clearedSnapshot: null })
    expect(store.user?.userId).toBe(2)
    expect(store.token).toBe('synthetic-token-2')
  })
  it('未确认错误只携带安全状态与本次清理快照，换号后不能再匹配', async () => {
    await signIn()
    const original = store.capture()
    vi.mocked(auth.logout).mockRejectedValueOnce(new Error('synthetic-private-cause'))
    const failure = (await store
      .logout()
      .catch((caught: unknown) => caught)) as LogoutUnconfirmedError
    expect(failure).toBeInstanceOf(LogoutUnconfirmedError)
    expect(failure.clearedSnapshot).toEqual({ generation: original.generation + 1, token: null })
    expect(store.isCurrent(failure.clearedSnapshot!)).toBe(true)
    expect(JSON.stringify(failure)).not.toMatch(/synthetic-private|token-1|cause|config|response/)
    vi.mocked(auth.login).mockResolvedValueOnce(session(2))
    await store.login({ username: '合成2', password: '合成密码' })
    vi.mocked(auth.logout).mockResolvedValueOnce(null)
    await store.logout()
    expect(store.phase).toBe('anonymous')
    expect(store.isCurrent(failure.clearedSnapshot!)).toBe(false)
  })
})

import { computed, onScopeDispose, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import * as auth from '../api/auth'
import { ApiError, bindHttpSession, RequestCancelledError, StaleSessionError } from '../api/http'
import type { AuthSession, SafeUser, SessionSnapshot } from '../types/session'

export const SESSION_STORAGE_KEY = 'joyfit.session.v1'
export type SessionPhase = 'anonymous' | 'restoring' | 'authenticated' | 'unavailable'

export class LogoutUnconfirmedError extends ApiError {
  constructor(
    failure: unknown,
    readonly clearedSnapshot: SessionSnapshot | null,
  ) {
    super(
      failure instanceof ApiError ? failure.status : 0,
      failure instanceof ApiError ? failure.message : undefined,
      failure instanceof ApiError ? failure.errors : [],
    )
  }
}

export const useSessionStore = defineStore('session', () => {
  const token = ref<string | null>(null)
  const expiresAt = ref<string | null>(null)
  const user = ref<SafeUser | null>(null)
  const permissions = ref<string[]>([])
  const phase = ref<SessionPhase>('anonymous')
  const generation = ref(0)
  const storageAvailable = ref(true)
  const error = ref<string | null>(null)
  let seen: string | null | undefined
  let stopStorage: (() => void) | undefined
  let expiryTimer: ReturnType<typeof setTimeout> | undefined
  let bootstrapFlight: { generation: number; promise: Promise<void> } | undefined
  let refreshFlight: { generation: number; promise: Promise<void> } | undefined
  let logoutFlight: { snapshot: SessionSnapshot; promise: Promise<void> } | undefined
  let loginFlight = false

  const sameSnapshot = (left: SessionSnapshot, right: SessionSnapshot) =>
    left.generation === right.generation && left.token === right.token

  function transition(nextToken: string | null, expiry: string | null) {
    generation.value++
    token.value = nextToken
    expiresAt.value = expiry
    user.value = null
    permissions.value = []
    phase.value = nextToken ? 'restoring' : 'anonymous'
    error.value = null
  }
  function persist() {
    if (!storageAvailable.value) return
    const raw = token.value
      ? JSON.stringify({ version: 1, token: token.value, expiresAt: expiresAt.value })
      : null
    try {
      if (raw === null) localStorage.removeItem(SESSION_STORAGE_KEY)
      else localStorage.setItem(SESSION_STORAGE_KEY, raw)
      seen = raw
    } catch {
      storageAvailable.value = false
    }
  }
  function reconcile() {
    if (storageAvailable.value) {
      try {
        const raw = localStorage.getItem(SESSION_STORAGE_KEY)
        if (raw !== seen) {
          seen = raw
          let cached: unknown
          try {
            cached = raw === null ? null : JSON.parse(raw)
          } catch {
            cached = null
          }
          const item = cached as Partial<{
            version: number
            token: string
            expiresAt: string
          }> | null
          if (
            item &&
            item.version === 1 &&
            auth.validToken(item.token) &&
            auth.validExpiry(item.expiresAt)
          )
            transition(item.token, item.expiresAt)
          else if (token.value || phase.value !== 'anonymous') transition(null, null)
        }
      } catch {
        storageAvailable.value = false
      }
    }
    if (token.value && (!expiresAt.value || Date.parse(expiresAt.value) <= Date.now())) {
      transition(null, null)
      persist()
    }
  }
  function capture(): SessionSnapshot {
    reconcile()
    return Object.freeze({ generation: generation.value, token: token.value })
  }
  function isCurrent(snapshot: SessionSnapshot) {
    reconcile()
    return generation.value === snapshot.generation && token.value === snapshot.token
  }
  function clearIfCurrent(snapshot: SessionSnapshot) {
    if (!isCurrent(snapshot)) return false
    transition(null, null)
    persist()
    return true
  }
  const unbindHttp = bindHttpSession({ capture, isCurrent, clearIfCurrent })

  function ensureReady(): Promise<void> {
    const snapshot = capture()
    if (!snapshot.token || (phase.value === 'authenticated' && user.value)) return Promise.resolve()
    if (bootstrapFlight?.generation === snapshot.generation) return bootstrapFlight.promise
    phase.value = 'restoring'
    const promise = (async () => {
      try {
        const identity = await auth.getMe()
        if (!isCurrent(snapshot)) return
        user.value = identity.user
        permissions.value = identity.permissions
        phase.value = 'authenticated'
        error.value = null
      } catch (failure) {
        if (!isCurrent(snapshot)) return
        if (failure instanceof ApiError && failure.status === 401) {
          clearIfCurrent(snapshot)
          return
        }
        user.value = null
        permissions.value = []
        phase.value = 'unavailable'
        error.value = failure instanceof ApiError ? failure.message : '暂时无法验证身份，请重试'
      }
    })()
    bootstrapFlight = { generation: snapshot.generation, promise }
    void promise.finally(() => {
      if (bootstrapFlight?.promise === promise) bootstrapFlight = undefined
    })
    return promise
  }
  function reload(): Promise<void> {
    reconcile()
    if (bootstrapFlight?.generation === generation.value) return bootstrapFlight.promise
    if (token.value) {
      user.value = null
      permissions.value = []
      phase.value = 'restoring'
    }
    return ensureReady()
  }
  function accept(next: AuthSession, snapshot: SessionSnapshot) {
    if (!isCurrent(snapshot)) throw new StaleSessionError()
    transition(next.token, next.expiresAt)
    persist()
    user.value = next.user
    permissions.value = next.permissions
    phase.value = 'authenticated'
    // 不再次读取存储；跨标签可能已换号，退出只能跟随本次明确接受的会话。
    return Object.freeze({ generation: generation.value, token: token.value })
  }
  async function login(input: auth.LoginInput, signal?: AbortSignal) {
    if (loginFlight) throw new ApiError(409, '登录请求正在处理中')
    const snapshot = capture()
    loginFlight = true
    try {
      if (signal?.aborted) throw new RequestCancelledError()
      const result = await (signal ? auth.login(input, signal) : auth.login(input))
      if (signal?.aborted) throw new RequestCancelledError()
      return accept(result, snapshot)
    } finally {
      loginFlight = false
    }
  }
  function refresh(): Promise<void> {
    const snapshot = capture()
    if (!snapshot.token) return Promise.reject(new ApiError(401))
    if (logoutFlight && sameSnapshot(logoutFlight.snapshot, snapshot))
      return Promise.reject(new ApiError(409, '退出请求正在处理中'))
    if (refreshFlight?.generation === snapshot.generation) return refreshFlight.promise
    const promise = (async () => {
      const nextSnapshot = accept(await auth.refresh(), snapshot)
      if (logoutFlight && sameSnapshot(logoutFlight.snapshot, snapshot))
        logoutFlight.snapshot = nextSnapshot
    })()
    refreshFlight = { generation: snapshot.generation, promise }
    void promise
      .finally(() => {
        if (refreshFlight?.promise === promise) refreshFlight = undefined
      })
      .catch(() => undefined)
    return promise
  }
  function logout(): Promise<void> {
    const snapshot = capture()
    if (!snapshot.token) return Promise.resolve()
    if (logoutFlight && sameSnapshot(logoutFlight.snapshot, snapshot)) return logoutFlight.promise
    const rotating =
      refreshFlight?.generation === snapshot.generation ? refreshFlight.promise : undefined
    const intent = { snapshot, promise: Promise.resolve() }
    logoutFlight = intent
    const promise = (async () => {
      if (rotating) {
        try {
          await rotating
        } catch {
          // 刷新失败也继续退出仍匹配的原会话，不重放刷新或切换到其他账号。
        }
      }
      if (!isCurrent(intent.snapshot)) return
      let failed = false
      let failure: unknown
      try {
        await auth.logout()
      } catch (caught) {
        if (!(caught instanceof ApiError && caught.status === 401)) {
          failed = true
          failure = caught
        }
      }
      const cleared = clearIfCurrent(intent.snapshot)
      if (failed)
        throw new LogoutUnconfirmedError(
          failure,
          cleared
            ? Object.freeze({ generation: intent.snapshot.generation + 1, token: null })
            : null,
        )
    })()
    intent.promise = promise
    void promise
      .finally(() => {
        if (logoutFlight === intent) logoutFlight = undefined
      })
      .catch(() => undefined)
    return promise
  }
  function hasPermission(code: string) {
    reconcile()
    return phase.value === 'authenticated' && permissions.value.includes(code)
  }
  function startSync() {
    if (!stopStorage) {
      const listener = (event: StorageEvent) => {
        if (event.key !== null && event.key !== SESSION_STORAGE_KEY) return
        reconcile()
        void ensureReady()
      }
      window.addEventListener('storage', listener)
      stopStorage = () => {
        window.removeEventListener('storage', listener)
        stopStorage = undefined
      }
    }
    reconcile()
    return ensureReady()
  }
  function scheduleExpiry() {
    if (expiryTimer) clearTimeout(expiryTimer)
    if (!token.value || !expiresAt.value) return
    const remaining = Date.parse(expiresAt.value) - Date.now()
    expiryTimer = setTimeout(
      () => {
        reconcile()
        scheduleExpiry()
      },
      Math.min(Math.max(remaining, 1), 2_147_483_647),
    )
  }
  watch([token, expiresAt], scheduleExpiry)
  onScopeDispose(() => {
    stopStorage?.()
    if (expiryTimer) clearTimeout(expiryTimer)
    unbindHttp()
  })
  const authenticated = computed(() => phase.value === 'authenticated' && user.value !== null)
  return {
    token,
    expiresAt,
    user,
    permissions,
    phase,
    generation,
    error,
    storageAvailable,
    authenticated,
    capture,
    isCurrent,
    clearIfCurrent,
    ensureReady,
    reload,
    login,
    refresh,
    logout,
    hasPermission,
    startSync,
  }
})

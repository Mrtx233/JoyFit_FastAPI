import {
  getCurrentInstance,
  getCurrentScope,
  onActivated,
  onDeactivated,
  onScopeDispose,
  ref,
  shallowRef,
  watch,
} from 'vue'
import { ApiError, StaleSessionError } from '../api/http'
import { useSessionStore } from '../stores/session'

export function requestErrorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : '请求失败，请稍后重试。'
}

export function useLatestRequest<T>() {
  const session = useSessionStore()
  const data = shallowRef<T>()
  const loading = ref(false)
  const error = ref<string | null>(null)
  let sequence = 0
  let disposed = false
  let paused = false
  let controller: AbortController | null = null

  function cancel(clear = false) {
    sequence += 1
    controller?.abort()
    controller = null
    loading.value = false
    error.value = null
    if (clear) data.value = undefined
  }

  async function run(task: (signal: AbortSignal) => Promise<T>): Promise<T | undefined> {
    if (disposed || paused) return undefined
    // capture可能同步收敛跨标签缓存，先完成会话变更再登记本次代数。
    const snapshot = session.capture()
    if (disposed || paused) return undefined
    cancel()
    const ticket = sequence
    const requestController = new AbortController()
    controller = requestController
    const current = () =>
      !disposed &&
      !paused &&
      sequence === ticket &&
      !requestController.signal.aborted &&
      session.isCurrent(snapshot)
    loading.value = true
    try {
      const result = await task(requestController.signal)
      if (!current()) return undefined
      data.value = result
      return result
    } catch (failure) {
      if (current() && !(failure instanceof StaleSessionError)) {
        error.value = requestErrorMessage(failure)
      }
      return undefined
    } finally {
      if (sequence === ticket) {
        loading.value = false
        controller = null
      }
    }
  }

  const stop = watch(
    () => session.generation,
    () => cancel(true),
    { flush: 'sync' },
  )
  function dispose() {
    disposed = true
    cancel(true)
    stop()
  }
  if (getCurrentScope()) onScopeDispose(dispose)
  // KeepAlive失活不会销毁scope；只恢复可调用状态，不自动重放读取或写入。
  if (getCurrentInstance()) {
    onDeactivated(() => {
      paused = true
      cancel(true)
    })
    onActivated(() => {
      paused = false
    })
  }

  return { data, loading, error, run, cancel, reset: () => cancel(true), dispose }
}

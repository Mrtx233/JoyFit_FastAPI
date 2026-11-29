import { getCurrentScope, onScopeDispose, toValue, watch } from 'vue'
import type { MaybeRefOrGetter } from 'vue'
import { StaleSessionError } from '../api/http'
import { useSessionStore } from '../stores/session'
import { useLatestRequest } from './useLatestRequest'

/** validate负责异步校验；task应立即发送带signal的写请求，不在task内先做异步校验。 */
export function useSubmitLock(
  scope?: MaybeRefOrGetter<string | number>,
  blocked?: MaybeRefOrGetter<boolean>,
) {
  const session = useSessionStore()
  const request = useLatestRequest<unknown>()
  const stop =
    scope === undefined
      ? () => undefined
      : watch(
          () => toValue(scope),
          () => request.reset(),
          { flush: 'sync' },
        )
  if (getCurrentScope()) onScopeDispose(stop)

  async function run<T>(
    task: (signal: AbortSignal) => Promise<T>,
    options: { validate?: (signal: AbortSignal) => boolean | void | Promise<boolean | void> } = {},
  ): Promise<T | undefined> {
    if (request.loading.value || (blocked !== undefined && toValue(blocked))) return undefined
    const snapshot = session.capture()
    const originalScope = scope === undefined ? undefined : toValue(scope)
    return (await request.run(async (signal) => {
      const valid = options.validate ? await options.validate(signal) : true
      if (
        signal.aborted ||
        !session.isCurrent(snapshot) ||
        (scope !== undefined && toValue(scope) !== originalScope)
      )
        throw new StaleSessionError()
      if (valid === false || (blocked !== undefined && toValue(blocked))) return undefined
      return task(signal)
    })) as T | undefined
  }

  return { pending: request.loading, error: request.error, run, cancel: request.reset }
}

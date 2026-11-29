/* eslint-disable vue/one-component-per-file -- KeepAlive测试需要真实宿主和缓存子组件。 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, KeepAlive, nextTick, reactive, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiError } from '../api/http'
import { useLatestRequest } from './useLatestRequest'

function makeSession() {
  const state = reactive({ generation: 0, token: 'account-a' as string | null })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
let session: ReturnType<typeof makeSession>
vi.mock('../stores/session', () => ({ useSessionStore: () => session }))
beforeEach(() => {
  session = makeSession()
})

describe('KeepAlive失活请求隔离', () => {
  it.each(['success', 'failure'] as const)(
    '失活后的旧%s不回写，激活不自动重放mutation',
    async (outcome) => {
      let request!: ReturnType<typeof useLatestRequest<string>>
      const active = ref(true)
      const Panel = defineComponent({
        name: 'CachedRequestPanel',
        setup() {
          request = useLatestRequest<string>()
          return () => h('p', request.data.value ?? 'empty')
        },
      })
      const Other = defineComponent({ name: 'OtherPanel', setup: () => () => h('p', 'other') })
      const Host = defineComponent({
        setup: () => () =>
          h(KeepAlive, null, { default: () => (active.value ? h(Panel) : h(Other)) }),
      })
      const wrapper = mount(Host)
      let resolve!: (value: string) => void
      let reject!: (reason: unknown) => void
      let signal: AbortSignal | undefined
      const pending = new Promise<string>((yes, no) => {
        resolve = yes
        reject = no
      })
      const mutation = vi.fn((value: AbortSignal) => {
        signal = value
        return pending
      })
      const old = request.run(mutation)
      active.value = false
      await nextTick()
      expect(signal?.aborted).toBe(true)
      const inactiveMutation = vi.fn(async () => 'must-not-run')
      await expect(request.run(inactiveMutation)).resolves.toBeUndefined()
      expect(inactiveMutation).not.toHaveBeenCalled()
      if (outcome === 'success') resolve('late-private-value')
      else reject(new ApiError(409, '旧错误'))
      await old
      expect(request.data.value).toBeUndefined()
      expect(request.error.value).toBeNull()
      active.value = true
      await nextTick()
      await flushPromises()
      expect(mutation).toHaveBeenCalledTimes(1)
      expect(wrapper.text()).toBe('empty')
      await expect(request.run(async () => 'fresh-value')).resolves.toBe('fresh-value')
      expect(request.data.value).toBe('fresh-value')
      wrapper.unmount()
    },
  )
})

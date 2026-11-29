import { beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, reactive, ref } from 'vue'
import { ApiError } from '../api/http'
import { useLatestRequest } from './useLatestRequest'
import { useSubmitLock } from './useSubmitLock'

function fakeSession() {
  const state = reactive({ generation: 0, token: 'account-a' as string | null })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
let session: ReturnType<typeof fakeSession>
vi.mock('../stores/session', () => ({ useSessionStore: () => session }))

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}

beforeEach(() => {
  session = fakeSession()
})

describe('useLatestRequest', () => {
  it('后发结果先返回时，前请求即使不遵守abort也不能覆盖', async () => {
    const scope = effectScope()
    const request = scope.run(() => useLatestRequest<string>())!
    const first = deferred<string>()
    let firstSignal: AbortSignal | undefined
    const old = request.run((signal) => {
      firstSignal = signal
      return first.promise
    })
    const current = request.run(async () => 'new')
    expect(firstSignal?.aborted).toBe(true)
    await expect(current).resolves.toBe('new')
    first.resolve('old')
    await expect(old).resolves.toBeUndefined()
    expect(request.data.value).toBe('new')
    scope.stop()
  })

  it('capture同步发现跨标签会话变化后，新上下文的请求仍可接受', async () => {
    const request = useLatestRequest<string>()
    const original = session.capture
    session.capture = () => {
      session.token = 'account-b'
      session.generation += 1
      session.capture = original
      return original()
    }
    await expect(request.run(async () => 'current-b')).resolves.toBe('current-b')
    expect(request.data.value).toBe('current-b')
    request.dispose()
  })

  it('旧请求失败不清除新结果或制造新错误', async () => {
    const request = useLatestRequest<string>()
    const first = deferred<string>()
    const old = request.run(() => first.promise)
    await request.run(async () => 'new')
    first.reject(new ApiError(409, '旧冲突'))
    await old
    expect(request.data.value).toBe('new')
    expect(request.error.value).toBeNull()
    request.dispose()
  })

  it('切换账号立即清空旧数据、中止待定请求，旧成功不回写', async () => {
    const request = useLatestRequest<string>()
    await request.run(async () => 'private-a')
    const pending = deferred<string>()
    let signal: AbortSignal | undefined
    const result = request.run((value) => {
      signal = value
      return pending.promise
    })
    session.token = 'account-b'
    session.generation += 1
    expect(signal?.aborted).toBe(true)
    expect(request.data.value).toBeUndefined()
    expect(request.loading.value).toBe(false)
    pending.resolve('late-private-a')
    await result
    expect(request.data.value).toBeUndefined()
    request.dispose()
  })

  it('卸载使晚到成功与失败均不落状态', async () => {
    const scope = effectScope()
    const request = scope.run(() => useLatestRequest<string>())!
    const pending = deferred<string>()
    const promise = request.run(() => pending.promise)
    scope.stop()
    pending.reject(new ApiError(500, '失败'))
    await promise
    expect(request.data.value).toBeUndefined()
    expect(request.error.value).toBeNull()
    await expect(request.run(async () => 'after-unmount')).resolves.toBeUndefined()
  })

  it('当前接口错误显示安全消息，刷新失败仍保留既有结果', async () => {
    const request = useLatestRequest<string>()
    await request.run(async () => 'original')
    await request.run(async () => {
      throw new ApiError(409, '请先调整排期')
    })
    expect(request.data.value).toBe('original')
    expect(request.error.value).toBe('请先调整排期')
    await request.run(async () => {
      throw { password: 'private' }
    })
    expect(request.error.value).toBe('请求失败，请稍后重试。')
    request.dispose()
  })
})

describe('useSubmitLock', () => {
  it('异步校验前立即上锁，同步重复点击只执行一次', async () => {
    const scope = effectScope()
    const lock = scope.run(() => useSubmitLock())!
    const validation = deferred<boolean>()
    const task = vi.fn(async () => 'saved')
    const validate = vi.fn(() => validation.promise)
    const first = lock.run(task, { validate })
    expect(lock.pending.value).toBe(true)
    await expect(lock.run(task, { validate })).resolves.toBeUndefined()
    expect(validate).toHaveBeenCalledTimes(1)
    expect(task).not.toHaveBeenCalled()
    validation.resolve(true)
    await expect(first).resolves.toBe('saved')
    expect(lock.pending.value).toBe(false)
    scope.stop()
  })

  it.each(['account', 'form'] as const)(
    '异步校验期间切换%s时不会发起实际写请求',
    async (change) => {
      const scope = effectScope()
      const form = ref('original')
      const lock = scope.run(() => useSubmitLock(form))!
      const validation = deferred<boolean>()
      const task = vi.fn(async () => 'must-not-send')
      const pending = lock.run(task, { validate: () => validation.promise })
      if (change === 'account') {
        session.token = 'b'
        session.generation += 1
      } else form.value = 'another-resource'
      validation.resolve(true)
      await expect(pending).resolves.toBeUndefined()
      expect(task).not.toHaveBeenCalled()
      scope.stop()
    },
  )

  it('校验返回false或校验期间开始上传时不发送写请求', async () => {
    const scope = effectScope()
    const blocked = ref(false)
    const lock = scope.run(() => useSubmitLock(undefined, blocked))!
    const task = vi.fn(async () => 'must-not-send')
    await lock.run(task, { validate: async () => false })
    const validation = deferred<boolean>()
    const pending = lock.run(task, { validate: () => validation.promise })
    blocked.value = true
    validation.resolve(true)
    await pending
    expect(task).not.toHaveBeenCalled()
    expect(lock.pending.value).toBe(false)
    scope.stop()
  })

  it('表单切换可提交新上下文，旧finally不解除新锁', async () => {
    const scope = effectScope()
    const form = ref(1)
    const lock = scope.run(() => useSubmitLock(form))!
    const first = deferred<string>()
    const second = deferred<string>()
    const old = lock.run(() => first.promise)
    form.value = 2
    const current = lock.run(() => second.promise)
    first.resolve('old')
    await expect(old).resolves.toBeUndefined()
    expect(lock.pending.value).toBe(true)
    second.resolve('new')
    await expect(current).resolves.toBe('new')
    expect(lock.pending.value).toBe(false)
    scope.stop()
  })

  it('失败不修改调用者草稿，上传进行时可阻止保存', async () => {
    const scope = effectScope()
    const uploading = ref(true)
    const draft = ref('保留草稿')
    const lock = scope.run(() => useSubmitLock(undefined, uploading))!
    const task = vi.fn(async () => {
      throw new ApiError(503, '请稍后重试')
    })
    await lock.run(task)
    expect(task).not.toHaveBeenCalled()
    uploading.value = false
    await lock.run(task)
    expect(lock.pending.value).toBe(false)
    expect(lock.error.value).toBe('请稍后重试')
    expect(draft.value).toBe('保留草稿')
    scope.stop()
  })
})

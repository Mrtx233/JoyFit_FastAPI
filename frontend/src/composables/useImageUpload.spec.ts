import { beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, reactive, ref, watch } from 'vue'
import { uploadImage } from '../api/uploads'
import { useImageUpload } from './useImageUpload'
import { MAX_IMAGE_BYTES } from '../types/upload'
import type { UploadImage } from '../types/upload'

let session: ReturnType<typeof fakeSession>
function fakeSession() {
  const state = reactive({ generation: 0, token: 'account-a' as string | null })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
vi.mock('../stores/session', () => ({ useSessionStore: () => session }))
vi.mock('../api/uploads', () => ({ uploadImage: vi.fn() }))
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((yes) => {
    resolve = yes
  })
  return { resolve, promise }
}
function image(id = 'synthetic'): UploadImage {
  return {
    imageId: `${id}.png`,
    url: `/uploads/avatar/${id}.png`,
    contentType: 'image/png',
    width: 2,
    height: 2,
    size: 4,
  }
}
const file = () => new File(['synthetic-image-bytes'], 'synthetic.png', { type: 'image/png' })
beforeEach(() => {
  session = fakeSession()
  vi.clearAllMocks()
  vi.mocked(uploadImage).mockReset()
})

describe('useImageUpload上下文隔离', () => {
  it.each([1, 2])('第%d次capture同步换号时不发送旧文件上传请求', async (captureCall) => {
    const scope = effectScope()
    const upload = scope.run(() => useImageUpload({ formKey: 'original-form' }))!
    vi.mocked(uploadImage).mockResolvedValueOnce(image())
    const capture = session.capture
    let calls = 0
    session.capture = () => {
      calls += 1
      if (calls === captureCall) {
        session.generation += 1
        session.token = 'new-account'
      }
      return capture()
    }
    await expect(upload.upload(file())).resolves.toBeUndefined()
    expect(uploadImage).not.toHaveBeenCalled()
    scope.stop()
  })

  it.each(['form', 'closed', 'disabled'] as const)(
    '请求登记的capture同步改变%s时不发送旧表单文件',
    async (change) => {
      const scope = effectScope()
      const formKey = ref('original-form')
      const active = ref(true)
      const disabled = ref(false)
      const upload = scope.run(() => useImageUpload({ formKey, active, disabled }))!
      vi.mocked(uploadImage).mockResolvedValueOnce(image())
      const capture = session.capture
      let calls = 0
      session.capture = () => {
        calls += 1
        if (calls === 2) {
          if (change === 'form') formKey.value = 'new-form'
          else if (change === 'closed') active.value = false
          else disabled.value = true
        }
        return capture()
      }
      await expect(upload.upload(file())).resolves.toBeUndefined()
      expect(uploadImage).not.toHaveBeenCalled()
      scope.stop()
    },
  )

  it('服务器返回前阻止保存，成功仅返回上传引用', async () => {
    const scope = effectScope()
    const upload = scope.run(() => useImageUpload({ formKey: 'avatar-a' }))!
    const pending = deferred<UploadImage>()
    vi.mocked(uploadImage).mockReturnValueOnce(pending.promise)
    const result = upload.upload(file())
    expect(upload.uploading.value).toBe(true)
    expect(upload.canSubmit.value).toBe(false)
    expect(uploadImage).toHaveBeenCalledWith(expect.any(File), expect.any(AbortSignal))
    pending.resolve(image())
    await expect(result).resolves.toEqual(image())
    expect(upload.canSubmit.value).toBe(true)
    scope.stop()
  })

  it.each(['account', 'form', 'close', 'unmount'] as const)(
    '切换%s后晚到的上传不能绑定',
    async (change) => {
      const scope = effectScope()
      const form = ref('avatar-a')
      const active = ref(true)
      const upload = scope.run(() => useImageUpload({ formKey: form, active }))!
      const pending = deferred<UploadImage>()
      vi.mocked(uploadImage).mockReturnValueOnce(pending.promise)
      const result = upload.upload(file())
      const signal = vi.mocked(uploadImage).mock.calls[0]?.[1]
      if (change === 'account') {
        session.token = 'b'
        session.generation += 1
      } else if (change === 'form') form.value = 'avatar-b'
      else if (change === 'close') {
        active.value = false
        active.value = true
      } else scope.stop()
      expect(signal?.aborted).toBe(true)
      pending.resolve(image())
      await expect(result).resolves.toBeUndefined()
      expect(upload.image.value).toBeUndefined()
      scope.stop()
    },
  )

  it('旧上传晚于新上传返回时不覆盖新图片', async () => {
    const scope = effectScope()
    const upload = scope.run(() => useImageUpload({ formKey: 1 }))!
    const pending = deferred<UploadImage>()
    vi.mocked(uploadImage).mockReturnValueOnce(pending.promise).mockResolvedValueOnce(image('new'))
    const old = upload.upload(file())
    await expect(upload.upload(file())).resolves.toEqual(image('new'))
    pending.resolve(image('old'))
    await expect(old).resolves.toBeUndefined()
    expect(upload.image.value?.imageId).toBe('new.png')
    scope.stop()
  })

  it.each(['account', 'reset', 'new-upload'] as const)(
    '请求已认可结果后、hook恢复前同步发生%s，不返回旧图片引用',
    async (change) => {
      const scope = effectScope()
      const upload = scope.run(() => useImageUpload({ formKey: 'same-form' }))!
      const oldImage = image('old')
      const newer = deferred<UploadImage>()
      vi.mocked(uploadImage).mockResolvedValueOnce(oldImage)
      if (change === 'new-upload') vi.mocked(uploadImage).mockReturnValueOnce(newer.promise)
      let changed = false
      let nextUpload: Promise<UploadImage | undefined> | undefined
      const stop = watch(
        upload.image,
        (value) => {
          if (!value || changed) return
          changed = true
          // 同步订阅在request写入data时执行，早于upload中await的恢复。
          if (change === 'account') {
            session.token = 'new-account'
            session.generation += 1
          } else if (change === 'reset') upload.reset()
          else nextUpload = upload.upload(file())
        },
        { flush: 'sync' },
      )
      await expect(upload.upload(file())).resolves.toBeUndefined()
      expect(changed).toBe(true)
      expect(upload.image.value).toBeUndefined()
      if (change === 'new-upload') {
        expect(upload.uploading.value).toBe(true)
        newer.resolve(image('new'))
        await expect(nextUpload).resolves.toEqual(image('new'))
        expect(upload.image.value?.imageId).toBe('new.png')
      }
      stop()
      scope.stop()
    },
  )

  it.each([
    [new File(['gif'], 'x.gif', { type: 'image/gif' }), '请选择PNG或JPEG图片。'],
    [new File([], 'x.png', { type: 'image/png' }), '图片不能为空。'],
    [
      new File([new Uint8Array(MAX_IMAGE_BYTES + 1)], 'x.png', { type: 'image/png' }),
      '图片不能超过5 MiB。',
    ],
  ])('客户端拒绝无效类型/空文件/超限，不发请求', async (invalid, message) => {
    const scope = effectScope()
    const upload = scope.run(() => useImageUpload({ formKey: 1 }))!
    await expect(upload.upload(invalid as File)).resolves.toBeUndefined()
    expect(upload.error.value).toBe(message)
    expect(uploadImage).not.toHaveBeenCalled()
    scope.stop()
  })

  it('无登录/不活动/禁用表单不能开始上传', async () => {
    const scope = effectScope()
    const active = ref(false)
    const disabled = ref(false)
    const upload = scope.run(() => useImageUpload({ formKey: 1, active, disabled }))!
    await upload.upload(file())
    expect(upload.canSubmit.value).toBe(false)
    active.value = true
    disabled.value = true
    await upload.upload(file())
    disabled.value = false
    session.token = null
    session.generation += 1
    await upload.upload(file())
    expect(upload.error.value).toBe('请先登录后上传图片。')
    expect(uploadImage).not.toHaveBeenCalled()
    scope.stop()
  })

  it('新的无效选择也使此前上传失效，错误不会被旧成功清掉', async () => {
    const scope = effectScope()
    const upload = scope.run(() => useImageUpload({ formKey: 1 }))!
    const pending = deferred<UploadImage>()
    vi.mocked(uploadImage).mockReturnValueOnce(pending.promise)
    const old = upload.upload(file())
    await upload.upload(new File(['gif'], 'x.gif', { type: 'image/gif' }))
    pending.resolve(image())
    await expect(old).resolves.toBeUndefined()
    expect(upload.error.value).toBe('请选择PNG或JPEG图片。')
    scope.stop()
  })
})

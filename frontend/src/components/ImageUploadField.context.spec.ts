import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive, ref, shallowRef } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import ImageUploadField from './ImageUploadField.vue'
import type { UploadImage } from '../types/upload'

function makeSession() {
  const state = reactive({ generation: 0, token: 'original-account' as string | null })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
function makeUpload() {
  return {
    image: shallowRef<UploadImage>(),
    uploading: ref(false),
    error: ref<string | null>(null),
    canSubmit: ref(true),
    upload: vi.fn<(file: File) => Promise<UploadImage | undefined>>(),
    reset: vi.fn(),
  }
}
let session: ReturnType<typeof makeSession>
let upload: ReturnType<typeof makeUpload>
vi.mock('../stores/session', () => ({ useSessionStore: () => session }))
vi.mock('../composables/useImageUpload', () => ({ useImageUpload: () => upload }))

const image: UploadImage = {
  imageId: 'approved.png',
  url: '/uploads/avatar/approved.png',
  contentType: 'image/png',
  width: 2,
  height: 2,
  size: 4,
}
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((yes) => {
    resolve = yes
  })
  return { resolve, promise }
}
function mountField() {
  const busy = vi.fn<(value: boolean) => void>()
  const update = vi.fn<(value: string | null) => void>()
  const uploaded = vi.fn<(value: UploadImage) => void>()
  const wrapper = mount(ImageUploadField, {
    props: { modelValue: '/avatar/original.png', formKey: 'original-form' },
    attrs: { onBusyChange: busy, 'onUpdate:modelValue': update, onUploaded: uploaded },
  })
  const input = wrapper.get('input')
  Object.defineProperty(input.element, 'files', {
    value: [new File(['synthetic'], 'new.png', { type: 'image/png' })],
  })
  return { wrapper, input, busy, update, uploaded }
}

beforeEach(() => {
  session = makeSession()
  upload = makeUpload()
})

describe('上传结果的组件最终接收边界', () => {
  it('选择文件时capture同步收敛新账号，不调用上传工具发送旧文件', async () => {
    const { wrapper, input, update, uploaded } = mountField()
    const capture = session.capture
    session.capture = () => {
      session.generation += 1
      session.token = 'new-account'
      return capture()
    }
    upload.upload.mockResolvedValueOnce(image)
    await input.trigger('change')
    await flushPromises()
    expect(upload.upload).not.toHaveBeenCalled()
    expect(update).not.toHaveBeenCalled()
    expect(uploaded).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it.each(['account', 'form', 'closed', 'disabled', 'new-result', 'unmount'] as const)(
    'hook已认可结果后、组件await恢复前发生%s，不绑定旧结果',
    async (change) => {
      const pending = deferred<UploadImage>()
      upload.upload.mockImplementation(async () => {
        upload.uploading.value = true
        upload.image.value = image
        // 模拟hook已通过自己的上下文检查，组件仍停在下一层await。
        const result = await pending.promise
        upload.uploading.value = false
        return result
      })
      const { wrapper, input, busy, update, uploaded } = mountField()
      await input.trigger('change')
      expect(upload.image.value).toBe(image)
      if (change === 'account') {
        session.token = 'new-account'
        session.generation += 1
      } else if (change === 'form') await wrapper.setProps({ formKey: 'another-form' })
      else if (change === 'closed') await wrapper.setProps({ active: false })
      else if (change === 'disabled') await wrapper.setProps({ disabled: true })
      else if (change === 'new-result')
        upload.image.value = { ...image, imageId: 'newer.png', url: '/uploads/avatar/newer.png' }
      else wrapper.unmount()
      pending.resolve(image)
      await flushPromises()
      expect(update).not.toHaveBeenCalled()
      expect(uploaded).not.toHaveBeenCalled()
      expect(busy).toHaveBeenCalled()
      if (change !== 'unmount') wrapper.unmount()
    },
  )

  it('busy在原生change处理内同步通知父层，卸载明确释放父层锁', async () => {
    const pending = deferred<UploadImage>()
    upload.upload.mockImplementation(async () => {
      upload.uploading.value = true
      upload.image.value = image
      return pending.promise
    })
    const { wrapper, input, busy, update, uploaded } = mountField()
    input.element.dispatchEvent(new Event('change', { bubbles: true }))
    expect(busy.mock.calls).toEqual([[false], [true]])
    wrapper.unmount()
    expect(busy.mock.calls.at(-1)).toEqual([false])
    pending.resolve(image)
    await flushPromises()
    expect(update).not.toHaveBeenCalled()
    expect(uploaded).not.toHaveBeenCalled()
  })
})

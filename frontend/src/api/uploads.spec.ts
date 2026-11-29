import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import { uploadImage } from './uploads'
vi.mock('./http', () => ({ requestData: vi.fn() }))
const image = {
  imageId: 'synthetic.png',
  url: '/uploads/avatar/synthetic.png',
  contentType: 'image/png',
  width: 3,
  height: 2,
  size: 10,
}
beforeEach(() => {
  vi.clearAllMocks()
})

describe('上传接口契约', () => {
  it('唯一file字段及AbortSignal，浏览器自行生成multipart boundary', async () => {
    const file = new File(['synthetic'], 'avatar.png', { type: 'image/png' })
    const controller = new AbortController()
    vi.mocked(requestData).mockResolvedValueOnce(image)
    await expect(uploadImage(file, controller.signal)).resolves.toEqual(image)
    const config = vi.mocked(requestData).mock.calls[0]?.[0]
    expect(config).toMatchObject({
      method: 'POST',
      url: '/uploads/images',
      signal: controller.signal,
    })
    expect(config?.data).toBeInstanceOf(FormData)
    expect([...(config?.data as FormData).keys()]).toEqual(['file'])
    expect(config?.headers).toBeUndefined()
  })

  it.each([
    { url: 'https://foreign.invalid/avatar.png' },
    { imageId: '../private.png', url: '/uploads/avatar/../private.png' },
    { contentType: 'image/svg+xml' },
    { width: 4097 },
    { width: 4096, height: 4096 },
    { size: 5 * 1024 * 1024 + 1 },
    { height: '2' },
  ])('拒绝图片响应越界/异源/错误类型：%j', async (change) => {
    vi.mocked(requestData).mockResolvedValueOnce({ ...image, ...change })
    await expect(uploadImage(new File(['x'], 'x.png', { type: 'image/png' }))).rejects.toThrow(
      '图片上传响应不符合API契约',
    )
  })
})

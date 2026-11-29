import { requestData } from './http'
import { MAX_IMAGE_BYTES } from '../types/upload'
import type { UploadImage } from '../types/upload'

function isUploadImage(value: unknown): value is UploadImage {
  if (!value || typeof value !== 'object') return false
  const image = value as Record<string, unknown>
  return (
    typeof image.imageId === 'string' &&
    /^[a-zA-Z0-9_-]+\.(png|jpg|jpeg)$/.test(image.imageId) &&
    image.url === `/uploads/avatar/${image.imageId}` &&
    (image.contentType === 'image/png' || image.contentType === 'image/jpeg') &&
    typeof image.width === 'number' &&
    Number.isInteger(image.width) &&
    image.width > 0 &&
    image.width <= 4096 &&
    typeof image.height === 'number' &&
    Number.isInteger(image.height) &&
    image.height > 0 &&
    image.height <= 4096 &&
    image.width * image.height <= 16_000_000 &&
    typeof image.size === 'number' &&
    Number.isInteger(image.size) &&
    image.size > 0 &&
    image.size <= MAX_IMAGE_BYTES
  )
}

export async function uploadImage(file: File, signal?: AbortSignal): Promise<UploadImage> {
  const form = new FormData()
  form.append('file', file)
  const value = await requestData<unknown>({
    method: 'POST',
    url: '/uploads/images',
    data: form,
    signal,
  })
  if (!isUploadImage(value)) throw new Error('图片上传响应不符合API契约')
  return value
}

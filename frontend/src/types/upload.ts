export interface UploadImage {
  imageId: string
  url: string
  contentType: 'image/png' | 'image/jpeg'
  width: number
  height: number
  size: number
}

export const MAX_IMAGE_BYTES = 5 * 1024 * 1024

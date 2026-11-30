import { computed, getCurrentScope, onScopeDispose, ref, toValue, watch } from 'vue'
import type { MaybeRefOrGetter } from 'vue'
import { uploadImage } from '../api/uploads'
import { StaleSessionError } from '../api/http'
import { useSessionStore } from '../stores/session'
import { MAX_IMAGE_BYTES } from '../types/upload'
import type { UploadImage } from '../types/upload'
import { useLatestRequest } from './useLatestRequest'

export function useImageUpload(options: {
  formKey: MaybeRefOrGetter<string | number>
  active?: MaybeRefOrGetter<boolean>
  disabled?: MaybeRefOrGetter<boolean>
}) {
  const session = useSessionStore()
  const request = useLatestRequest<UploadImage>()
  const validationError = ref<string | null>(null)
  const active = () => options.active === undefined || toValue(options.active)
  const disabled = () => options.disabled !== undefined && toValue(options.disabled)
  const error = computed(() => validationError.value ?? request.error.value)
  const canSubmit = computed(() => active() && !disabled() && !request.loading.value)

  function reset() {
    validationError.value = null
    request.reset()
  }

  async function upload(file: File): Promise<UploadImage | undefined> {
    const initiatingGeneration = session.generation
    const form = toValue(options.formKey)
    if (!active() || disabled()) return undefined
    reset()
    const snapshot = session.capture()
    const current = () =>
      session.isCurrent(snapshot) &&
      session.generation === initiatingGeneration &&
      active() &&
      !disabled() &&
      toValue(options.formKey) === form
    if (snapshot.generation !== initiatingGeneration || !current()) return undefined
    if (!snapshot.token) validationError.value = '请先登录后上传图片。'
    else if (!['image/png', 'image/jpeg'].includes(file.type))
      validationError.value = '请选择PNG或JPEG图片。'
    else if (file.size === 0) validationError.value = '图片不能为空。'
    else if (file.size > MAX_IMAGE_BYTES) validationError.value = '图片不能超过5 MiB。'
    if (validationError.value) return undefined
    const image = await request.run((signal) => {
      if (signal.aborted || !current()) throw new StaleSessionError()
      return uploadImage(file, signal)
    })
    return image && current() && request.data.value === image ? image : undefined
  }

  const stop = watch(
    [() => toValue(options.formKey), active, disabled, () => session.generation],
    reset,
    { flush: 'sync' },
  )
  if (getCurrentScope()) onScopeDispose(stop)
  return { image: request.data, uploading: request.loading, error, canSubmit, upload, reset }
}

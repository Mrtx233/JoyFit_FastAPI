<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { ElButton } from 'element-plus'
import { useImageUpload } from '../composables/useImageUpload'
import type { UploadImage } from '../types/upload'
import { useSessionStore } from '../stores/session'
import SafeImage from './SafeImage.vue'
const props = withDefaults(
  defineProps<{
    modelValue: string | null
    formKey: string | number
    active?: boolean
    disabled?: boolean
    label?: string
  }>(),
  { active: true, disabled: false, label: '上传图片' },
)
const emit = defineEmits<{
  'update:modelValue': [string | null]
  'busy-change': [boolean]
  uploaded: [UploadImage]
}>()
const session = useSessionStore()
let mounted = true
const upload = useImageUpload({
  formKey: () => props.formKey,
  active: () => props.active,
  disabled: () => props.disabled,
})
watch(upload.uploading, (value) => emit('busy-change', value), { immediate: true, flush: 'sync' })
onBeforeUnmount(() => {
  mounted = false
  emit('busy-change', false)
})
async function selectFile(event: Event) {
  const initiatingGeneration = session.generation
  const formKey = props.formKey
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !mounted || !props.active || props.disabled) return
  const snapshot = session.capture()
  if (
    snapshot.generation !== initiatingGeneration ||
    !session.isCurrent(snapshot) ||
    !mounted ||
    !props.active ||
    props.disabled ||
    props.formKey !== formKey
  )
    return
  const result = await upload.upload(file)
  if (
    mounted &&
    result &&
    props.active &&
    !props.disabled &&
    props.formKey === formKey &&
    session.isCurrent(snapshot) &&
    upload.image.value === result
  ) {
    emit('update:modelValue', result.url)
    emit('uploaded', result)
  }
}
defineExpose({ uploading: upload.uploading, canSubmit: upload.canSubmit })
</script>

<template>
  <div class="image-upload-field">
    <SafeImage :src="modelValue" :alt="label" />
    <label>
      <span>{{ label }}</span>
      <input
        type="file"
        accept="image/png,image/jpeg"
        :aria-label="label"
        :disabled="disabled || !active || upload.uploading.value"
        @change="selectFile"
      />
    </label>
    <p v-if="upload.uploading.value" role="status">正在上传，请等待上传完成后保存。</p>
    <p v-if="upload.error.value" role="alert">{{ upload.error.value }}</p>
    <p>仅PNG/JPEG，最大5 MiB；上传成功后仍需保存表单。</p>
    <ElButton
      v-if="modelValue"
      :disabled="disabled || !active || upload.uploading.value"
      @click="emit('update:modelValue', null)"
      >清除图片</ElButton
    >
  </div>
</template>

<style scoped>
.image-upload-field {
  display: grid;
  gap: 12px;
}
.image-upload-field :deep(img) {
  max-width: 160px;
  max-height: 160px;
  object-fit: contain;
}
.image-upload-field label {
  display: grid;
  gap: 8px;
}
.image-upload-field p {
  margin: 0;
  color: #686873;
  font-size: 13px;
}
.image-upload-field [role='alert'] {
  color: #b33a22;
}
</style>

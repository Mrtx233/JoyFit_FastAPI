<script setup lang="ts">
import { computed, ref, watch } from 'vue'
const props = withDefaults(defineProps<{ src?: string | null; alt?: string }>(), {
  src: null,
  alt: '图片',
})
const emit = defineEmits<{ error: [] }>()
const failed = ref(false)
const source = computed(() => {
  if (
    !props.src ||
    props.src.includes('\\') ||
    Array.from(props.src).some(
      (character) => character.charCodeAt(0) <= 32 || character.charCodeAt(0) === 127,
    )
  )
    return null
  if (/^\/(?!\/)/.test(props.src)) return props.src
  try {
    const parsed = new URL(props.src)
    return ['http:', 'https:'].includes(parsed.protocol) && !parsed.username && !parsed.password
      ? props.src
      : null
  } catch {
    return null
  }
})
watch(
  () => props.src,
  () => {
    failed.value = false
  },
)
function fail() {
  failed.value = true
  emit('error')
}
</script>

<template>
  <img
    v-if="source && !failed"
    :src="source"
    :alt="alt"
    loading="lazy"
    referrerpolicy="no-referrer"
    @error="fail"
  />
  <span v-else class="image-fallback" role="img" :aria-label="`${alt}暂不可用`">暂无图片</span>
</template>

<style scoped>
.image-fallback {
  display: inline-flex;
  min-width: 80px;
  min-height: 80px;
  align-items: center;
  justify-content: center;
  padding: 12px;
  color: #777783;
  background: #f4f6f9;
  border: 1px solid #e6e7ec;
  border-radius: 6px;
}
</style>

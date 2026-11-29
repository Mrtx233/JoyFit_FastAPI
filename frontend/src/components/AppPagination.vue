<script setup lang="ts">
import { computed } from 'vue'
import { ElPagination } from 'element-plus'
const props = withDefaults(
  defineProps<{ page: number; size: number; total: number; disabled?: boolean }>(),
  { disabled: false },
)
const emit = defineEmits<{
  'update:page': [number]
  'update:size': [number]
  change: [{ page: number; size: number }]
}>()
const sizes = computed(() =>
  [...new Set([10, 20, 50, 100, 200, props.size])]
    .filter((n) => Number.isInteger(n) && n >= 1 && n <= 200)
    .sort((a, b) => a - b),
)
function changePage(page: number) {
  if (props.disabled || !Number.isSafeInteger(page) || page < 1 || page === props.page) return
  emit('update:page', page)
  emit('change', { page, size: props.size })
}
function changeSize(size: number) {
  if (props.disabled || !Number.isInteger(size) || size < 1 || size > 200 || size === props.size)
    return
  emit('update:size', size)
  emit('update:page', 1)
  emit('change', { page: 1, size })
}
</script>

<template>
  <nav aria-label="列表分页" class="app-pagination">
    <ElPagination
      background
      layout="total, sizes, prev, pager, next"
      :current-page="page"
      :page-size="size"
      :total="total"
      :page-sizes="sizes"
      :disabled="disabled"
      @update:current-page="changePage"
      @update:page-size="changeSize"
    />
  </nav>
</template>

<style scoped>
.app-pagination {
  margin-top: 20px;
  overflow-x: auto;
  padding: 4px;
}
</style>

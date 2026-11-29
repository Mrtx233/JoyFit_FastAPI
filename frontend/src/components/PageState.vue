<script setup lang="ts">
import { ElButton } from 'element-plus'
withDefaults(
  defineProps<{ loading?: boolean; error?: string | null; empty?: boolean; emptyText?: string }>(),
  {
    loading: false,
    error: null,
    empty: false,
    emptyText: '暂无数据',
  },
)
defineEmits<{ retry: [] }>()
</script>

<template>
  <section class="page-state" :aria-busy="loading">
    <p v-if="loading" role="status" aria-live="polite">正在加载…</p>
    <div v-else-if="error" role="alert">
      <p>{{ error }}</p>
      <ElButton @click="$emit('retry')">重试</ElButton>
    </div>
    <p v-else-if="empty" role="status">{{ emptyText }}</p>
    <div v-show="!loading && !error && !empty"><slot /></div>
  </section>
</template>

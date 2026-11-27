<script setup lang="ts">
import { computed } from 'vue'
import { ElTag } from 'element-plus'
import type { HealthCheckResult } from '../types/api'

const props = defineProps<{ title: string; endpoint: string; result: HealthCheckResult }>()
const presentation = computed(() => {
  const variants = {
    idle: { label: '尚未检查', type: 'info' },
    healthy: { label: '正常', type: 'success' },
    notReady: { label: '尚未就绪', type: 'warning' },
    error: { label: '检查失败', type: 'danger' },
  } as const
  return variants[props.result.state]
})
const checkedTime = computed(() => {
  if (!props.result.timestamp) return null
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(new Date(props.result.timestamp))
})
</script>

<template>
  <article class="health-card" :data-state="result.state">
    <div class="card-heading">
      <h2>{{ title }}</h2>
      <ElTag :type="presentation.type" effect="light">{{ presentation.label }}</ElTag>
    </div>
    <code class="endpoint">{{ endpoint }}</code>
    <p class="health-message">{{ result.message }}</p>
    <p v-if="result.httpStatus !== null" class="response-detail">
      HTTP {{ result.httpStatus }} · {{ result.serverStatus }}
    </p>
    <time v-if="checkedTime" class="checked-time" :datetime="result.timestamp || undefined">
      响应时间：{{ checkedTime }}（Asia/Shanghai）
    </time>
  </article>
</template>

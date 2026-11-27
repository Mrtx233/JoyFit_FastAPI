import { ref } from 'vue'
import { defineStore } from 'pinia'
import { getLiveHealth, getReadyHealth } from '../api/health'
import type { HealthCheckResult, HealthResponse } from '../types/api'

const initialResult = (): HealthCheckResult => ({
  state: 'idle',
  message: '尚未检查',
  httpStatus: null,
  serverStatus: null,
  timestamp: null,
})

function toResult(result: PromiseSettledResult<HealthResponse>): HealthCheckResult {
  if (result.status === 'rejected') {
    return {
      state: 'error',
      message: '检查失败，请确认后端已启动或稍后重试。',
      httpStatus: null,
      serverStatus: null,
      timestamp: null,
    }
  }
  const { httpStatus, envelope } = result.value
  return {
    state: httpStatus === 503 ? 'notReady' : 'healthy',
    message: envelope.message,
    httpStatus,
    serverStatus: envelope.data.status,
    timestamp: envelope.timestamp,
  }
}

export const useHealthStore = defineStore('health', () => {
  const checking = ref(false)
  const live = ref<HealthCheckResult>(initialResult())
  const ready = ref<HealthCheckResult>(initialResult())

  async function refresh() {
    if (checking.value) return
    checking.value = true
    try {
      const [liveResult, readyResult] = await Promise.allSettled([
        getLiveHealth(),
        getReadyHealth(),
      ])
      live.value = toResult(liveResult)
      ready.value = toResult(readyResult)
    } finally {
      checking.value = false
    }
  }

  return { checking, live, ready, refresh }
})

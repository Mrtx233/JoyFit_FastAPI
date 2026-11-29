import { http } from './http'
import type { ApiEnvelope, HealthData, HealthResponse } from '../types/api'

function isHealthEnvelope(
  data: unknown,
  httpStatus: number,
  expectedStatus: HealthData['status'],
): data is ApiEnvelope<HealthData> {
  if (!data || typeof data !== 'object') return false
  const body = data as Partial<ApiEnvelope<HealthData>>
  return (
    body.code === httpStatus &&
    typeof body.message === 'string' &&
    typeof body.timestamp === 'string' &&
    /^\d{4}-\d{2}-\d{2}T.*Z$/.test(body.timestamp) &&
    !Number.isNaN(Date.parse(body.timestamp)) &&
    body.data?.status === expectedStatus
  )
}

async function checkHealth(path: '/health/live' | '/health/ready'): Promise<HealthResponse> {
  const response = await http.get<unknown>(path, {
    sessionMode: 'public',
    allowNotReady: path === '/health/ready',
    validateStatus: (status) => status === 200 || (path === '/health/ready' && status === 503),
  })
  const expected = path === '/health/live' ? 'ok' : response.status === 503 ? 'notReady' : 'ready'
  if (!isHealthEnvelope(response.data, response.status, expected)) {
    throw new Error('健康接口响应不符合 API 契约')
  }
  return { httpStatus: response.status as 200 | 503, envelope: response.data }
}

export const getLiveHealth = () => checkHealth('/health/live')
export const getReadyHealth = () => checkHealth('/health/ready')

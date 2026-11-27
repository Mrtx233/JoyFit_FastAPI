export interface ApiEnvelope<T> {
  code: number
  message: string
  data: T
  timestamp: string
}

export type HealthStatus = 'ok' | 'ready' | 'notReady'

export interface HealthData {
  status: HealthStatus
}

export interface HealthResponse {
  httpStatus: 200 | 503
  envelope: ApiEnvelope<HealthData>
}

export interface HealthCheckResult {
  state: 'idle' | 'healthy' | 'notReady' | 'error'
  message: string
  httpStatus: number | null
  serverStatus: HealthStatus | null
  timestamp: string | null
}

import axios, { AxiosHeaders } from 'axios'
import type {
  AxiosInstance,
  AxiosRequestConfig,
  AxiosResponse,
  InternalAxiosRequestConfig,
} from 'axios'
import type { ApiEnvelope } from '../types/api'
import type { SessionPort, SessionSnapshot } from '../types/session'

export type SessionMode = 'public' | 'session'
export interface FieldError {
  field: string
  message: string
}

declare module 'axios' {
  interface AxiosRequestConfig {
    sessionMode?: SessionMode
    allowNotReady?: boolean
  }
}

interface BoundConfig extends InternalAxiosRequestConfig {
  joyfitSnapshot?: SessionSnapshot
  joyfitPort?: SessionPort
}

const messages: Record<number, string> = {
  400: '请求参数无效',
  401: '登录已失效，请重新登录',
  403: '没有权限执行此操作',
  404: '资源不存在',
  405: '请求方法不支持',
  409: '操作冲突，请刷新后重试',
  413: '图片不能超过5 MiB',
  415: '仅支持真实PNG或JPEG图片',
  429: '请求过于频繁，请稍后重试',
  500: '服务发生错误，请稍后重试',
  503: '服务暂不可用，请稍后重试',
  507: '图片存储配额不足',
}

export class ApiError extends Error {
  readonly name = 'ApiError'
  constructor(
    readonly status: number,
    message = messages[status] ?? '请求失败，请稍后重试',
    readonly errors: FieldError[] = [],
  ) {
    super(message)
  }
}
export class StaleSessionError extends Error {
  readonly name = 'StaleSessionError'
  constructor() {
    super('会话已变化，已忽略旧请求结果')
  }
}
export class RequestCancelledError extends Error {
  readonly name = 'RequestCancelledError'
  constructor() {
    super('请求已取消')
  }
}
export const isDiscardedError = (error: unknown) =>
  error instanceof StaleSessionError || error instanceof RequestCancelledError

const basePath = (import.meta.env.VITE_API_BASE_PATH || '/api').replace(/\/$/, '')
if (!/^\/(?!\/)[a-zA-Z0-9/_-]+$/.test(basePath)) {
  throw new Error('VITE_API_BASE_PATH 必须是同源绝对路径，例如 /api')
}
let activePort: SessionPort | undefined
export function bindHttpSession(port: SessionPort) {
  activePort = port
  return () => {
    if (activePort === port) activePort = undefined
  }
}

const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
export function isEnvelope(value: unknown, status: number): value is ApiEnvelope<unknown> {
  return (
    record(value) &&
    Object.keys(value).sort().join(',') === 'code,data,message,timestamp' &&
    value.code === status &&
    typeof value.message === 'string' &&
    value.message.length <= 500 &&
    typeof value.timestamp === 'string' &&
    /^\d{4}-\d\d-\d\dT.*Z$/.test(value.timestamp) &&
    Number.isFinite(Date.parse(value.timestamp))
  )
}
function validPath(url: string | undefined) {
  if (!url) return false
  try {
    let path = url.split('?')[0] ?? ''
    for (let i = 0; i < 3; i++) {
      if (
        !/^\/(?!\/)/.test(path) ||
        /[\\#]/.test(path) ||
        [...path].some(
          (character) => character.charCodeAt(0) <= 32 || character.charCodeAt(0) === 127,
        ) ||
        path.split('/').some((part) => part === '.' || part === '..')
      )
        return false
      const decoded = decodeURIComponent(path)
      if (decoded === path) return true
      path = decoded
    }
  } catch {
    /* 非法转义也是非法路径。 */
  }
  return false
}
function current(config: BoundConfig | undefined) {
  if (
    config?.joyfitPort &&
    config.joyfitSnapshot &&
    !config.joyfitPort.isCurrent(config.joyfitSnapshot)
  )
    throw new StaleSessionError()
}
function errorFrom(response: AxiosResponse<unknown>) {
  const config = response.config as BoundConfig
  current(config)
  if (response.status === 401 && config.sessionMode !== 'public' && config.joyfitSnapshot?.token) {
    config.joyfitPort?.clearIfCurrent(config.joyfitSnapshot)
  }
  if (!isEnvelope(response.data, response.status))
    return new ApiError(response.status, '服务响应不符合API契约，请稍后重试')
  const errors: FieldError[] = []
  const data = response.data.data
  if (record(data) && Array.isArray(data.errors)) {
    for (const item of data.errors.slice(0, 50)) {
      if (
        record(item) &&
        typeof item.field === 'string' &&
        item.field.length <= 160 &&
        typeof item.message === 'string' &&
        item.message.length <= 300
      )
        errors.push({ field: item.field, message: item.message })
    }
  }
  // 只传播安全业务提示，绝不附带Axios配置、响应对象或底层异常。
  const message =
    response.data.message.length >= 1 &&
    response.data.message.length <= 200 &&
    ![...response.data.message].some(
      (character) => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127,
    )
      ? response.data.message
      : undefined
  return new ApiError(response.status, message ?? messages[response.status], errors)
}

export function createHttpClient(port?: SessionPort): AxiosInstance {
  const client = axios.create({
    baseURL: basePath,
    timeout: 10_000,
    headers: { Accept: 'application/json' },
  })
  client.interceptors.request.use(
    (input) => {
      const config = input as BoundConfig
      if (
        !validPath(config.url) ||
        (config.baseURL !== undefined && config.baseURL !== basePath) ||
        config.auth ||
        config.paramsSerializer
      )
        throw new ApiError(400, '请求必须使用同源API路径')
      const boundary = port ?? activePort
      config.joyfitPort = boundary
      config.joyfitSnapshot = boundary?.capture()
      config.headers = AxiosHeaders.from(config.headers)
      config.headers.delete('Authorization')
      config.withCredentials = false
      if (config.sessionMode !== 'public' && config.joyfitSnapshot?.token)
        config.headers.set('Authorization', `Bearer ${config.joyfitSnapshot.token}`)
      return config
    },
    (error: unknown) => {
      throw error
    },
    { synchronous: true },
  )
  client.interceptors.response.use(
    (response: AxiosResponse<unknown>) => {
      current(response.config as BoundConfig)
      if (!isEnvelope(response.data, response.status)) {
        if (response.status !== 200) throw errorFrom(response)
        throw new ApiError(0, '服务响应不符合API契约，请稍后重试')
      }
      if (
        response.status !== 200 &&
        !(
          response.status === 503 &&
          response.config.allowNotReady &&
          response.config.url === '/health/ready'
        )
      )
        throw errorFrom(response)
      return response
    },
    (error: unknown) => {
      if (error instanceof ApiError || error instanceof StaleSessionError)
        return Promise.reject(error)
      if (axios.isAxiosError(error)) {
        current(error.config as BoundConfig | undefined)
        if (error.response) return Promise.reject(errorFrom(error.response))
        if (axios.isCancel(error)) return Promise.reject(new RequestCancelledError())
        return Promise.reject(
          new ApiError(
            0,
            error.code === 'ECONNABORTED' ? '请求超时，请稍后重试' : '网络连接失败，请稍后重试',
          ),
        )
      }
      return Promise.reject(new ApiError(0))
    },
  )
  return client
}

export const http = createHttpClient()
export async function requestData<T>(config: AxiosRequestConfig): Promise<T> {
  const response = await http.request<ApiEnvelope<T>>(config)
  return response.data.data
}

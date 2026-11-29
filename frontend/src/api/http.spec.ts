import { AxiosError, AxiosHeaders } from 'axios'
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios'
import { describe, expect, it, vi } from 'vitest'
import { ApiError, createHttpClient, StaleSessionError } from './http'
import type { SessionPort, SessionSnapshot } from '../types/session'

const envelope = (code = 200, data: unknown = null) => ({
  code,
  message: code === 200 ? '操作成功' : '安全业务提示',
  data,
  timestamp: '2026-11-29T04:00:00Z',
})
function boundary() {
  let state: SessionSnapshot = { generation: 1, token: 'synthetic-token-A' }
  const port: SessionPort = {
    capture: () => ({ ...state }),
    isCurrent: (snapshot) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
    clearIfCurrent: vi.fn((snapshot) => {
      if (!port.isCurrent(snapshot)) return false
      state = { generation: state.generation + 1, token: null }
      return true
    }),
  }
  return {
    port,
    change: (token: string | null) => {
      state = { generation: state.generation + 1, token }
    },
  }
}
function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}
const reply = (
  config: InternalAxiosRequestConfig,
  status: number,
  data: unknown = envelope(status),
): AxiosResponse => ({ config, status, statusText: '', data, headers: new AxiosHeaders() })

describe('会话绑定Axios边界（真实Axios、本地adapter，不是服务验证）', () => {
  it('同步固定发起账号，调用后换号不会让旧表单携带新Token', async () => {
    const { port, change } = boundary()
    const client = createHttpClient(port)
    const result = deferred<AxiosResponse>()
    let sent: InternalAxiosRequestConfig | undefined
    client.defaults.adapter = (config) => {
      sent = config
      return result.promise
    }
    const pending = client.patch('/me/profile', { realName: 'A草稿' })
    expect(sent?.headers.get('Authorization')).toBe('Bearer synthetic-token-A')
    change('synthetic-token-B')
    result.resolve(reply(sent!, 200))
    await expect(pending).rejects.toBeInstanceOf(StaleSessionError)
    expect(sent?.headers.get('Authorization')).not.toContain('token-B')
  })
  it.each([200, 401, 403, 503])('旧HTTP %s在换号后不能写回或清新身份', async (status) => {
    const { port, change } = boundary()
    const client = createHttpClient(port)
    const result = deferred<AxiosResponse>()
    let sent!: InternalAxiosRequestConfig
    client.defaults.adapter = (config) => {
      sent = config
      return result.promise
    }
    const pending = client.get('/me')
    change('synthetic-token-B')
    result.resolve(reply(sent, status))
    await expect(pending).rejects.toBeInstanceOf(StaleSessionError)
    expect(port.clearIfCurrent).not.toHaveBeenCalled()
  })
  it.each([400, 403, 404, 409, 413, 415, 429, 500, 503, 507])(
    '当前HTTP %s安全返回业务错误，不清登录',
    async (status) => {
      const { port } = boundary()
      const client = createHttpClient(port)
      client.defaults.adapter = async (config) => reply(config, status)
      await expect(client.get('/me/profile')).rejects.toMatchObject({
        status,
        message: '安全业务提示',
      })
      expect(port.clearIfCurrent).not.toHaveBeenCalled()
    },
  )
  it('当前受保护请求401仅清发起会话；public认证失败保留会话且不发Bearer', async () => {
    const { port } = boundary()
    const client = createHttpClient(port)
    const headers: unknown[] = []
    client.defaults.adapter = async (config) => {
      headers.push(config.headers.get('Authorization'))
      return reply(config, 401)
    }
    await expect(client.post('/auth/login', {}, { sessionMode: 'public' })).rejects.toMatchObject({
      status: 401,
    })
    expect(headers[0]).toBeUndefined()
    expect(port.clearIfCurrent).not.toHaveBeenCalled()
    await expect(client.get('/me')).rejects.toMatchObject({ status: 401 })
    expect(port.clearIfCurrent).toHaveBeenCalledOnce()
  })
  it.each([
    'https://example.invalid/me',
    '//example.invalid/me',
    '/%2fexample.invalid/me',
    '/%255cexample.invalid',
    '/../me',
    '/%2e%2e/me',
    '/me\\profile',
    'me',
  ])('拒绝异常路径%s且不进入adapter', async (url) => {
    const client = createHttpClient(boundary().port)
    const adapter = vi.fn()
    client.defaults.adapter = adapter
    await expect(client.get(url)).rejects.toBeInstanceOf(ApiError)
    expect(adapter).not.toHaveBeenCalled()
  })
  it('拒绝外部baseURL和Basic认证覆盖', async () => {
    const client = createHttpClient(boundary().port)
    await expect(client.get('/me', { baseURL: 'https://example.invalid' })).rejects.toMatchObject({
      status: 400,
    })
    await expect(
      client.get('/me', { auth: { username: 'synthetic', password: 'synthetic' } }),
    ).rejects.toMatchObject({ status: 400 })
  })
  it.each([
    null,
    {},
    { ...envelope(200), code: 201 },
    { ...envelope(200), timestamp: '坏时间' },
    { ...envelope(200), extra: true },
  ])('拒绝坏envelope且不泄露原始响应', async (data) => {
    const client = createHttpClient(boundary().port)
    client.defaults.adapter = async (config) => reply(config, 200, data)
    await expect(client.get('/me')).rejects.toMatchObject({ status: 0 })
  })
  it('网络/超时错误不携带原始Axios凭据或请求配置', async () => {
    const client = createHttpClient(boundary().port)
    client.defaults.adapter = async (config) => {
      throw new AxiosError('synthetic-private-body', 'ECONNABORTED', config)
    }
    const error = await client
      .post('/auth/login', { password: 'synthetic-private-password' })
      .catch((failure: unknown) => failure)
    expect(error).toMatchObject({ status: 0, message: '请求超时，请稍后重试' })
    expect(error).not.toHaveProperty('config')
    expect(JSON.stringify(error)).not.toMatch(/synthetic-private|Authorization|token-A/)
  })
  it('普通503仍报错，仅健康ready显式接受notReady；不自动重试', async () => {
    const client = createHttpClient(boundary().port)
    const adapter = vi.fn(async (config: InternalAxiosRequestConfig) =>
      reply(config, 503, envelope(503, { status: 'notReady' })),
    )
    client.defaults.adapter = adapter
    await expect(
      client.get('/health/ready', { sessionMode: 'public', allowNotReady: true }),
    ).resolves.toMatchObject({ status: 503 })
    await expect(client.get('/me', { allowNotReady: true })).rejects.toMatchObject({ status: 503 })
    expect(adapter).toHaveBeenCalledTimes(2)
  })
  it('只传播结构化安全字段错误，不附带服务器额外数据', async () => {
    const client = createHttpClient(boundary().port)
    client.defaults.adapter = async (config) =>
      reply(
        config,
        400,
        envelope(400, {
          errors: [{ field: 'phone', message: '手机号格式无效', input: 'synthetic-private' }],
          private: 'synthetic-private',
        }),
      )
    const error = await client.patch('/me/profile', {}).catch((failure: unknown) => failure)
    expect(error).toMatchObject({ errors: [{ field: 'phone', message: '手机号格式无效' }] })
    expect(JSON.stringify(error)).not.toContain('synthetic-private')
  })
})

describe('失败分支与PATCH清空语义', () => {
  it('真实Axios失败分支的旧401不清新会话', async () => {
    const { port, change } = boundary()
    const client = createHttpClient(port)
    const result = deferred<AxiosResponse>()
    let sent!: InternalAxiosRequestConfig
    client.defaults.adapter = (config) => {
      sent = config
      return result.promise
    }
    const pending = client.get('/me')
    change('synthetic-token-B')
    result.reject(
      new AxiosError(
        'synthetic-private-error',
        'ERR_BAD_REQUEST',
        sent,
        undefined,
        reply(sent, 401),
      ),
    )
    await expect(pending).rejects.toBeInstanceOf(StaleSessionError)
    expect(port.clearIfCurrent).not.toHaveBeenCalled()
  })
  it('JSON序列化保留显式null并省略undefined，不重写密码空格', async () => {
    const client = createHttpClient(boundary().port)
    let body = ''
    client.defaults.adapter = async (config) => {
      body = config.data
      return reply(config, 200)
    }
    await client.patch('/me/profile', { intro: null, realName: undefined })
    expect(JSON.parse(body)).toEqual({ intro: null })
    await client.post(
      '/auth/login',
      { username: '合成', password: '  合成密码  ' },
      { sessionMode: 'public' },
    )
    expect(JSON.parse(body).password).toBe('  合成密码  ')
  })
})

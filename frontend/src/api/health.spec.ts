import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getLiveHealth, getReadyHealth } from './health'

const { get } = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('./http', () => ({ http: { get } }))

const envelope = (code: number, status: string) => ({
  code,
  message: code === 503 ? '服务暂不可用' : '操作成功',
  data: { status },
  timestamp: '2026-11-27T04:00:00Z',
})

describe('真实健康接口契约的读取边界（HTTP Mock）', () => {
  beforeEach(() => get.mockReset())

  it('读取 live 的 200 / ok 响应', async () => {
    get.mockResolvedValue({ status: 200, data: envelope(200, 'ok') })
    const result = await getLiveHealth()
    expect(result.httpStatus).toBe(200)
    expect(result.envelope.data.status).toBe('ok')
  })

  it('把 ready 的 503 / notReady 保留为可显示状态', async () => {
    get.mockResolvedValue({ status: 503, data: envelope(503, 'notReady') })
    const result = await getReadyHealth()
    expect(result.httpStatus).toBe(503)
    expect(result.envelope.data.status).toBe('notReady')
  })

  it('读取 ready 的 200 / ready 响应', async () => {
    get.mockResolvedValue({ status: 200, data: envelope(200, 'ready') })
    expect((await getReadyHealth()).envelope.data.status).toBe('ready')
  })

  it.each([
    { status: 503, data: envelope(200, 'notReady') },
    { status: 503, data: envelope(503, 'ready') },
    { status: 200, data: { ...envelope(200, 'ready'), timestamp: '不是UTC时间' } },
    { status: 200, data: null },
  ])('拒绝状态或 envelope 不一致的响应：$status', async (response) => {
    get.mockResolvedValue(response)
    await expect(getReadyHealth()).rejects.toThrow('健康接口响应不符合 API 契约')
  })
})

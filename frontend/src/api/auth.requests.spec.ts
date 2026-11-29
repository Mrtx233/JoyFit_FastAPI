import { beforeEach, describe, expect, it, vi } from 'vitest'
import { login, register } from './auth'
import { requestData } from './http'
import type * as HttpModule from './http'
vi.mock('./http', async (original) => ({
  ...(await original<typeof HttpModule>()),
  requestData: vi.fn(),
}))
const user = { userId: 1, roleId: 3, username: '合成', realName: null, phone: null, status: 1 }
beforeEach(() => vi.mocked(requestData).mockReset())
describe('认证请求字段投影（真实helper、Mock传输）', () => {
  it('登录只发送原始用户名密码，保留空格和取消signal', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({
      user,
      permissions: [],
      token: 'synthetic-token',
      tokenType: 'Bearer',
      expiresAt: new Date(Date.now() + 60_000).toISOString(),
    })
    const signal = new AbortController().signal
    const input = { username: '合成', password: '  合成密码  ', roleId: 1, userId: 5 }
    await login(input, signal)
    expect(requestData).toHaveBeenCalledWith({
      url: '/auth/login',
      method: 'POST',
      sessionMode: 'public',
      data: { username: input.username, password: input.password },
      signal,
    })
  })
  it('注册helper不透传结构类型变量携带的角色、状态、会员期限', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(user)
    const input = {
      username: '合成',
      password: '  合成密码  ',
      confirmPassword: '  合成密码  ',
      phone: '13900000001',
      realName: null,
      roleId: 1,
      status: 0,
      expireDate: '2099-01-01',
    }
    await register(input)
    expect(requestData).toHaveBeenCalledWith({
      url: '/auth/register',
      method: 'POST',
      sessionMode: 'public',
      data: {
        username: input.username,
        password: input.password,
        confirmPassword: input.confirmPassword,
        phone: input.phone,
        realName: null,
      },
      signal: undefined,
    })
  })
})

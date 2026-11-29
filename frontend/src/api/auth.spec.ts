import { describe, expect, it } from 'vitest'
import { parseAuthSession, parseMe, parseUser } from './auth'

const user = { userId: 1, roleId: 3, username: '合成账号', realName: null, phone: null, status: 1 }
describe('认证安全读取Schema', () => {
  it.each([0, -1, 1.5, Number.MAX_SAFE_INTEGER + 1, '1', true])('拒绝非法身份ID %s', (userId) => {
    expect(() => parseUser({ ...user, userId })).toThrow()
  })
  it.each([0, 5, '1', true])('拒绝非法角色%s', (roleId) => {
    expect(() => parseUser({ ...user, roleId })).toThrow()
  })
  it('只投影安全字段且不接收停用身份', () => {
    expect(parseUser({ ...user, password: 'synthetic-secret', authVersion: 3 })).toEqual(user)
    expect(() => parseUser({ ...user, status: 0 })).toThrow()
  })
  it('权限来自真实响应且去重，无通配符补全', () => {
    expect(parseMe({ user, permissions: ['profile:all', 'profile:all'] }).permissions).toEqual([
      'profile:all',
    ])
    expect(() => parseMe({ user, permissions: ['admin:*'] })).toThrow()
    expect(() => parseMe({ user, permissions: [1] })).toThrow()
  })
  it('认证会话要求Bearer、未来UTC期限和无空白Token', () => {
    const value = {
      user,
      permissions: [],
      token: 'synthetic-token',
      tokenType: 'Bearer',
      expiresAt: new Date(Date.now() + 60_000).toISOString(),
    }
    expect(parseAuthSession(value).token).toBe('synthetic-token')
    for (const patch of [
      { token: 'bad token' },
      { tokenType: 'Basic' },
      { expiresAt: '2020-01-01T00:00:00Z' },
    ])
      expect(() => parseAuthSession({ ...value, ...patch })).toThrow()
  })
})

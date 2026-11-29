import { describe, expect, it } from 'vitest'
import { utf8Length, validateAuth } from './authValidation'
import type { AuthDraft } from './authValidation'

const draft = (patch: Partial<AuthDraft> = {}): AuthDraft => ({
  username: '合成账号',
  password: '  合成密码  ',
  confirmPassword: '  合成密码  ',
  phone: '13900000001',
  realName: '',
  ...patch,
})
describe('认证表单与实际服务端约束', () => {
  it('新密码保留空格，姓名可空，用户名仅验证trim后的显示值', () => {
    const input = draft({ username: ' 合成账号 ' })
    expect(validateAuth(input, 'register')).toEqual({})
    expect(input.password).toBe('  合成密码  ')
    expect(input.username).toBe(' 合成账号 ')
  })
  it.each(['', 'x', ' 短 '])('登录不对旧密码%s新增六字符限制', (password) => {
    expect(validateAuth(draft({ password }), 'login')).toEqual({})
  })
  it.each([
    ['😀'.repeat(18), 72],
    ['汉'.repeat(24), 72],
    ['a'.repeat(72), 72],
    ['😀汉a', 8],
  ] as const)('计算Unicode密码的真实UTF-8字节%s', (password, bytes) => {
    expect(utf8Length(password)).toBe(bytes)
    expect(validateAuth(draft({ password, confirmPassword: password }), 'login')).toEqual({})
  })
  it.each(['😀'.repeat(19), '汉'.repeat(25), 'a'.repeat(73), '\ud800'])(
    '拒绝超72字节或非法UTF-8密码',
    (password) => {
      expect(validateAuth(draft({ password }), 'login').password).toBeTruthy()
    },
  )
  it('Unicode字符计数与JS UTF-16单元区分；确认密码严格相等', () => {
    const password = '😀'.repeat(5)
    expect(
      validateAuth(draft({ password, confirmPassword: password }), 'register').password,
    ).toBeTruthy()
    expect(
      validateAuth(draft({ confirmPassword: '合成密码' }), 'register').confirmPassword,
    ).toBeTruthy()
  })
  it.each([
    { username: ' ' },
    { username: 'a'.repeat(65) },
    { username: 'bad\0name' },
    { phone: '12345678901' },
    { realName: '名'.repeat(65) },
  ])('拦截无效注册字段%j', (patch) => {
    expect(Object.keys(validateAuth(draft(patch), 'register')).length).toBeGreaterThan(0)
  })
})

export type AuthMode = 'login' | 'register'
export interface AuthDraft {
  username: string
  password: string
  confirmPassword: string
  phone: string
  realName: string
}
export type AuthErrors = Partial<Record<keyof AuthDraft, string>>

/** 与服务端Unicode字符数和UTF-8 BCrypt边界保持一致，不改变密码空格。 */
export function utf8Length(value: string): number {
  let bytes = 0
  for (const character of value) {
    const point = character.codePointAt(0)!
    if (point >= 0xd800 && point <= 0xdfff) return Infinity
    bytes += point <= 0x7f ? 1 : point <= 0x7ff ? 2 : point <= 0xffff ? 3 : 4
  }
  return bytes
}

export function validateAuth(draft: AuthDraft, mode: AuthMode): AuthErrors {
  const errors: AuthErrors = {}
  const username = draft.username.trim()
  if (!username || [...username].length > 64 || username.includes('\0'))
    errors.username = '用户名应为1—64个字符。'
  if (utf8Length(draft.password) > 72) errors.password = '密码的UTF-8长度不能超过72字节。'
  if (mode === 'register') {
    if ([...draft.password].length < 6) errors.password = '密码至少需要6个字符。'
    if (utf8Length(draft.confirmPassword) > 72)
      errors.confirmPassword = '确认密码的UTF-8长度不能超过72字节。'
    else if (draft.password !== draft.confirmPassword)
      errors.confirmPassword = '两次输入的密码不一致。'
    if (!/^1[3-9][0-9]{9}$/.test(draft.phone)) errors.phone = '请输入正确的11位手机号。'
    if ([...draft.realName.trim()].length > 64 || draft.realName.includes('\0'))
      errors.realName = '姓名不能超过64个字符。'
  }
  return errors
}

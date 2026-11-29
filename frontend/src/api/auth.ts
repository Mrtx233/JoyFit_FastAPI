import { ApiError, requestData } from './http'
import type { AuthSession, Me, RoleId, SafeUser } from '../types/session'

export interface LoginInput {
  username: string
  password: string
}
export interface RegisterInput extends LoginInput {
  confirmPassword: string
  phone: string
  realName?: string | null
}
const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const nullableText = (value: unknown) => value === null || typeof value === 'string'
export function parseUser(value: unknown): SafeUser {
  if (
    !record(value) ||
    !Number.isSafeInteger(value.userId) ||
    Number(value.userId) < 1 ||
    ![1, 2, 3, 4].includes(value.roleId as number) ||
    value.status !== 1 ||
    typeof value.username !== 'string' ||
    !value.username.trim() ||
    !nullableText(value.realName) ||
    !nullableText(value.phone)
  )
    throw new ApiError(0, '身份响应不符合API契约')
  return {
    userId: value.userId as number,
    roleId: value.roleId as RoleId,
    username: value.username,
    realName: value.realName as string | null,
    phone: value.phone as string | null,
    status: 1,
  }
}
export function parseMe(value: unknown): Me {
  if (
    !record(value) ||
    !Array.isArray(value.permissions) ||
    value.permissions.length > 100 ||
    value.permissions.some(
      (code) => typeof code !== 'string' || !/^[a-z][a-z0-9:-]{0,79}$/.test(code),
    )
  )
    throw new ApiError(0, '身份响应不符合API契约')
  return { user: parseUser(value.user), permissions: [...new Set(value.permissions as string[])] }
}
export function validToken(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    value.length > 0 &&
    value.length <= 8192 &&
    !/\s/.test(value) &&
    ![...value].some((character) => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127)
  )
}
export function validExpiry(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^\d{4}-\d\d-\d\dT.*Z$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    Date.parse(value) > Date.now()
  )
}
export function parseAuthSession(value: unknown): AuthSession {
  if (
    !record(value) ||
    !validToken(value.token) ||
    !validExpiry(value.expiresAt) ||
    value.tokenType !== 'Bearer'
  )
    throw new ApiError(0, '认证响应不符合API契约')
  return { ...parseMe(value), token: value.token, expiresAt: value.expiresAt, tokenType: 'Bearer' }
}
export const getMe = async () => parseMe(await requestData<unknown>({ url: '/me', method: 'GET' }))
export const login = async (data: LoginInput, signal?: AbortSignal) =>
  parseAuthSession(
    await requestData<unknown>({
      url: '/auth/login',
      method: 'POST',
      sessionMode: 'public',
      data: { username: data.username, password: data.password },
      signal,
    }),
  )
export const register = async (data: RegisterInput, signal?: AbortSignal) =>
  parseUser(
    await requestData<unknown>({
      url: '/auth/register',
      method: 'POST',
      sessionMode: 'public',
      data: {
        username: data.username,
        password: data.password,
        confirmPassword: data.confirmPassword,
        phone: data.phone,
        realName: data.realName,
      },
      signal,
    }),
  )
export const refresh = async () =>
  parseAuthSession(await requestData<unknown>({ url: '/auth/refresh', method: 'POST' }))
export const logout = () => requestData<null>({ url: '/auth/logout', method: 'POST' })

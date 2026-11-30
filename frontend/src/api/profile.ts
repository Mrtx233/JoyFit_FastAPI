import { ApiError, requestData } from './http'
import { parseUser } from './auth'
import { parsePublicItem } from './public'
import type { SafeUser } from '../types/session'
import type { Store } from '../types/public'

export interface Profile {
  profileId: number
  userId: number
  level: number | null
  gender: number | null
  birthday: string | null
  heightCm: number | null
  weightKg: number | null
  avatarUrl: string | null
  intro: string | null
  createTime: string | null
  joinTime: string | null
  expireDate: string | null
}

export interface ProfilePatch {
  username?: string
  realName?: string | null
  phone?: string | null
  gender?: number | null
  birthday?: string | null
  heightCm?: number | null
  weightKg?: number | null
  avatarUrl?: string | null
  intro?: string | null
}

export interface ProfileUpdate {
  user: SafeUser
  profile: Profile | null
  reauthRequired: boolean
}

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const id = (value: unknown) => Number.isSafeInteger(value) && Number(value) > 0
const nullableText = (value: unknown) => value === null || typeof value === 'string'
const nullableNumber = (value: unknown) =>
  value === null || (typeof value === 'number' && Number.isFinite(value))
const invalid = () => new ApiError(0, '个人资料响应不符合API契约')

function parseProfile(value: unknown): Profile {
  if (
    !object(value) ||
    !id(value.profileId) ||
    !id(value.userId) ||
    !(value.level === null || Number.isSafeInteger(value.level)) ||
    !(value.gender === null || Number.isSafeInteger(value.gender)) ||
    !(
      value.birthday === null ||
      (typeof value.birthday === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value.birthday))
    ) ||
    !nullableNumber(value.heightCm) ||
    !nullableNumber(value.weightKg) ||
    !nullableText(value.avatarUrl) ||
    !nullableText(value.intro) ||
    !nullableText(value.createTime) ||
    !nullableText(value.joinTime) ||
    !(
      value.expireDate === null ||
      (typeof value.expireDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value.expireDate))
    )
  )
    throw invalid()
  return {
    profileId: value.profileId as number,
    userId: value.userId as number,
    level: value.level as number | null,
    gender: value.gender as number | null,
    birthday: value.birthday as string | null,
    heightCm: value.heightCm as number | null,
    weightKg: value.weightKg as number | null,
    avatarUrl: value.avatarUrl as string | null,
    intro: value.intro as string | null,
    createTime: value.createTime as string | null,
    joinTime: value.joinTime as string | null,
    expireDate: value.expireDate as string | null,
  }
}

function parseProfileUpdate(value: unknown): ProfileUpdate {
  if (
    !object(value) ||
    typeof value.reauthRequired !== 'boolean' ||
    !(value.profile === null || object(value.profile))
  )
    throw invalid()
  const user = parseUser(value.user)
  const profile = value.profile === null ? null : parseProfile(value.profile)
  if (profile && profile.userId !== user.userId) throw invalid()
  return { user, profile, reauthRequired: value.reauthRequired }
}

export async function getProfile(
  signal?: AbortSignal,
  expectedUserId?: number,
): Promise<Profile | null> {
  const value = await requestData<unknown>({ url: '/me/profile', method: 'GET', signal })
  if (value === null) return null
  const profile = parseProfile(value)
  if (expectedUserId !== undefined && profile.userId !== expectedUserId) throw invalid()
  return profile
}

export async function getCurrentStore(signal?: AbortSignal): Promise<Store | null> {
  const value = await requestData<unknown>({ url: '/me/store', method: 'GET', signal })
  return value === null ? null : parsePublicItem('stores', value)
}

export async function updateProfile(input: ProfilePatch, signal?: AbortSignal) {
  const allowed: (keyof ProfilePatch)[] = [
    'username',
    'realName',
    'phone',
    'gender',
    'birthday',
    'heightCm',
    'weightKg',
    'avatarUrl',
    'intro',
  ]
  const data = Object.fromEntries(
    allowed.filter((key) => Object.hasOwn(input, key)).map((key) => [key, input[key]]),
  )
  return parseProfileUpdate(
    await requestData<unknown>({ url: '/me/profile', method: 'PATCH', data, signal }),
  )
}

export async function changePassword(
  input: { oldPassword: string; newPassword: string; confirmNewPassword: string },
  signal?: AbortSignal,
): Promise<{ reauthRequired: true }> {
  const value = await requestData<unknown>({
    url: '/me/password',
    method: 'PUT',
    data: {
      oldPassword: input.oldPassword,
      newPassword: input.newPassword,
      confirmNewPassword: input.confirmNewPassword,
    },
    signal,
  })
  if (!object(value) || value.reauthRequired !== true) throw invalid()
  return { reauthRequired: true }
}

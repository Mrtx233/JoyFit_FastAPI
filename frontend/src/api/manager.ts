import { ApiError, requestData } from './http'
import { parsePublicItem } from './public'
import type { PageResult } from '../composables/usePagedQuery'

export type PeopleStatus = '0' | '1' | 'all'
export interface StorePerson {
  userId: number
  roleId: 3 | 4
  username: string
  realName: string | null
  phone: string | null
  status: 0 | 1
  level: number | null
  avatarUrl: string | null
  joinTime: string | null
  expireDate: string | null
}
export interface MembershipUpdate {
  joinTime: string | null
  expireDate: string | null
}
export interface Membership extends MembershipUpdate {
  userId: number
}
export interface ManagerStorePatch {
  storeName?: string
  storeType?: number
  city?: string | null
  district?: string | null
  address?: string | null
  storePhone?: string | null
  storeImageUrl?: string | null
  storeIntroduction?: string | null
  businessHours?: string | null
  isOperating?: number
  storeLng?: number | null
  storeLat?: number | null
}
export const managerStoreFields = [
  'storeName',
  'storeType',
  'city',
  'district',
  'address',
  'storePhone',
  'storeImageUrl',
  'storeIntroduction',
  'businessHours',
  'isOperating',
  'storeLng',
  'storeLat',
] as const satisfies readonly (keyof ManagerStorePatch)[]

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const id = (value: unknown) => Number.isSafeInteger(value) && Number(value) > 0
const count = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0
const text = (value: unknown): value is string => typeof value === 'string'
const nullableText = (value: unknown) => value === null || text(value)
function calendarDate(value: unknown): value is string {
  if (!text(value) || !/^(?!0000)\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const parsed = Date.parse(`${value}T00:00:00Z`)
  return Number.isFinite(parsed) && new Date(parsed).toISOString().slice(0, 10) === value
}
const instant = (value: unknown) =>
  value === null ||
  (text(value) &&
    calendarDate(value.slice(0, 10)) &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) &&
    Number.isFinite(Date.parse(value)))
const date = (value: unknown) => value === null || calendarDate(value)
const invalid = () => new ApiError(0, '本店业务响应不符合API契约')

function person(value: unknown): StorePerson {
  if (
    !object(value) ||
    !id(value.userId) ||
    ![3, 4].includes(value.roleId as number) ||
    !text(value.username) ||
    !nullableText(value.realName) ||
    !nullableText(value.phone) ||
    ![0, 1].includes(value.status as number) ||
    !(value.level === null || count(value.level)) ||
    !nullableText(value.avatarUrl) ||
    !instant(value.joinTime) ||
    !date(value.expireDate)
  )
    throw invalid()
  return Object.fromEntries(
    [
      'userId',
      'roleId',
      'username',
      'realName',
      'phone',
      'status',
      'level',
      'avatarUrl',
      'joinTime',
      'expireDate',
    ].map((key) => [key, value[key]]),
  ) as unknown as StorePerson
}

export async function getManagerStore(signal?: AbortSignal) {
  return parsePublicItem(
    'stores',
    await requestData<unknown>({ url: '/manager/store', method: 'GET', signal }),
  )
}
export async function updateManagerStore(input: ManagerStorePatch, signal?: AbortSignal) {
  const data = Object.fromEntries(
    managerStoreFields.filter((key) => Object.hasOwn(input, key)).map((key) => [key, input[key]]),
  )
  return parsePublicItem(
    'stores',
    await requestData<unknown>({ url: '/manager/store', method: 'PATCH', data, signal }),
  )
}
export async function getManagerPeople(query: {
  page: number
  size: number
  roleId?: 3 | 4
  status: PeopleStatus
  signal?: AbortSignal
}): Promise<PageResult<StorePerson>> {
  const value = await requestData<unknown>({
    url: '/manager/store/users',
    method: 'GET',
    params: {
      page: query.page,
      size: query.size,
      status: query.status,
      ...(query.roleId === undefined ? {} : { roleId: query.roleId }),
    },
    signal: query.signal,
  })
  if (
    !object(value) ||
    !Array.isArray(value.records) ||
    !count(value.total) ||
    value.page !== query.page ||
    value.size !== query.size ||
    value.totalPages !== Math.ceil(Number(value.total) / query.size) ||
    value.records.length > query.size
  )
    throw invalid()
  return {
    records: value.records.map(person),
    total: value.total as number,
    totalPages: value.totalPages as number,
    page: query.page,
    size: query.size,
  }
}
export async function getManagerPeopleCounts(status: PeopleStatus, signal?: AbortSignal) {
  const value = await requestData<unknown>({
    url: '/manager/store/user-counts',
    method: 'GET',
    params: { status },
    signal,
  })
  if (
    !object(value) ||
    !count(value.total) ||
    !count(value.members) ||
    !count(value.coaches) ||
    Number(value.total) !== Number(value.members) + Number(value.coaches)
  )
    throw invalid()
  return {
    total: value.total as number,
    members: value.members as number,
    coaches: value.coaches as number,
  }
}
export async function updateManagerMembership(
  userId: number,
  input: MembershipUpdate,
  signal?: AbortSignal,
): Promise<Membership> {
  if (!id(userId)) throw new ApiError(400, '会员编号无效')
  const value = await requestData<unknown>({
    url: `/manager/members/${userId}/membership`,
    method: 'PUT',
    data: { joinTime: input.joinTime, expireDate: input.expireDate },
    signal,
  })
  if (
    !object(value) ||
    value.userId !== userId ||
    !instant(value.joinTime) ||
    !date(value.expireDate)
  )
    throw invalid()
  return {
    userId,
    joinTime: value.joinTime as string | null,
    expireDate: value.expireDate as string | null,
  }
}

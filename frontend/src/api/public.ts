import { ApiError, requestData } from './http'
import type { PageResult } from '../composables/usePagedQuery'
import type {
  ActionCategory,
  Activity,
  CatalogItems,
  CatalogKind,
  CourseCategory,
  Province,
  Slogan,
} from '../types/public'

const text = (value: unknown) => typeof value === 'string'
const id = (value: unknown) => typeof value === 'number' && Number.isSafeInteger(value) && value > 0
const numeric = (value: unknown) => typeof value === 'number' && Number.isFinite(value)
const nullable = (rule: (value: unknown) => boolean) => (value: unknown) =>
  value === null || rule(value)
const integer = (value: unknown) => typeof value === 'number' && Number.isSafeInteger(value)
type Rules = Record<string, (value: unknown) => boolean>
const rules = {
  slogans: {
    sloganId: id,
    sloganName: text,
    sloganContent: text,
    sloganImageUrl: nullable(text),
    status: integer,
  },
  provinces: {
    provinceId: id,
    provinceName: text,
    centerLng: nullable(numeric),
    centerLat: nullable(numeric),
  },
  stores: {
    storeId: id,
    storeName: text,
    storeType: integer,
    provinceId: id,
    provinceName: text,
    city: nullable(text),
    district: nullable(text),
    address: nullable(text),
    storePhone: nullable(text),
    storeImageUrl: nullable(text),
    storeIntroduction: nullable(text),
    businessHours: nullable(text),
    isOperating: integer,
    storeLng: nullable(numeric),
    storeLat: nullable(numeric),
  },
  actions: {
    actionId: id,
    actionName: text,
    categoryId: id,
    actionDifficulty: nullable(integer),
    actionImageUrl: nullable(text),
    actionSteps: nullable(text),
    attentionPoints: nullable(text),
    applicableEquipment: nullable(text),
    applicableStoreType: nullable(integer),
  },
  courses: {
    courseId: id,
    courseName: text,
    categoryId: id,
    courseDifficulty: nullable(integer),
    durationMinutes: nullable(integer),
    maxParticipants: nullable(integer),
    scheduleInfo: nullable(text),
    description: nullable(text),
    status: integer,
  },
  activities: {
    eventId: id,
    title: text,
    eventDate: text,
    location: text,
    status: text,
    description: text,
    tags: nullable(text),
    prize: nullable(text),
    scale: nullable(text),
    createdAt: text,
    updatedAt: text,
  },
  'action-categories': { categoryId: id, categoryName: text, categoryImageUrl: nullable(text) },
  'course-categories': {
    categoryId: id,
    categoryName: text,
    categoryUrl: nullable(text),
    description: nullable(text),
    status: integer,
  },
} satisfies Record<string, Rules>
const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
function project<T>(value: unknown, schema: Rules): T {
  if (!object(value) || Object.entries(schema).some(([key, rule]) => !rule(value[key])))
    throw new ApiError(0, '公共内容响应不符合API契约')
  return Object.fromEntries(Object.keys(schema).map((key) => [key, value[key]])) as T
}
export function parsePublicItem<K extends CatalogKind>(kind: K, value: unknown): CatalogItems[K] {
  return project<CatalogItems[K]>(value, rules[kind])
}
function page<T>(
  value: unknown,
  schema: Rules,
  requested: { page: number; size: number },
): PageResult<T> {
  if (
    !object(value) ||
    !Array.isArray(value.records) ||
    !integer(value.total) ||
    Number(value.total) < 0 ||
    value.page !== requested.page ||
    value.size !== requested.size ||
    value.totalPages !== Math.ceil(Number(value.total) / requested.size) ||
    value.records.length > requested.size
  )
    throw new ApiError(0, '分页响应不符合API契约')
  return {
    records: value.records.map((record) => project<T>(record, schema)),
    total: Number(value.total),
    totalPages: Number(value.totalPages),
    page: requested.page,
    size: requested.size,
  }
}
export function resourceId(value: unknown): number | null {
  if (typeof value !== 'string' || !/^[0-9]+$/.test(value)) return null
  const parsed = Number(value)
  return id(parsed) ? parsed : null
}
export type PublicFilters = Record<string, string | number | undefined>
export async function getCatalog<K extends CatalogKind>(
  kind: K,
  query: { page: number; size: number; filters?: PublicFilters; signal?: AbortSignal },
): Promise<PageResult<CatalogItems[K]>> {
  const { page: currentPage, size, filters, signal } = query
  const allowed: readonly string[] = {
    stores: ['provinceId', 'storeType'],
    actions: ['categoryId', 'actionDifficulty', 'keyword'],
    courses: ['categoryId', 'courseDifficulty'],
    activities: [],
  }[kind]
  const params = {
    page: currentPage,
    size,
    ...Object.fromEntries(
      Object.entries(filters ?? {}).filter(
        ([key, value]) => allowed.includes(key) && value !== undefined,
      ),
    ),
  }
  return page<CatalogItems[K]>(
    await requestData<unknown>({
      method: 'GET',
      url: `/index/${kind}`,
      params,
      signal,
      sessionMode: 'public',
    }),
    rules[kind],
    { page: currentPage, size },
  )
}
export async function getPublicDetail<K extends CatalogKind>(
  kind: K,
  resource: number,
  signal?: AbortSignal,
): Promise<CatalogItems[K]> {
  if (!id(resource)) throw new ApiError(400, '内容编号无效')
  const result = project<CatalogItems[K]>(
    await requestData<unknown>({
      method: 'GET',
      url: `/index/${kind}/${resource}`,
      signal,
      sessionMode: 'public',
    }),
    rules[kind],
  )
  const key = {
    stores: 'storeId',
    actions: 'actionId',
    courses: 'courseId',
    activities: 'eventId',
  }[kind]
  if ((result as unknown as Record<string, unknown>)[key] !== resource)
    throw new ApiError(0, '详情响应与当前内容不一致')
  return result
}
export async function getSlogans(query: {
  page: number
  size: number
  signal?: AbortSignal
}): Promise<PageResult<Slogan>> {
  return page<Slogan>(
    await requestData<unknown>({
      method: 'GET',
      url: '/index/slogans',
      params: { page: query.page, size: query.size },
      signal: query.signal,
      sessionMode: 'public',
    }),
    rules.slogans,
    query,
  )
}
async function dictionary<T>(
  kind: 'provinces' | 'action-categories' | 'course-categories',
  signal?: AbortSignal,
): Promise<T[]> {
  const value = await requestData<unknown>({
    method: 'GET',
    url: `/index/${kind}`,
    signal,
    sessionMode: 'public',
  })
  if (!Array.isArray(value)) throw new ApiError(0, '分类响应不符合API契约')
  return value.map((item) => project<T>(item, rules[kind]))
}
export const getProvinces = (signal?: AbortSignal) => dictionary<Province>('provinces', signal)
export const getActionCategories = (signal?: AbortSignal) =>
  dictionary<ActionCategory>('action-categories', signal)
export const getCourseCategories = (signal?: AbortSignal) =>
  dictionary<CourseCategory>('course-categories', signal)
export function difficultyLabel(value: number | null) {
  return value === 1 ? '入门' : value === 2 ? '进阶' : value === 3 ? '挑战' : '难度未设置'
}
export function storeTypeLabel(value: number | null) {
  return value === 1 ? '铁馆' : value === 2 ? '商业私教馆' : '通用门店'
}
export function activityTiming(
  activity: Pick<Activity, 'eventDate' | 'status'>,
  today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date()),
) {
  return activity.eventDate < today ? '活动日期已过' : '活动信息展示'
}

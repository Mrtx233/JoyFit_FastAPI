import { ApiError, requestData } from './http'
import type { PageResult } from '../composables/usePagedQuery'
import type { StoreSchedule } from './schedule'

export type ScheduleStatusFilter = '0' | '1' | 'all'
export interface ScheduleInput {
  courseId: number
  coachId: number | null
  courseDate: string
  startTime: string
  classroomName: string | null
  status: 0 | 1
}
export interface ManagerScheduleQuery {
  page: number
  size: number
  fromDate: string
  toDate: string
  status: ScheduleStatusFilter
  signal?: AbortSignal
}
const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const id = (value: unknown) => Number.isSafeInteger(value) && Number(value) > 0
const text = (value: unknown): value is string => typeof value === 'string'
function calendarDate(value: unknown): value is string {
  if (!text(value) || !/^(?!0000)\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const parsed = Date.parse(`${value}T00:00:00Z`)
  return Number.isFinite(parsed) && new Date(parsed).toISOString().slice(0, 10) === value
}
const instant = (value: unknown): value is string =>
  text(value) &&
  calendarDate(value.slice(0, 10)) &&
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) &&
  Number.isFinite(Date.parse(value))
const nullableText = (value: unknown) => value === null || text(value)
const invalid = () => new ApiError(0, '店长排课响应不符合API契约')
function requireId(value: number) {
  if (!id(value)) throw new ApiError(400, '排课编号无效')
  return value
}
function parse(value: unknown): StoreSchedule {
  if (
    !object(value) ||
    !id(value.scheduleId) ||
    !id(value.storeId) ||
    !id(value.courseId) ||
    !text(value.courseName) ||
    !(value.coachId === null || id(value.coachId)) ||
    !nullableText(value.coachName) ||
    !calendarDate(value.courseDate) ||
    !instant(value.startTime) ||
    !instant(value.endTime) ||
    !id(value.durationMinutes) ||
    !nullableText(value.classroomName) ||
    ![0, 1].includes(value.status as number) ||
    !instant(value.createdAt) ||
    !instant(value.updatedAt)
  )
    throw invalid()
  if (
    Date.parse(value.endTime) - Date.parse(value.startTime) !==
    Number(value.durationMinutes) * 60_000
  )
    throw invalid()
  return Object.fromEntries(
    [
      'scheduleId',
      'storeId',
      'courseId',
      'courseName',
      'coachId',
      'coachName',
      'courseDate',
      'startTime',
      'endTime',
      'durationMinutes',
      'classroomName',
      'status',
      'createdAt',
      'updatedAt',
    ].map((key) => [key, value[key]]),
  ) as unknown as StoreSchedule
}
function body(input: Partial<ScheduleInput>) {
  const fields: (keyof ScheduleInput)[] = [
    'courseId',
    'coachId',
    'courseDate',
    'startTime',
    'classroomName',
    'status',
  ]
  return Object.fromEntries(
    fields.filter((key) => Object.hasOwn(input, key)).map((key) => [key, input[key]]),
  )
}
const base = '/manager/store-course-schedules'
export async function getManagerSchedules(
  query: ManagerScheduleQuery,
): Promise<PageResult<StoreSchedule>> {
  const value = await requestData<unknown>({
    method: 'GET',
    url: base,
    params: {
      page: query.page,
      size: query.size,
      fromDate: query.fromDate,
      toDate: query.toDate,
      status: query.status,
    },
    signal: query.signal,
  })
  if (
    !object(value) ||
    !Array.isArray(value.records) ||
    !Number.isSafeInteger(value.total) ||
    Number(value.total) < 0 ||
    value.page !== query.page ||
    value.size !== query.size ||
    value.totalPages !== Math.ceil(Number(value.total) / query.size) ||
    value.records.length > query.size
  )
    throw invalid()
  return {
    records: value.records.map(parse),
    total: value.total as number,
    totalPages: value.totalPages as number,
    page: query.page,
    size: query.size,
  }
}
export async function getManagerSchedule(scheduleId: number, signal?: AbortSignal) {
  const result = parse(
    await requestData<unknown>({ method: 'GET', url: `${base}/${requireId(scheduleId)}`, signal }),
  )
  if (result.scheduleId !== scheduleId) throw invalid()
  return result
}
export async function createManagerSchedule(input: ScheduleInput, signal?: AbortSignal) {
  return parse(await requestData<unknown>({ method: 'POST', url: base, data: body(input), signal }))
}
export async function updateManagerSchedule(
  scheduleId: number,
  input: Partial<ScheduleInput>,
  signal?: AbortSignal,
) {
  const result = parse(
    await requestData<unknown>({
      method: 'PATCH',
      url: `${base}/${requireId(scheduleId)}`,
      data: body(input),
      signal,
    }),
  )
  if (result.scheduleId !== scheduleId) throw invalid()
  return result
}
export async function deleteManagerSchedule(
  scheduleId: number,
  signal?: AbortSignal,
): Promise<null> {
  const value = await requestData<unknown>({
    method: 'DELETE',
    url: `${base}/${requireId(scheduleId)}`,
    signal,
  })
  if (value !== null) throw invalid()
  return null
}

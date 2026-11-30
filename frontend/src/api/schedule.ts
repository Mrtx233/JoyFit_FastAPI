import { ApiError, requestData } from './http'
import type { PageResult } from '../composables/usePagedQuery'

export interface StoreSchedule {
  scheduleId: number
  storeId: number
  courseId: number
  courseName: string
  coachId: number | null
  coachName: string | null
  courseDate: string
  startTime: string
  endTime: string
  durationMinutes: number
  classroomName: string | null
  status: number
  createdAt: string
  updatedAt: string
}

export interface MemberScheduleQuery {
  page: number
  size: number
  fromDate: string
  toDate: string
  signal?: AbortSignal
}

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const positiveId = (value: unknown) => Number.isSafeInteger(value) && Number(value) > 0
const nonnegative = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0
const text = (value: unknown) => typeof value === 'string'
const nullableText = (value: unknown) => value === null || text(value)
const date = (value: unknown) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
const instant = (value: unknown) => text(value) && Number.isFinite(Date.parse(value))
const invalid = () => new ApiError(0, '课表响应不符合API契约')

function parseSchedule(value: unknown): StoreSchedule {
  if (
    !object(value) ||
    !positiveId(value.scheduleId) ||
    !positiveId(value.storeId) ||
    !positiveId(value.courseId) ||
    !text(value.courseName) ||
    !(value.coachId === null || positiveId(value.coachId)) ||
    !nullableText(value.coachName) ||
    !date(value.courseDate) ||
    !instant(value.startTime) ||
    !instant(value.endTime) ||
    !positiveId(value.durationMinutes) ||
    !nullableText(value.classroomName) ||
    value.status !== 1 ||
    !instant(value.createdAt) ||
    !instant(value.updatedAt)
  )
    throw invalid()
  return {
    scheduleId: value.scheduleId as number,
    storeId: value.storeId as number,
    courseId: value.courseId as number,
    courseName: value.courseName as string,
    coachId: value.coachId as number | null,
    coachName: value.coachName as string | null,
    courseDate: value.courseDate as string,
    startTime: value.startTime as string,
    endTime: value.endTime as string,
    durationMinutes: value.durationMinutes as number,
    classroomName: value.classroomName as string | null,
    status: 1,
    createdAt: value.createdAt as string,
    updatedAt: value.updatedAt as string,
  }
}

export async function getMemberSchedules(
  query: MemberScheduleQuery,
): Promise<PageResult<StoreSchedule>> {
  const value = await requestData<unknown>({
    url: '/me/store-course-schedules',
    method: 'GET',
    params: {
      page: query.page,
      size: query.size,
      fromDate: query.fromDate,
      toDate: query.toDate,
    },
    signal: query.signal,
  })
  if (
    !object(value) ||
    !Array.isArray(value.records) ||
    !nonnegative(value.total) ||
    value.page !== query.page ||
    value.size !== query.size ||
    value.totalPages !== Math.ceil(Number(value.total) / query.size) ||
    value.records.length > query.size
  )
    throw invalid()
  return {
    records: value.records.map(parseSchedule),
    total: value.total as number,
    totalPages: value.totalPages,
    page: query.page,
    size: query.size,
  }
}

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import {
  createManagerSchedule,
  deleteManagerSchedule,
  getManagerSchedule,
  getManagerSchedules,
  updateManagerSchedule,
} from './managerSchedule'
import type { ScheduleInput } from './managerSchedule'
vi.mock('./http', async (original) => ({
  ...(await original<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))
const row = {
  scheduleId: 9,
  storeId: 1,
  courseId: 3,
  courseName: '合成排课',
  coachId: 6,
  coachName: '合成教练',
  courseDate: '2026-12-02',
  startTime: '2026-12-02T08:00:00+08:00',
  endTime: '2026-12-02T09:30:00+08:00',
  durationMinutes: 90,
  classroomName: 'A教室',
  status: 1,
  createdAt: '2026-11-30T01:00:00Z',
  updatedAt: '2026-11-30T01:00:00Z',
}
const input: ScheduleInput = {
  courseId: 3,
  coachId: 6,
  courseDate: row.courseDate,
  startTime: row.startTime,
  classroomName: 'A教室',
  status: 1,
}
beforeEach(() => vi.mocked(requestData).mockReset())
describe('店长排课API契约', () => {
  it('只发送本店分页窗口和状态，不发送storeId或未知query', async () => {
    vi.mocked(requestData).mockResolvedValue({
      records: [{ ...row, status: 0, password: 'not-projected' }],
      total: 21,
      totalPages: 2,
      page: 2,
      size: 20,
    })
    const signal = new AbortController().signal
    const result = await getManagerSchedules({
      page: 2,
      size: 20,
      fromDate: '2026-12-01',
      toDate: '2026-12-31',
      status: 'all',
      signal,
      storeId: 2,
    } as Parameters<typeof getManagerSchedules>[0])
    expect(result.records).toEqual([{ ...row, status: 0 }])
    expect(requestData).toHaveBeenCalledWith({
      method: 'GET',
      url: '/manager/store-course-schedules',
      params: { page: 2, size: 20, fromDate: '2026-12-01', toDate: '2026-12-31', status: 'all' },
      signal,
    })
  })
  it('可信详情只读取指定排课并投影安全字段', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ ...row, internalValue: 'not-projected' })
    expect(await getManagerSchedule(9)).toEqual(row)
    vi.mocked(requestData).mockResolvedValueOnce({ ...row, scheduleId: 10 })
    await expect(getManagerSchedule(9)).rejects.toThrow('店长排课响应不符合API契约')
  })
  it('创建/更新显式投影写白名单并保留null，不允许客户端决定时长和本店', async () => {
    vi.mocked(requestData).mockResolvedValue(row)
    await createManagerSchedule({ ...input, storeId: 2, durationMinutes: 999 } as ScheduleInput)
    expect(requestData).toHaveBeenLastCalledWith({
      method: 'POST',
      url: '/manager/store-course-schedules',
      data: input,
      signal: undefined,
    })
    await updateManagerSchedule(9, {
      coachId: null,
      classroomName: null,
      endTime: 'bad',
    } as Partial<ScheduleInput>)
    expect(requestData).toHaveBeenLastCalledWith({
      method: 'PATCH',
      url: '/manager/store-course-schedules/9',
      data: { coachId: null, classroomName: null },
      signal: undefined,
    })
  })
  it('DELETE无body并要求真实null成功，不吞掉伪响应', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(null).mockResolvedValueOnce({ deleted: true })
    await expect(deleteManagerSchedule(9)).resolves.toBeNull()
    expect(requestData).toHaveBeenNthCalledWith(1, {
      method: 'DELETE',
      url: '/manager/store-course-schedules/9',
      signal: undefined,
    })
    await expect(deleteManagerSchedule(9)).rejects.toThrow()
  })
  it.each([
    { records: [], total: -1, totalPages: 0, page: 1, size: 20 },
    { records: [{ ...row, status: 2 }], total: 1, totalPages: 1, page: 1, size: 20 },
    { records: [{ ...row, durationMinutes: '90' }], total: 1, totalPages: 1, page: 1, size: 20 },
    { records: [{ ...row, courseDate: '2026-02-31' }], total: 1, totalPages: 1, page: 1, size: 20 },
    { records: [{ ...row, startTime: '2026-12-02' }], total: 1, totalPages: 1, page: 1, size: 20 },
    {
      records: [{ ...row, startTime: '2026-12-02T08:00:00' }],
      total: 1,
      totalPages: 1,
      page: 1,
      size: 20,
    },
    { records: [{ ...row, endTime: row.startTime }], total: 1, totalPages: 1, page: 1, size: 20 },
    { records: [{ ...row, durationMinutes: 60 }], total: 1, totalPages: 1, page: 1, size: 20 },
    { records: [], total: 0, totalPages: 1, page: 1, size: 20 },
  ])('拒绝损坏分页或排课字段', async (value) => {
    vi.mocked(requestData).mockResolvedValueOnce(value)
    await expect(
      getManagerSchedules({
        page: 1,
        size: 20,
        fromDate: '2026-12-01',
        toDate: '2026-12-07',
        status: 'all',
      }),
    ).rejects.toThrow()
  })
  it.each([0, -1, NaN, Infinity])('非法目标%s不触发网络', async (id) => {
    await expect(getManagerSchedule(id)).rejects.toThrow()
    await expect(updateManagerSchedule(id, { status: 0 })).rejects.toThrow()
    await expect(deleteManagerSchedule(id)).rejects.toThrow()
    expect(requestData).not.toHaveBeenCalled()
  })
})

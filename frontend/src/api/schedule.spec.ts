import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import { getMemberSchedules } from './schedule'

vi.mock('./http', async (importOriginal) => ({
  ...(await importOriginal<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))

beforeEach(() => vi.mocked(requestData).mockReset())

const row = {
  scheduleId: 13,
  storeId: 2,
  courseId: 4,
  courseName: '晨间训练',
  coachId: null,
  coachName: null,
  courseDate: '2026-12-01',
  startTime: '2026-12-01T08:00:00+08:00',
  endTime: '2026-12-01T09:30:00+08:00',
  durationMinutes: 90,
  classroomName: 'A教室',
  status: 1,
  createdAt: '2026-11-29T02:00:00Z',
  updatedAt: '2026-11-29T02:00:00Z',
}

describe('会员和教练的当前门店课表API', () => {
  it('读取服务端七日分页且不发送可选门店或状态参数', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({
      records: [row],
      total: 21,
      totalPages: 2,
      page: 2,
      size: 20,
    })
    const signal = new AbortController().signal
    await expect(
      getMemberSchedules({
        page: 2,
        size: 20,
        fromDate: '2026-12-01',
        toDate: '2026-12-07',
        signal,
      }),
    ).resolves.toMatchObject({
      records: [row],
      total: 21,
      totalPages: 2,
      page: 2,
      size: 20,
    })
    expect(requestData).toHaveBeenCalledWith({
      url: '/me/store-course-schedules',
      method: 'GET',
      params: { page: 2, size: 20, fromDate: '2026-12-01', toDate: '2026-12-07' },
      signal,
    })
  })

  it.each([
    { records: [], total: 0, totalPages: 1, page: 1, size: 20 },
    { records: [{ ...row, status: 0 }], total: 1, totalPages: 1, page: 1, size: 20 },
    { records: [{ ...row, courseId: '4' }], total: 1, totalPages: 1, page: 1, size: 20 },
  ])('拒绝格式错误的课表响应', async (value) => {
    vi.mocked(requestData).mockResolvedValueOnce(value)
    await expect(
      getMemberSchedules({ page: 1, size: 20, fromDate: '2026-12-01', toDate: '2026-12-07' }),
    ).rejects.toThrow()
  })
})

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import { getFavoritePage, getFavoriteStatus, setFavorite } from './favorites'
import { makeAction, makeCourse } from '../components/public/fixtures'
vi.mock('./http', async (importOriginal) => ({
  ...(await importOriginal<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))
beforeEach(() => vi.mocked(requestData).mockReset())
describe('公开详情收藏协议', () => {
  it.each(['actions', 'courses'] as const)(
    '%s只读单个目标状态、幂等PUT与DELETE不发送body',
    async (kind) => {
      const key = kind === 'actions' ? 'actionId' : 'courseId'
      const path = kind === 'actions' ? 'action-favorites' : 'course-favorites'
      vi.mocked(requestData)
        .mockResolvedValueOnce({ records: [{ [key]: 3, favorited: false }] })
        .mockResolvedValueOnce({ [key]: 3, favorited: true })
        .mockResolvedValueOnce({ [key]: 3, favorited: false })
      expect(await getFavoriteStatus(kind, 3)).toBe(false)
      expect(await setFavorite(kind, 3, true)).toBe(true)
      expect(await setFavorite(kind, 3, false)).toBe(false)
      expect(requestData).toHaveBeenNthCalledWith(1, {
        method: 'GET',
        url: `/me/${path}/status`,
        params: { ids: '3' },
        signal: undefined,
      })
      expect(requestData).toHaveBeenNthCalledWith(2, {
        method: 'PUT',
        url: `/me/${path}/3`,
        signal: undefined,
      })
      expect(requestData).toHaveBeenNthCalledWith(3, {
        method: 'DELETE',
        url: `/me/${path}/3`,
        signal: undefined,
      })
    },
  )
  it.each([
    { records: [] },
    { records: [{ actionId: 4, favorited: true }] },
    { records: [{ actionId: 3, favorited: 'true' }] },
  ])('拒绝与目标不符/不完整状态', async (value) => {
    vi.mocked(requestData).mockResolvedValueOnce(value)
    await expect(getFavoriteStatus('actions', 3)).rejects.toThrow()
  })
  it('服务端返回相反收藏结果不假报成功', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ actionId: 3, favorited: false })
    await expect(setFavorite('actions', 3, true)).rejects.toThrow()
  })

  it.each([
    [
      'actions',
      {
        favoriteId: 9,
        userId: 3,
        actionId: 1,
        createdAt: '2026-11-29T01:00:00Z',
        action: makeAction(),
      },
    ],
    [
      'courses',
      {
        favoriteId: 10,
        userId: 3,
        courseId: 2,
        createdAt: '2026-11-29T01:00:00Z',
        course: makeCourse(2),
      },
    ],
  ] as const)('分页读取本人%s收藏及其安全目标', async (kind, record) => {
    vi.mocked(requestData).mockResolvedValueOnce({
      records: [record],
      total: 11,
      totalPages: 2,
      page: 2,
      size: 10,
      privateExtra: 'not projected',
    })
    const signal = new AbortController().signal
    const result = await getFavoritePage(kind, { page: 2, size: 10, signal })
    expect(result.records).toEqual([record])
    expect(result.total).toBe(11)
    expect(requestData).toHaveBeenCalledWith({
      method: 'GET',
      url: `/me/${kind === 'actions' ? 'action-favorites' : 'course-favorites'}`,
      params: { page: 2, size: 10 },
      signal,
    })
  })

  it('拒绝与收藏目标ID不符的嵌套记录', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({
      records: [
        {
          favoriteId: 1,
          userId: 3,
          actionId: 99,
          createdAt: '2026-11-29T01:00:00Z',
          action: makeAction(),
        },
      ],
      total: 1,
      totalPages: 1,
      page: 1,
      size: 10,
    })
    await expect(getFavoritePage('actions', { page: 1, size: 10 })).rejects.toThrow()
  })

  it('拒绝负数总量，即使其计算页数被伪造为零', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({
      records: [],
      total: -1,
      totalPages: 0,
      page: 1,
      size: 10,
    })
    await expect(getFavoritePage('courses', { page: 1, size: 10 })).rejects.toThrow()
  })
})

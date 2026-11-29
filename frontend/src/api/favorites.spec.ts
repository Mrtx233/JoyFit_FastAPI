import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import { getFavoriteStatus, setFavorite } from './favorites'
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
})

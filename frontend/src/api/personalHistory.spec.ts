import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import { getPersonalHistory } from './personalHistory'

vi.mock('./http', async (original) => ({
  ...(await original<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))
beforeEach(() => vi.mocked(requestData).mockReset())
const base = { userId: 7, createdAt: '2026-11-29T02:00:00Z' }
const rows = {
  posts: {
    ...base,
    postId: 1,
    authorNickname: '合成昵称',
    title: '历史标题',
    content: '<img src=x>纯文本',
    likeCount: 0,
    commentCount: 2,
    status: 0,
  },
  comments: {
    ...base,
    commentId: 2,
    postId: 1,
    authorNickname: '合成昵称',
    parentId: 11,
    content: '深层评论',
    status: 0,
  },
  likes: { ...base, likeId: 3, postId: 1, postTitle: null },
  stores: { ...base, id: 4, roleId: 3, storeId: null },
}
const paged = (record: unknown) => ({
  records: [record],
  total: 11,
  totalPages: 2,
  page: 2,
  size: 10,
})

describe('本人历史API', () => {
  it.each(['posts', 'comments', 'likes', 'stores'] as const)(
    '%s使用可信本人路径并投影安全字段，保留隐藏/未绑定历史',
    async (kind) => {
      vi.mocked(requestData).mockResolvedValueOnce(paged({ ...rows[kind], secret: 'drop' }))
      const signal = new AbortController().signal
      const result = await getPersonalHistory(kind, { page: 2, size: 10, signal }, 7)
      expect(result.records).toEqual([{ ...rows[kind], kind }])
      expect(requestData).toHaveBeenCalledWith({
        method: 'GET',
        url: kind === 'stores' ? '/me/store-relations' : `/me/forum/${kind}`,
        params: { page: 2, size: 10 },
        signal,
      })
    },
  )
  it.each([
    { ...rows.posts, userId: 8 },
    { ...rows.posts, status: '0' },
    { ...rows.posts, createdAt: 'bad time' },
    { ...rows.posts, likeCount: -1 },
  ])('拒绝跨账号或错误字段响应', async (record) => {
    vi.mocked(requestData).mockResolvedValueOnce(paged(record))
    await expect(getPersonalHistory('posts', { page: 2, size: 10 }, 7)).rejects.toThrow(
      '本人历史响应不符合API契约',
    )
  })
  it.each([
    { ...paged(rows.posts), total: -1 },
    { ...paged(rows.posts), totalPages: 3 },
    { ...paged(rows.posts), page: 1 },
  ])('拒绝伪分页响应', async (record) => {
    vi.mocked(requestData).mockResolvedValueOnce(record)
    await expect(getPersonalHistory('posts', { page: 2, size: 10 }, 7)).rejects.toThrow()
  })
})

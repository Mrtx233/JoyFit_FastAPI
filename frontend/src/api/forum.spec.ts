import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import {
  createForumComment,
  createForumPost,
  getForumComments,
  getForumLikeStatuses,
  getForumLikes,
  getForumPost,
  getForumPosts,
  setForumLike,
} from './forum'
vi.mock('./http', async (importOriginal) => {
  const actual = await importOriginal<{ ApiError: typeof Error }>()
  return { ...actual, requestData: vi.fn() }
})
const post = {
  postId: 1,
  userId: 2,
  authorNickname: '合成昵称',
  title: '<script>文本标题</script>',
  content: '纯文本正文',
  createdAt: '2026-11-29T04:00:00Z',
  status: 1,
  likeCount: 0,
  commentCount: 1,
}
const comment = {
  commentId: 11,
  postId: 1,
  userId: 2,
  authorNickname: '合成昵称',
  parentId: 10,
  content: '任意深度回复',
  createdAt: '2026-11-29T04:00:00Z',
  status: 1,
}
const like = {
  likeId: 1,
  postId: 1,
  userId: 2,
  authorNickname: '合成昵称',
  createdAt: '2026-11-29T04:00:00Z',
}
const page = (records: unknown[]) => ({
  records,
  total: records.length,
  totalPages: records.length ? 1 : 0,
  page: 1,
  size: 10,
})
beforeEach(() => vi.mocked(requestData).mockReset())

describe('论坛接口与分页安全读取', () => {
  it('公开列表只读摘要，显式public且只传服务端分页参数', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(
      page([{ ...post, excerpt: '摘要', private: '不传播' }]),
    )
    const controller = new AbortController()
    const result = await getForumPosts({ page: 1, size: 10, signal: controller.signal })
    expect(requestData).toHaveBeenCalledWith({
      url: '/index/forum/posts',
      method: 'GET',
      sessionMode: 'public',
      params: { page: 1, size: 10 },
      signal: controller.signal,
    })
    expect(result.records[0]).toEqual({
      postId: 1,
      userId: 2,
      authorNickname: '合成昵称',
      title: post.title,
      excerpt: '摘要',
      createdAt: post.createdAt,
      status: 1,
      likeCount: 0,
      commentCount: 1,
    })
    expect(result.records[0]).not.toHaveProperty('content')
    expect(result.records[0]).not.toHaveProperty('private')
  })
  it('详情读取真实正文并保留字面HTML文本', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(post)
    expect(await getForumPost(1)).toEqual(post)
    expect(requestData).toHaveBeenCalledWith(
      expect.objectContaining({ url: '/index/forum/posts/1', sessionMode: 'public' }),
    )
  })
  it('评论平铺保留跨页parentId，不造单评论读取端点', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(page([comment]))
    expect((await getForumComments(1, { page: 1, size: 10 })).records[0]?.parentId).toBe(10)
    expect(requestData).toHaveBeenCalledWith(
      expect.objectContaining({ url: '/index/forum/posts/1/comments', sessionMode: 'public' }),
    )
  })
  it('点赞名单只投影公开昵称等契约字段', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(page([{ ...like, phone: '不传播' }]))
    expect((await getForumLikes(1, { page: 1, size: 10 })).records[0]).toEqual(like)
  })
  it.each([0, -1, 1.5, Number.MAX_SAFE_INTEGER + 1])('非法资源ID%s不发请求', async (id) => {
    await expect(async () => getForumPost(id)).rejects.toThrow('论坛资源编号无效')
    expect(requestData).not.toHaveBeenCalled()
  })
  it.each([
    { ...page([post]), totalPages: 2 },
    { ...page([post]), size: 201 },
    { ...page([post]), records: [{ ...post, excerpt: 'x'.repeat(201) }] },
    { ...page([post]), records: [{ ...post, excerpt: '摘要', status: 0 }] },
  ])('拒绝违反分页或公开摘要契约的响应', async (result) => {
    vi.mocked(requestData).mockResolvedValueOnce(result)
    await expect(getForumPosts({ page: 1, size: 10 })).rejects.toThrow('论坛响应不符合API契约')
  })
  it('拒绝错帖评论，避免在当前动态挂入他帖回复', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(page([{ ...comment, postId: 2 }]))
    await expect(getForumComments(1, { page: 1, size: 10 })).rejects.toThrow()
  })
  it('拒绝错帖详情和无效公开作者', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ ...post, postId: 2 })
    await expect(getForumPost(1)).rejects.toThrow()
    vi.mocked(requestData).mockResolvedValueOnce({ ...post, userId: 1.5 })
    await expect(getForumPost(1)).rejects.toThrow()
  })
  it('本人状态有界、按请求顺序验证，不携带客户端userId', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ records: [{ postId: 1, liked: false }] })
    expect(await getForumLikeStatuses([1])).toEqual([{ postId: 1, liked: false }])
    expect(requestData).toHaveBeenCalledWith({
      url: '/me/forum/like-status',
      method: 'GET',
      params: { postIds: '1' },
      signal: undefined,
    })
  })
  it.each([
    { ids: [] },
    { ids: [1, 1] },
    { ids: [0] },
    { ids: Array.from({ length: 201 }, (_, index) => index + 1) },
  ])('拒绝无界/重复/非法状态查询', async ({ ids }) => {
    await expect(getForumLikeStatuses(ids)).rejects.toThrow()
    expect(requestData).not.toHaveBeenCalled()
  })
  it('拒绝乱序或错误的本人状态响应', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ records: [{ postId: 2, liked: true }] })
    await expect(getForumLikeStatuses([1])).rejects.toThrow()
  })
  it('发帖仅提交标题正文，作者和状态不由客户端注入', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(post)
    const input = { title: '标题', content: '正文', userId: 999, status: 0 }
    await createForumPost(input)
    expect(requestData).toHaveBeenCalledWith({
      url: '/forum/posts',
      method: 'POST',
      data: { title: '标题', content: '正文' },
      signal: undefined,
    })
  })
  it('评论保留显式null或父ID语义，目标帖子仅取path', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(comment)
    const signal = new AbortController().signal
    await createForumComment(1, { content: '回复', parentId: 10 }, signal)
    expect(requestData).toHaveBeenCalledWith({
      url: '/forum/posts/1/comments',
      method: 'POST',
      data: { content: '回复', parentId: 10 },
      signal,
    })
  })
  it.each([true, false])('明确期望点赞状态%s使用幂等PUT/DELETE且无body', async (liked) => {
    vi.mocked(requestData).mockResolvedValueOnce({ postId: 1, liked, likeCount: liked ? 4 : 3 })
    expect((await setForumLike(1, liked)).liked).toBe(liked)
    expect(requestData).toHaveBeenCalledWith({
      url: '/forum/posts/1/like',
      method: liked ? 'PUT' : 'DELETE',
      signal: undefined,
    })
  })
  it('拒绝不同期望状态或负数计数的写响应', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ postId: 1, liked: false, likeCount: 0 })
    await expect(setForumLike(1, true)).rejects.toThrow()
  })
})

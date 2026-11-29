import { ApiError, requestData } from './http'
import type { PageResult } from '../composables/usePagedQuery'
import type {
  ForumComment,
  ForumLike,
  ForumLikeState,
  ForumLikeStatus,
  ForumPageQuery,
  ForumPost,
  ForumPostSummary,
} from '../types/forum'

const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const id = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) > 0
const count = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0
const text = (value: unknown): value is string => typeof value === 'string'
const time = (value: unknown) => text(value) && Number.isFinite(Date.parse(value))
const invalid = () => new ApiError(0, '论坛响应不符合API契约，请稍后重试')
function requireId(value: number) {
  if (!id(value)) throw new ApiError(400, '论坛资源编号无效')
  return value
}
function publicAuthor(value: Record<string, unknown>) {
  return id(value.userId) && text(value.authorNickname) && time(value.createdAt)
}
function isPostBase(value: Record<string, unknown>) {
  return (
    id(value.postId) &&
    publicAuthor(value) &&
    text(value.title) &&
    count(value.likeCount) &&
    count(value.commentCount) &&
    value.status === 1
  )
}
function post(value: unknown): ForumPost {
  if (!record(value) || !isPostBase(value) || !text(value.content)) throw invalid()
  return {
    postId: value.postId as number,
    userId: value.userId as number,
    authorNickname: value.authorNickname as string,
    title: value.title as string,
    content: value.content,
    likeCount: value.likeCount as number,
    commentCount: value.commentCount as number,
    createdAt: value.createdAt as string,
    status: 1,
  }
}
function summary(value: unknown): ForumPostSummary {
  if (
    !record(value) ||
    !isPostBase(value) ||
    !text(value.excerpt) ||
    [...value.excerpt].length > 200
  )
    throw invalid()
  const { content: _content, ...safe } = post({ ...value, content: '' })
  void _content
  return { ...safe, excerpt: value.excerpt }
}
function comment(value: unknown): ForumComment {
  if (
    !record(value) ||
    !id(value.commentId) ||
    !id(value.postId) ||
    !publicAuthor(value) ||
    !(value.parentId === null || id(value.parentId)) ||
    !text(value.content) ||
    value.status !== 1
  )
    throw invalid()
  return {
    commentId: value.commentId,
    postId: value.postId,
    userId: value.userId as number,
    authorNickname: value.authorNickname as string,
    parentId: value.parentId as number | null,
    content: value.content,
    createdAt: value.createdAt as string,
    status: 1,
  }
}
function like(value: unknown): ForumLike {
  if (!record(value) || !id(value.likeId) || !id(value.postId) || !publicAuthor(value))
    throw invalid()
  return {
    likeId: value.likeId,
    postId: value.postId,
    userId: value.userId as number,
    authorNickname: value.authorNickname as string,
    createdAt: value.createdAt as string,
  }
}
function page<T>(value: unknown, parse: (row: unknown) => T): PageResult<T> {
  if (
    !record(value) ||
    !Array.isArray(value.records) ||
    !id(value.page) ||
    !id(value.size) ||
    value.size > 200 ||
    !count(value.total) ||
    value.totalPages !== Math.ceil(Number(value.total) / value.size) ||
    value.records.length > value.size
  )
    throw invalid()
  return {
    records: value.records.map(parse),
    total: value.total as number,
    totalPages: value.totalPages as number,
    page: value.page,
    size: value.size,
  }
}
function publicPage<T>(url: string, query: ForumPageQuery, parse: (row: unknown) => T) {
  return requestData<unknown>({
    url,
    method: 'GET',
    sessionMode: 'public',
    params: { page: query.page, size: query.size },
    signal: query.signal,
  }).then((value) => page(value, parse))
}
export const getForumPosts = (query: ForumPageQuery) =>
  publicPage('/index/forum/posts', query, summary)
export const getForumPost = (postId: number, signal?: AbortSignal) =>
  requestData<unknown>({
    url: `/index/forum/posts/${requireId(postId)}`,
    method: 'GET',
    sessionMode: 'public',
    signal,
  }).then((value) => {
    const result = post(value)
    if (result.postId !== postId) throw invalid()
    return result
  })
export const getForumComments = (postId: number, query: ForumPageQuery) =>
  publicPage(`/index/forum/posts/${requireId(postId)}/comments`, query, (value) => {
    const result = comment(value)
    if (result.postId !== postId) throw invalid()
    return result
  })
export const getForumLikes = (postId: number, query: ForumPageQuery) =>
  publicPage(`/index/forum/posts/${requireId(postId)}/likes`, query, (value) => {
    const result = like(value)
    if (result.postId !== postId) throw invalid()
    return result
  })
export async function getForumLikeStatuses(
  postIds: number[],
  signal?: AbortSignal,
): Promise<ForumLikeStatus[]> {
  if (
    !postIds.length ||
    postIds.length > 200 ||
    new Set(postIds).size !== postIds.length ||
    postIds.some((value) => !id(value))
  )
    throw new ApiError(400, '请选择1至200条不同的动态')
  const value = await requestData<unknown>({
    url: '/me/forum/like-status',
    method: 'GET',
    params: { postIds: postIds.join(',') },
    signal,
  })
  if (!record(value) || !Array.isArray(value.records) || value.records.length !== postIds.length)
    throw invalid()
  return value.records.map((row, index) => {
    if (!record(row) || row.postId !== postIds[index] || typeof row.liked !== 'boolean')
      throw invalid()
    return { postId: row.postId as number, liked: row.liked }
  })
}
export const createForumPost = (input: { title: string; content: string }, signal?: AbortSignal) =>
  requestData<unknown>({
    url: '/forum/posts',
    method: 'POST',
    data: { title: input.title, content: input.content },
    signal,
  }).then(post)
export const createForumComment = (
  postId: number,
  input: { content: string; parentId?: number | null },
  signal?: AbortSignal,
) =>
  requestData<unknown>({
    url: `/forum/posts/${requireId(postId)}/comments`,
    method: 'POST',
    data: { content: input.content, parentId: input.parentId },
    signal,
  }).then((value) => {
    const result = comment(value)
    if (result.postId !== postId) throw invalid()
    return result
  })
export async function setForumLike(
  postId: number,
  liked: boolean,
  signal?: AbortSignal,
): Promise<ForumLikeState> {
  const value = await requestData<unknown>({
    url: `/forum/posts/${requireId(postId)}/like`,
    method: liked ? 'PUT' : 'DELETE',
    signal,
  })
  if (!record(value) || value.postId !== postId || value.liked !== liked || !count(value.likeCount))
    throw invalid()
  return { postId, liked, likeCount: value.likeCount as number }
}

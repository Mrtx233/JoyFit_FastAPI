import { ApiError, requestData } from './http'
import type { PageResult } from '../composables/usePagedQuery'

export type HistoryKind = 'posts' | 'comments' | 'likes' | 'stores'
interface HistoryBase {
  userId: number
  createdAt: string
}
export interface OwnPost extends HistoryBase {
  kind: 'posts'
  postId: number
  authorNickname: string
  title: string
  content: string
  likeCount: number
  commentCount: number
  status: number
}
export interface OwnComment extends HistoryBase {
  kind: 'comments'
  commentId: number
  postId: number
  authorNickname: string
  parentId: number | null
  content: string
  status: number
}
export interface OwnLike extends HistoryBase {
  kind: 'likes'
  likeId: number
  postId: number
  postTitle: string | null
}
export interface OwnStoreRelation extends HistoryBase {
  kind: 'stores'
  id: number
  roleId: number
  storeId: number | null
}
export type PersonalHistoryItem = OwnPost | OwnComment | OwnLike | OwnStoreRelation
const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
const id = (value: unknown) => Number.isSafeInteger(value) && Number(value) > 0
const count = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0
const text = (value: unknown) => typeof value === 'string'
const invalid = () => new ApiError(0, '本人历史响应不符合API契约')

function parse(kind: HistoryKind, value: unknown, userId?: number): PersonalHistoryItem {
  if (
    !object(value) ||
    !id(value.userId) ||
    (userId !== undefined && userId !== value.userId) ||
    !text(value.createdAt) ||
    !Number.isFinite(Date.parse(value.createdAt as string))
  )
    throw invalid()
  const base = { userId: value.userId as number, createdAt: value.createdAt as string }
  if (kind === 'stores') {
    if (
      !id(value.id) ||
      ![1, 2, 3, 4].includes(value.roleId as number) ||
      !(value.storeId === null || id(value.storeId))
    )
      throw invalid()
    return {
      ...base,
      kind,
      id: value.id as number,
      roleId: value.roleId as number,
      storeId: value.storeId as number | null,
    }
  }
  if (!id(value.postId)) throw invalid()
  if (kind === 'likes') {
    if (!id(value.likeId) || !(value.postTitle === null || text(value.postTitle))) throw invalid()
    return {
      ...base,
      kind,
      likeId: value.likeId as number,
      postId: value.postId as number,
      postTitle: value.postTitle as string | null,
    }
  }
  if (
    !text(value.authorNickname) ||
    !text(value.content) ||
    ![0, 1].includes(value.status as number)
  )
    throw invalid()
  const content = {
    ...base,
    postId: value.postId as number,
    authorNickname: value.authorNickname as string,
    content: value.content as string,
    status: value.status as number,
  }
  if (kind === 'comments') {
    if (!id(value.commentId) || !(value.parentId === null || id(value.parentId))) throw invalid()
    return {
      ...content,
      kind,
      commentId: value.commentId as number,
      parentId: value.parentId as number | null,
    }
  }
  if (!text(value.title) || !count(value.likeCount) || !count(value.commentCount)) throw invalid()
  return {
    ...content,
    kind,
    title: value.title as string,
    likeCount: value.likeCount as number,
    commentCount: value.commentCount as number,
  }
}

export async function getPersonalHistory(
  kind: HistoryKind,
  query: { page: number; size: number; signal?: AbortSignal },
  expectedUserId?: number,
): Promise<PageResult<PersonalHistoryItem>> {
  const value = await requestData<unknown>({
    method: 'GET',
    url: kind === 'stores' ? '/me/store-relations' : `/me/forum/${kind}`,
    params: { page: query.page, size: query.size },
    signal: query.signal,
  })
  if (
    !object(value) ||
    !Array.isArray(value.records) ||
    !count(value.total) ||
    value.totalPages !== Math.ceil(Number(value.total) / query.size) ||
    value.page !== query.page ||
    value.size !== query.size ||
    value.records.length > query.size
  )
    throw invalid()
  return {
    records: value.records.map((row) => parse(kind, row, expectedUserId)),
    total: value.total as number,
    totalPages: value.totalPages as number,
    page: query.page,
    size: query.size,
  }
}

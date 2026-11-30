import { ApiError, requestData } from './http'
import { parsePublicItem } from './public'
import type { Action, Course } from '../types/public'
import type { PageResult } from '../composables/usePagedQuery'
export type FavoriteKind = 'actions' | 'courses'
const segment = { actions: 'action-favorites', courses: 'course-favorites' }
const key = { actions: 'actionId', courses: 'courseId' }
export type FavoriteItem =
  | { favoriteId: number; userId: number; actionId: number; createdAt: string; action: Action }
  | { favoriteId: number; userId: number; courseId: number; createdAt: string; course: Course }
function checkId(id: number) {
  if (!Number.isSafeInteger(id) || id < 1) throw new ApiError(400, '内容编号无效')
}
function read(value: unknown, kind: FavoriteKind, id: number): boolean {
  if (
    !value ||
    typeof value !== 'object' ||
    (value as Record<string, unknown>)[key[kind]] !== id ||
    typeof (value as Record<string, unknown>).favorited !== 'boolean'
  )
    throw new ApiError(0, '收藏响应不符合API契约')
  return (value as { favorited: boolean }).favorited
}
export async function getFavoritePage(
  kind: FavoriteKind,
  query: { page: number; size: number; signal?: AbortSignal },
): Promise<PageResult<FavoriteItem>> {
  const data = await requestData<unknown>({
    method: 'GET',
    url: `/me/${segment[kind]}`,
    params: { page: query.page, size: query.size },
    signal: query.signal,
  })
  if (
    !data ||
    typeof data !== 'object' ||
    !Array.isArray((data as Record<string, unknown>).records) ||
    !Number.isSafeInteger((data as Record<string, unknown>).total) ||
    Number((data as Record<string, unknown>).total) < 0 ||
    (data as Record<string, unknown>).totalPages !==
      Math.ceil(Number((data as Record<string, unknown>).total) / query.size) ||
    (data as Record<string, unknown>).page !== query.page ||
    (data as Record<string, unknown>).size !== query.size ||
    (data as { records: unknown[] }).records.length > query.size
  )
    throw new ApiError(0, '收藏列表响应不符合API契约')
  const rows = (data as { records: unknown[] }).records.map((value) => {
    if (
      !value ||
      typeof value !== 'object' ||
      !Number.isSafeInteger((value as Record<string, unknown>).favoriteId) ||
      Number((value as Record<string, unknown>).favoriteId) < 1 ||
      !Number.isSafeInteger((value as Record<string, unknown>).userId) ||
      Number((value as Record<string, unknown>).userId) < 1 ||
      typeof (value as Record<string, unknown>).createdAt !== 'string' ||
      !Number.isFinite(Date.parse((value as Record<string, unknown>).createdAt as string))
    )
      throw new ApiError(0, '收藏记录响应不符合API契约')
    const record = value as Record<string, unknown>
    const target = record[kind === 'actions' ? 'action' : 'course']
    const parsedTarget = parsePublicItem(kind, target)
    const targetId =
      kind === 'actions' ? (parsedTarget as Action).actionId : (parsedTarget as Course).courseId
    if (record[key[kind]] !== targetId) throw new ApiError(0, '收藏目标响应不一致')
    return kind === 'actions'
      ? {
          favoriteId: record.favoriteId as number,
          userId: record.userId as number,
          actionId: targetId,
          createdAt: record.createdAt as string,
          action: parsedTarget as Action,
        }
      : {
          favoriteId: record.favoriteId as number,
          userId: record.userId as number,
          courseId: targetId,
          createdAt: record.createdAt as string,
          course: parsedTarget as Course,
        }
  })
  return {
    records: rows,
    total: Number((data as Record<string, unknown>).total),
    totalPages: Number((data as Record<string, unknown>).totalPages),
    page: query.page,
    size: query.size,
  }
}
export async function getFavoriteStatus(
  kind: FavoriteKind,
  id: number,
  signal?: AbortSignal,
): Promise<boolean> {
  checkId(id)
  const data = await requestData<unknown>({
    method: 'GET',
    url: `/me/${segment[kind]}/status`,
    params: { ids: String(id) },
    signal,
  })
  if (
    !data ||
    typeof data !== 'object' ||
    !Array.isArray((data as { records?: unknown }).records) ||
    (data as { records: unknown[] }).records.length !== 1
  )
    throw new ApiError(0, '收藏状态响应不符合API契约')
  return read((data as { records: unknown[] }).records[0], kind, id)
}
export async function setFavorite(
  kind: FavoriteKind,
  id: number,
  favorited: boolean,
  signal?: AbortSignal,
): Promise<boolean> {
  checkId(id)
  const actual = read(
    await requestData<unknown>({
      method: favorited ? 'PUT' : 'DELETE',
      url: `/me/${segment[kind]}/${id}`,
      signal,
    }),
    kind,
    id,
  )
  if (actual !== favorited) throw new ApiError(0, '收藏结果与操作不一致')
  return actual
}

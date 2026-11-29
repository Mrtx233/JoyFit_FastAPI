import { ApiError, requestData } from './http'
export type FavoriteKind = 'actions' | 'courses'
const segment = { actions: 'action-favorites', courses: 'course-favorites' }
const key = { actions: 'actionId', courses: 'courseId' }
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

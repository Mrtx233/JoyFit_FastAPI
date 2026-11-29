import { computed, getCurrentScope, onScopeDispose, ref, toValue, watch } from 'vue'
import type { MaybeRefOrGetter } from 'vue'
import { useLatestRequest } from './useLatestRequest'
import { useSessionStore } from '../stores/session'

export interface PageResult<T> {
  records: T[]
  total: number
  totalPages: number
  page: number
  size: number
}

export type QueryFilters = Record<string, string | number | boolean | null | undefined>

export interface PageQuery<F extends QueryFilters> {
  page: number
  size: number
  filters: F
  signal: AbortSignal
}

export function usePagedQuery<T, F extends QueryFilters>(
  fetchPage: (query: PageQuery<F>) => Promise<PageResult<T>>,
  options: { filters: MaybeRefOrGetter<F>; size?: number; immediate?: boolean },
) {
  const page = ref(1)
  const size = ref(options.size ?? 10)
  if (!Number.isInteger(size.value) || size.value < 1 || size.value > 200) {
    throw new RangeError('分页大小必须为1—200的整数')
  }
  const session = useSessionStore()
  const request = useLatestRequest<PageResult<T>>()
  let refreshVersion = 0
  const records = computed(() => request.data.value?.records ?? [])
  const total = computed(() => request.data.value?.total ?? 0)
  const totalPages = computed(() => request.data.value?.totalPages ?? 0)

  async function refresh() {
    refreshVersion += 1
    const currentPage = page.value
    const currentSize = size.value
    const filters = { ...toValue(options.filters) }
    return request.run(async (signal) => {
      const result = await fetchPage({ page: currentPage, size: currentSize, filters, signal })
      if (
        !Array.isArray(result.records) ||
        !Number.isSafeInteger(result.total) ||
        result.total < 0 ||
        result.page !== currentPage ||
        result.size !== currentSize ||
        result.totalPages !== Math.ceil(result.total / currentSize) ||
        result.records.length > currentSize
      )
        throw new Error('分页响应不符合API契约')
      return result
    })
  }

  async function setPage(value: number) {
    if (!Number.isSafeInteger(value) || value < 1) throw new RangeError('页码必须为正整数')
    page.value = value
    request.reset()
    return refresh()
  }

  async function setSize(value: number) {
    if (!Number.isInteger(value) || value < 1 || value > 200) {
      throw new RangeError('分页大小必须为1—200的整数')
    }
    size.value = value
    page.value = 1
    request.reset()
    return refresh()
  }

  /** 删除成功后调用，只在当前筛选上下文中重取；末页空了再退到有效页。 */
  async function refreshAfterDelete() {
    const snapshot = session.capture()
    const originalPage = page.value
    const originalSize = size.value
    const originalFilters = { ...toValue(options.filters) }
    const expectedVersion = refreshVersion + 1
    const result = await refresh()
    const currentFilters = toValue(options.filters)
    if (
      !result ||
      refreshVersion !== expectedVersion ||
      page.value !== originalPage ||
      size.value !== originalSize ||
      !session.isCurrent(snapshot) ||
      request.data.value !== result ||
      Object.keys(currentFilters).length !== Object.keys(originalFilters).length ||
      Object.keys(originalFilters).some(
        (key) => !Object.is(originalFilters[key], currentFilters[key]),
      )
    )
      return
    const lastPage = Math.max(1, result.totalPages)
    if (page.value > lastPage) return setPage(lastPage)
    return result
  }

  const stop = watch(
    () => toValue(options.filters),
    () => {
      page.value = 1
      request.reset()
      void refresh()
    },
    { deep: true, flush: 'sync' },
  )
  if (getCurrentScope()) onScopeDispose(stop)
  if (options.immediate !== false) void refresh()

  return {
    page,
    size,
    records,
    total,
    totalPages,
    loading: request.loading,
    error: request.error,
    refresh,
    refreshAfterDelete,
    setPage,
    setSize,
    reset: request.reset,
  }
}

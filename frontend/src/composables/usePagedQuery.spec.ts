import { beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, reactive, watch } from 'vue'
import { flushPromises } from '@vue/test-utils'
import { usePagedQuery } from './usePagedQuery'
import type { PageQuery, PageResult } from './usePagedQuery'

function makeSession() {
  const state = reactive({ generation: 0, token: 'a' as string | null })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
let session: ReturnType<typeof makeSession>
vi.mock('../stores/session', () => ({ useSessionStore: () => session }))
beforeEach(() => {
  session = makeSession()
  vi.clearAllMocks()
})
function result(page = 1, size = 10, total = 23): PageResult<number> {
  return {
    page,
    size,
    total,
    totalPages: Math.ceil(total / size),
    records: page <= Math.ceil(total / size) ? [page] : [],
  }
}

describe('usePagedQuery', () => {
  it('每次仅请求服务端指定页，修改筛选或size均回第一页', async () => {
    const scope = effectScope()
    const filters = reactive({ categoryId: 1 })
    const fetcher = vi.fn(async ({ page, size }: PageQuery<{ categoryId: number }>) =>
      result(page, size),
    )
    const query = scope.run(() => usePagedQuery(fetcher, { filters }))!
    await flushPromises()
    await query.setPage(3)
    expect(fetcher.mock.calls.at(-1)?.[0]).toMatchObject({
      page: 3,
      size: 10,
      filters: { categoryId: 1 },
    })
    expect(query.records.value).toEqual([3])
    filters.categoryId = 2
    await flushPromises()
    expect(query.page.value).toBe(1)
    expect(fetcher.mock.calls.at(-1)?.[0]).toMatchObject({ page: 1, filters: { categoryId: 2 } })
    await query.setSize(20)
    expect(fetcher.mock.calls.at(-1)?.[0]).toMatchObject({ page: 1, size: 20 })
    expect(query.total.value).toBe(23)
    expect(query.totalPages.value).toBe(2)
    scope.stop()
  })

  it('删除最后一页后先获取真实总数，再回退有效末页', async () => {
    const scope = effectScope()
    let total = 21
    const fetcher = vi.fn(async ({ page, size }: PageQuery<Record<string, never>>) =>
      result(page, size, total),
    )
    const query = scope.run(() => usePagedQuery(fetcher, { filters: {}, immediate: false }))!
    await query.setPage(3)
    total = 20
    await query.refreshAfterDelete()
    expect(fetcher.mock.calls.map(([query]) => query.page)).toEqual([3, 3, 2])
    expect(query.page.value).toBe(2)
    expect(query.records.value).toEqual([2])
    scope.stop()
  })

  it.each(['page', 'size', 'filter', 'session'] as const)(
    '刷新结果已被hook认可后改变%s，旧删除总数不能回退当前页',
    async (change) => {
      const scope = effectScope()
      const filters = reactive({ keyword: 'original' })
      let deleting = false
      const fetcher = vi.fn(({ page, size, filters }: PageQuery<{ keyword: string }>) => {
        if (!deleting) return Promise.resolve(result(page, size, 23))
        if (page === 3 && size === 10 && filters.keyword === 'original')
          return Promise.resolve(result(3, 10, 10))
        return new Promise<PageResult<number>>(() => undefined)
      })
      const query = scope.run(() => usePagedQuery(fetcher, { filters, immediate: false }))!
      await query.setPage(3)
      deleting = true
      let changed = false
      const stop = watch(
        query.total,
        (total) => {
          if (total !== 10 || changed) return
          changed = true
          // 同步订阅在latest写入data时运行，早于refreshAfterDelete的await恢复。
          if (change === 'filter') filters.keyword = 'new-filter'
          if (change === 'size') void query.setSize(20)
          if (change === 'session') {
            session.token = 'another-account'
            session.generation += 1
          }
          if (change === 'session') query.page.value = 5
          else void query.setPage(5)
        },
        { flush: 'sync' },
      )
      const pending = query.refreshAfterDelete()
      await flushPromises()
      expect(changed).toBe(true)
      expect(query.page.value).toBe(5)
      await expect(pending).resolves.toBeUndefined()
      stop()
      scope.stop()
    },
  )

  it('筛选乱序结果不能覆盖，筛选快照不会被后续修改', async () => {
    const scope = effectScope()
    const filters = reactive({ keyword: 'first' })
    let resolve!: (value: PageResult<number>) => void
    const fetcher = vi.fn(({ filters }: PageQuery<{ keyword: string }>) =>
      filters.keyword === 'first'
        ? new Promise<PageResult<number>>((yes) => {
            resolve = yes
          })
        : Promise.resolve({ ...result(), records: [2] }),
    )
    const query = scope.run(() => usePagedQuery(fetcher, { filters }))!
    filters.keyword = 'second'
    await flushPromises()
    expect(fetcher.mock.calls[0]?.[0].filters.keyword).toBe('first')
    resolve({ ...result(), records: [1] })
    await flushPromises()
    expect(query.records.value).toEqual([2])
    scope.stop()
  })

  it('空库totalPages为0，非法分页和错误响应不静默夹取', async () => {
    const scope = effectScope()
    const fetcher = vi.fn(async () => result(1, 10, 0))
    const query = scope.run(() => usePagedQuery(fetcher, { filters: {} }))!
    await flushPromises()
    expect(query.totalPages.value).toBe(0)
    await expect(query.setPage(0)).rejects.toBeInstanceOf(RangeError)
    await expect(query.setSize(201)).rejects.toBeInstanceOf(RangeError)
    expect(fetcher).toHaveBeenCalledTimes(1)
    scope.stop()
    expect(() => usePagedQuery(fetcher, { filters: {}, size: 0 })).toThrow(RangeError)
  })

  it('服务端分页不符合契约时不使用返回的静态大数组', async () => {
    const scope = effectScope()
    const query = scope.run(() =>
      usePagedQuery(
        async () => ({ ...result(), records: Array.from({ length: 11 }, (_, n) => n) }),
        { filters: {} },
      ),
    )!
    await flushPromises()
    expect(query.records.value).toEqual([])
    expect(query.error.value).toBe('请求失败，请稍后重试。')
    scope.stop()
  })
})

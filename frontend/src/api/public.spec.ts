import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import {
  activityTiming,
  getActionCategories,
  getCatalog,
  getCourseCategories,
  getProvinces,
  getPublicDetail,
  getSlogans,
  resourceId,
} from './public'
import {
  makeAction,
  makeActivity,
  makeCourse,
  makeSlogan,
  makeStore,
  pageOf,
} from '../components/public/fixtures'
vi.mock('./http', async (importOriginal) => ({
  ...(await importOriginal<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))
beforeEach(() => vi.mocked(requestData).mockReset())
describe('公共API读取与投影', () => {
  it.each([
    ['stores', makeStore()],
    ['actions', makeAction()],
    ['courses', makeCourse()],
    ['activities', makeActivity()],
  ] as const)('匿名读取%s真实分页且不伪造图片/业务字段', async (kind, item) => {
    vi.mocked(requestData).mockResolvedValueOnce(pageOf([item], 2, 11))
    const signal = new AbortController().signal
    const result = await getCatalog(kind, { page: 2, size: 10, signal })
    expect(result.records).toEqual([item])
    expect(requestData).toHaveBeenCalledWith({
      method: 'GET',
      url: `/index/${kind}`,
      params: { page: 2, size: 10 },
      signal,
      sessionMode: 'public',
    })
  })
  it('仅发送当前资源声明的筛选参数，字面关键词保留由服务器处理', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(pageOf([]))
    await getCatalog('actions', {
      page: 1,
      size: 10,
      filters: {
        categoryId: 2,
        actionDifficulty: 1,
        keyword: '%_哑铃',
        storeType: 2,
        undefinedField: undefined,
      },
    })
    expect(requestData).toHaveBeenCalledWith(
      expect.objectContaining({
        params: { page: 1, size: 10, categoryId: 2, actionDifficulty: 1, keyword: '%_哑铃' },
      }),
    )
  })
  it.each([
    null,
    { records: [], total: 0, totalPages: 1, page: 1, size: 10 },
    { ...pageOf([makeStore()]), page: 2 },
    pageOf([{ ...makeStore(), storeId: '1' }]),
  ])('拒绝无效分页或资源形状', async (response) => {
    vi.mocked(requestData).mockResolvedValueOnce(response)
    await expect(getCatalog('stores', { page: 1, size: 10 })).rejects.toThrow()
  })
  it.each([
    ['stores', makeStore()],
    ['actions', makeAction()],
    ['courses', makeCourse()],
    ['activities', makeActivity()],
  ] as const)('详情%s要求实际目标一致并仅投影公开字段', async (kind, item) => {
    vi.mocked(requestData).mockResolvedValueOnce({ ...item, sensitiveExtra: 'not projected' })
    expect(await getPublicDetail(kind, 1)).toEqual(item)
    expect(requestData).toHaveBeenCalledWith(
      expect.objectContaining({ url: `/index/${kind}/1`, sessionMode: 'public' }),
    )
    vi.mocked(requestData).mockResolvedValueOnce({ ...item })
    await expect(getPublicDetail(kind, 2)).rejects.toThrow('详情响应与当前内容不一致')
  })
  it.each([0, -1, 1.1, Number.MAX_SAFE_INTEGER + 1])('非法详情ID%s不发网络请求', async (id) => {
    await expect(getPublicDetail('actions', id)).rejects.toThrow()
    expect(requestData).not.toHaveBeenCalled()
  })
  it('标语分页保留所有当前页记录，不退回旧数组结构', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(pageOf([makeSlogan()]))
    expect((await getSlogans({ page: 1, size: 10 })).records[0]?.sloganId).toBe(1)
  })
  it('省份和分类仅按小型数组读取', async () => {
    const province = { provinceId: 1, provinceName: '合成', centerLng: 121, centerLat: 31 }
    const action = { categoryId: 1, categoryName: '合成', categoryImageUrl: null }
    const course = {
      categoryId: 1,
      categoryName: '合成',
      categoryUrl: null,
      description: null,
      status: 1,
    }
    vi.mocked(requestData)
      .mockResolvedValueOnce([province])
      .mockResolvedValueOnce([action])
      .mockResolvedValueOnce([course])
    expect(await getProvinces()).toEqual([province])
    expect(await getActionCategories()).toEqual([action])
    expect(await getCourseCategories()).toEqual([course])
  })
  it.each([null, {}, [null]])('拒绝不完整分类响应', async (value) => {
    vi.mocked(requestData).mockResolvedValueOnce(value)
    await expect(getActionCategories()).rejects.toThrow()
  })
  it.each([
    ['1', 1],
    ['001', 1],
    ['0', null],
    ['-1', null],
    ['1.0', null],
    ['1e2', null],
    ['9007199254740992', null],
    [[], null],
  ])('资源路径仅接受可精确表示正整数%s', (value, expected) =>
    expect(resourceId(value)).toBe(expected),
  )
  it('活动到期说明不把文字状态转成报名成功', () => {
    expect(activityTiming(makeActivity(), '2026-11-29')).toBe('活动日期已过')
    expect(activityTiming({ eventDate: '2030-01-01', status: '已取消' }, '2026-11-29')).toBe(
      '活动信息展示',
    )
  })
})

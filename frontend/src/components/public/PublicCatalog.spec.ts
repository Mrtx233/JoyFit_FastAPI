import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import PublicCatalog from './PublicCatalog.vue'
import PublicDetail from './PublicDetail.vue'
import PublicHomeView from '../../views/public/PublicHomeView.vue'
import * as publicApi from '../../api/public'
import type * as PublicApi from '../../api/public'
import { makeAction, makeActivity, makeCourse, makeSlogan, makeStore, pageOf } from './fixtures'
const session = reactive({
  generation: 0,
  authenticated: false,
  phase: 'anonymous',
  user: null,
  permissions: [] as string[],
  capture: () => ({ generation: session.generation, token: null }),
  isCurrent: (snapshot: { generation: number }) => snapshot.generation === session.generation,
})
vi.mock('../../stores/session', () => ({ useSessionStore: () => session }))
vi.mock('../../api/public', async (importOriginal) => ({
  ...(await importOriginal<typeof PublicApi>()),
  getCatalog: vi.fn(),
  getPublicDetail: vi.fn(),
  getSlogans: vi.fn(),
  getProvinces: vi.fn(),
  getActionCategories: vi.fn(),
  getCourseCategories: vi.fn(),
}))
beforeEach(() => {
  vi.clearAllMocks()
  vi.stubEnv('VITE_AMAP_JS_KEY', '')
  session.generation = 0
  vi.mocked(publicApi.getCatalog).mockResolvedValue(pageOf([]))
  vi.mocked(publicApi.getSlogans).mockResolvedValue(pageOf([makeSlogan()]))
  vi.mocked(publicApi.getProvinces).mockResolvedValue([
    { provinceId: 1, provinceName: '合成省', centerLat: null, centerLng: null },
  ])
  vi.mocked(publicApi.getActionCategories).mockResolvedValue([
    { categoryId: 1, categoryName: '合成分类', categoryImageUrl: null },
  ])
  vi.mocked(publicApi.getCourseCategories).mockResolvedValue([
    { categoryId: 1, categoryName: '合成分类', categoryUrl: null, description: null, status: 1 },
  ])
})
async function routerAt(path = '/') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
      { path: '/stores/:storeId', component: { template: '<div />' } },
      { path: '/actions/:actionId', component: { template: '<div />' } },
      { path: '/courses/:courseId', component: { template: '<div />' } },
      { path: '/activities/:activityId', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  return router
}
describe('公共目录真实分页UI（HTTP Mock）', () => {
  it.each([
    ['stores', makeStore(), '合成门店1'],
    ['actions', makeAction(), '合成动作1'],
    ['courses', makeCourse(), '合成课程1'],
    ['activities', makeActivity(), '合成活动1'],
  ] as const)('%s展示当前页真实内容和详情链接', async (kind, item, title) => {
    vi.mocked(publicApi.getCatalog).mockResolvedValue(pageOf([item]))
    const wrapper = mount(PublicCatalog, {
      props: { kind },
      global: { plugins: [await routerAt()] },
    })
    await flushPromises()
    expect(wrapper.get(`a[href="/${kind}/1"]`).text()).toBe(title)
    expect(wrapper.findAll('[data-testid="public-card"]')).toHaveLength(1)
    if (kind === 'stores') {
      expect(wrapper.text()).toContain('休息中')
      expect(wrapper.text()).toContain('合成街道')
      expect(wrapper.text()).toContain('地图暂不可用')
    }
    if (kind === 'activities') {
      expect(wrapper.text()).toContain('已取消')
      expect(wrapper.text()).toContain('活动日期已过')
      expect(wrapper.findAll('button').some((button) => /报名|预约|支付/.test(button.text()))).toBe(
        false,
      )
    }
    wrapper.unmount()
  })
  it('筛选回到第一页并向服务端传递条件，关键词不把当前页当全量数据筛选', async () => {
    const wrapper = mount(PublicCatalog, {
      props: { kind: 'actions' },
      global: { plugins: [await routerAt()] },
    })
    await flushPromises()
    await wrapper.get('#actions-category').setValue(1)
    await flushPromises()
    await wrapper.get('#action-keyword').setValue('  哑铃  ')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(publicApi.getCatalog).toHaveBeenLastCalledWith(
      'actions',
      expect.objectContaining({
        page: 1,
        size: 10,
        filters: { categoryId: 1, actionDifficulty: undefined, keyword: '哑铃' },
      }),
    )
    expect(wrapper.text()).toContain('当前筛选暂无内容')
    wrapper.unmount()
  })
  it('公共数据在换号后重新读取，不能被旧会话清空后永久空白', async () => {
    vi.mocked(publicApi.getCatalog).mockResolvedValue(pageOf([makeAction()]))
    const wrapper = mount(PublicCatalog, {
      props: { kind: 'actions' },
      global: { plugins: [await routerAt()] },
    })
    await flushPromises()
    const before = vi.mocked(publicApi.getCatalog).mock.calls.length
    session.generation++
    await flushPromises()
    expect(vi.mocked(publicApi.getCatalog).mock.calls.length).toBeGreaterThan(before)
    expect(wrapper.text()).toContain('合成动作1')
    wrapper.unmount()
  })
  it('分类加载失败不隐藏列表，内容错误可重试', async () => {
    vi.mocked(publicApi.getActionCategories).mockRejectedValueOnce(new Error('unavailable'))
    vi.mocked(publicApi.getCatalog)
      .mockRejectedValueOnce(new Error('unavailable'))
      .mockResolvedValueOnce(pageOf([makeAction()]))
    const wrapper = mount(PublicCatalog, {
      props: { kind: 'actions' },
      global: { plugins: [await routerAt()] },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('筛选字典暂不可用')
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '重试')!
      .trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('合成动作1')
    wrapper.unmount()
  })
})
describe('公共详情与品牌首页', () => {
  it('详情展示纯文本动作与注意事项，收藏使用真实路由登录返回', async () => {
    vi.mocked(publicApi.getPublicDetail).mockResolvedValueOnce(makeAction())
    const wrapper = mount(PublicDetail, {
      props: { kind: 'actions' },
      global: { plugins: [await routerAt('/actions/1')] },
    })
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('合成动作1')
    expect(wrapper.text()).toContain('<script>仅文字</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.text()).toContain('安全训练')
    expect(wrapper.get('a[href="/login?redirect=/actions/1"]').text()).toBe('登录后收藏')
    wrapper.unmount()
  })
  it('非法详情编号不发请求，保持可重试错误与返回入口', async () => {
    const wrapper = mount(PublicDetail, {
      props: { kind: 'stores' },
      global: { plugins: [await routerAt('/stores/0')] },
    })
    await flushPromises()
    expect(publicApi.getPublicDetail).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('内容编号无效')
    expect(wrapper.find('a[href="/stores"]').exists()).toBe(true)
    wrapper.unmount()
  })
  it('首页保留品牌和六模块入口，标语来自后端分页', async () => {
    const wrapper = mount(PublicHomeView, { global: { plugins: [await routerAt()] } })
    await flushPromises()
    expect(wrapper.get('h1').text()).toContain('去练')
    for (const path of ['/stores', '/actions', '/courses', '/forum', '/activities'])
      expect(wrapper.find(`a[href="${path}"]`).exists()).toBe(true)
    expect(wrapper.text()).toContain('合成标语1')
    expect(publicApi.getSlogans).toHaveBeenCalledWith(
      expect.objectContaining({ page: 1, size: 10 }),
    )
    wrapper.unmount()
  })
})

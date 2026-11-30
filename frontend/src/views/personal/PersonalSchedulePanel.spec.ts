import { flushPromises, mount } from '@vue/test-utils'
import { nextTick, reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { StoreSchedule } from '../../api/schedule'
import PersonalSchedulePanel from './PersonalSchedulePanel.vue'

const mocks = vi.hoisted(() => ({ session: null as unknown, getMemberSchedules: vi.fn() }))
vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/schedule', () => ({ getMemberSchedules: mocks.getMemberSchedules }))

function schedule(date: string, name = '合成公开课程', id = 1): StoreSchedule {
  return {
    scheduleId: id,
    storeId: 2,
    courseId: id,
    courseName: name,
    coachId: 4,
    coachName: '合成教练',
    courseDate: date,
    startTime: `${date}T08:00:00+08:00`,
    endTime: `${date}T09:30:00+08:00`,
    durationMinutes: 90,
    classroomName: 'A教室',
    status: 1,
    createdAt: '2026-11-29T01:00:00Z',
    updatedAt: '2026-11-29T01:00:00Z',
  }
}

function result(records: StoreSchedule[], page = 1, total = records.length) {
  return { records, page, size: 20, total, totalPages: Math.ceil(total / 20) }
}

async function mountPanel(permissions = ['member:select'], roleId = 3) {
  const session = reactive({
    generation: 1,
    token: 'synthetic-session' as string | null,
    authenticated: true,
    permissions,
    user: { userId: 7, roleId },
    capture() {
      return { generation: this.generation, token: this.token }
    },
    isCurrent(snapshot: { generation: number; token: string | null }) {
      return this.generation === snapshot.generation && this.token === snapshot.token
    },
  })
  mocks.session = session
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>首页</p>' } },
      { path: '/courses/:id', component: { template: '<p>课程</p>' } },
    ],
  })
  await router.push('/')
  await router.isReady()
  const wrapper = mount(PersonalSchedulePanel, {
    global: { plugins: [router], stubs: { AppPagination: true } },
  })
  await flushPromises()
  return { session, wrapper }
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date('2026-12-31T15:59:59.900Z'))
  mocks.getMemberSchedules.mockReset().mockImplementation(async (query) => result([], query.page))
})
afterEach(() => vi.useRealTimers())

describe('真实个人课表面板的日期、权限与分页', () => {
  it.each([
    ['2026-11-30T15:59:59.900Z', '2026-11-30', '2026-12-01', '2026-12-07'],
    ['2026-12-31T15:59:59.900Z', '2026-12-31', '2027-01-01', '2027-01-07'],
  ])('上海午夜%s自动重新读取七天并将第二页归一', async (instant, oldDate, newDate, newEnd) => {
    vi.setSystemTime(new Date(instant))
    mocks.getMemberSchedules.mockImplementation(async (query) =>
      result([schedule(query.fromDate)], query.page, 21),
    )
    const { wrapper } = await mountPanel()
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    expect(mocks.getMemberSchedules).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2, fromDate: oldDate }),
    )
    await vi.advanceTimersByTimeAsync(200)
    await flushPromises()
    expect(mocks.getMemberSchedules).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 1, fromDate: newDate, toDate: newEnd }),
    )
    expect(wrapper.getComponent({ name: 'AppPagination' }).props('page')).toBe(1)
    const dates = wrapper.findAll('.day-card h3 small').map((entry) => entry.text())
    expect(dates).toHaveLength(7)
    expect(dates[0]).toBe(newDate)
    expect(dates[6]).toBe(newEnd)
    expect(dates).not.toContain(oldDate)
    wrapper.unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('挂起标签恢复焦点时使用新的上海日期读取，跨多日不依赖旧计时器', async () => {
    const { wrapper } = await mountPanel()
    vi.setSystemTime(new Date('2027-01-03T01:00:00Z'))
    window.dispatchEvent(new Event('focus'))
    await flushPromises()
    expect(mocks.getMemberSchedules).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 1, fromDate: '2027-01-03', toDate: '2027-01-09' }),
    )
    expect(wrapper.text()).toContain('2027-01-03')
    wrapper.unmount()
  })

  it.each([3, 4])('角色%d无member:select时不读取，上海午夜也不发请求', async (roleId) => {
    const { wrapper } = await mountPanel(['profile:all'], roleId)
    expect(wrapper.text()).toContain('当前身份没有读取门店课表的权限')
    expect(mocks.getMemberSchedules).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(200)
    await flushPromises()
    expect(mocks.getMemberSchedules).not.toHaveBeenCalled()
    expect(wrapper.findComponent({ name: 'AppPagination' }).exists()).toBe(false)
    wrapper.unmount()
  })

  it('读权限撤销立即隐藏已有课表，恢复时重新读取而不暴露旧记录', async () => {
    mocks.getMemberSchedules.mockResolvedValueOnce(result([schedule('2026-12-31', '撤权前课程')]))
    const { wrapper, session } = await mountPanel()
    expect(wrapper.text()).toContain('撤权前课程')
    session.permissions = []
    await nextTick()
    await flushPromises()
    expect(wrapper.text()).not.toContain('撤权前课程')
    expect(wrapper.text()).toContain('没有读取门店课表的权限')
    expect(mocks.getMemberSchedules).toHaveBeenCalledTimes(1)
    session.permissions = ['member:select']
    await flushPromises()
    expect(mocks.getMemberSchedules).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).not.toContain('撤权前课程')
    expect(wrapper.text()).toContain('本周暂无已发布课表')
    wrapper.unmount()
  })

  it('在途课表撤权会中止请求并丢弃无视abort的晚到响应', async () => {
    let finish!: (value: ReturnType<typeof result>) => void
    mocks.getMemberSchedules.mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve
      }),
    )
    const { wrapper, session } = await mountPanel()
    const signal = mocks.getMemberSchedules.mock.calls[0]![0].signal as AbortSignal
    session.permissions = []
    await nextTick()
    expect(signal.aborted).toBe(true)
    finish(result([schedule('2026-12-31', '已撤权的晚到课程')]))
    await flushPromises()
    expect(wrapper.text()).not.toContain('已撤权的晚到课程')
    expect(wrapper.text()).toContain('没有读取门店课表的权限')
    expect(mocks.getMemberSchedules).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('会话换代后只接受新请求，旧账号晚到课表不能覆盖新账号', async () => {
    let finish!: (value: ReturnType<typeof result>) => void
    mocks.getMemberSchedules
      .mockReturnValueOnce(
        new Promise((resolve) => {
          finish = resolve
        }),
      )
      .mockResolvedValueOnce(result([schedule('2026-12-31', '新账号门店课程', 2)]))
    const { wrapper, session } = await mountPanel()
    const oldSignal = mocks.getMemberSchedules.mock.calls[0]![0].signal as AbortSignal
    session.generation += 1
    session.token = 'synthetic-other-session'
    session.user = { userId: 9, roleId: 4 }
    await flushPromises()
    expect(oldSignal.aborted).toBe(true)
    expect(wrapper.text()).toContain('新账号门店课程')
    finish(result([schedule('2026-12-31', '旧账号晚到课程')]))
    await flushPromises()
    expect(wrapper.text()).not.toContain('旧账号晚到课程')
    expect(wrapper.text()).toContain('新账号门店课程')
    wrapper.unmount()
  })

  it('服务端分页中当天无记录只说明当前页，不将另一页课程误报为当天无课', async () => {
    mocks.getMemberSchedules.mockImplementation(async (query) =>
      result(
        [schedule(query.page === 1 ? '2026-12-31' : '2027-01-01', `第${query.page}页课程`)],
        query.page,
        21,
      ),
    )
    const { wrapper } = await mountPanel()
    expect(wrapper.findAll('.day-card')).toHaveLength(7)
    const firstPageJanuary = wrapper
      .findAll('.day-card')
      .find((day) => day.text().includes('2027-01-01'))!
    expect(firstPageJanuary.text()).toContain('当前页没有当天课程')
    expect(wrapper.text()).not.toContain('本周暂无已发布课表')
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    const secondPageJanuary = wrapper
      .findAll('.day-card')
      .find((day) => day.text().includes('2027-01-01'))!
    expect(secondPageJanuary.text()).toContain('第2页课程')
    expect(secondPageJanuary.text()).not.toContain('当前页没有当天课程')
    expect(wrapper.text()).not.toContain('当天无课')
    expect(wrapper.text()).not.toContain('本周暂无已发布课表')
    wrapper.unmount()
  })

  it('capture同步收敛撤权后即使旧分页参数仍完整也不发起读取', async () => {
    mocks.getMemberSchedules.mockResolvedValueOnce(result([schedule('2026-12-31')], 1, 21))
    const { wrapper, session } = await mountPanel()
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.permissions = []
      return { generation: session.generation, token: session.token }
    })
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    expect(mocks.getMemberSchedules).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('没有读取门店课表的权限')
    wrapper.unmount()
  })
})

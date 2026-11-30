import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ScheduleChoicePicker from './ScheduleChoicePicker.vue'

const mocks = vi.hoisted(() => ({ session: null as unknown, courses: vi.fn(), people: vi.fn() }))
vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/public', () => ({ getCatalog: mocks.courses }))
vi.mock('../../api/manager', () => ({ getManagerPeople: mocks.people }))
const wrappers: ReturnType<typeof mount>[] = []
const course = { courseId: 3, courseName: '合成课程', durationMinutes: 90 }
const coach = { userId: 6, realName: '合成教练', username: 'synthetic-coach' }
const result = <T>(records: T[], page = 1, size = 10, total = records.length) => ({
  records,
  page,
  size,
  total,
  totalPages: Math.ceil(total / size),
})
async function picker(kind: 'courses' | 'coaches' = 'courses', permissions = ['manager:select']) {
  const session = reactive({
    authenticated: true,
    generation: 1,
    token: 'synthetic-token',
    user: { userId: 2, roleId: 2 },
    permissions: [...permissions],
    capture() {
      return { generation: this.generation, token: this.token }
    },
    isCurrent(snapshot: { generation: number; token: string | null }) {
      return snapshot.generation === this.generation && snapshot.token === this.token
    },
  })
  mocks.session = session
  const wrapper = mount(ScheduleChoicePicker, {
    props: { kind, formKey: 1, disabled: false },
    global: { stubs: { AppPagination: true } },
  })
  wrappers.push(wrapper)
  await flushPromises()
  return { wrapper, session }
}
async function open(wrapper: Awaited<ReturnType<typeof picker>>['wrapper']) {
  ;(wrapper.get('details').element as HTMLDetailsElement).open = true
  await wrapper.get('details').trigger('toggle')
  await flushPromises()
}
beforeEach(() => {
  mocks.courses
    .mockReset()
    .mockImplementation(async (_kind, query) => result([course], query.page, query.size))
  mocks.people
    .mockReset()
    .mockImplementation(async (query) => result([coach], query.page, query.size))
})
afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount())
  vi.restoreAllMocks()
})

describe('排课分页资源选择器', () => {
  it('展开才读取公开课程，按服务端页数继续选择且显示有效时长', async () => {
    mocks.courses.mockImplementation(async (_kind, query) =>
      result([course], query.page, query.size, 11),
    )
    const { wrapper } = await picker()
    expect(mocks.courses).not.toHaveBeenCalled()
    await open(wrapper)
    expect(mocks.courses).toHaveBeenCalledWith(
      'courses',
      expect.objectContaining({ page: 1, size: 10 }),
    )
    expect(wrapper.text()).toContain('90分钟')
    wrapper.findComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    expect(mocks.courses).toHaveBeenLastCalledWith(
      'courses',
      expect.objectContaining({ page: 2, size: 10 }),
    )
    await wrapper.get('li button').trigger('click')
    expect(wrapper.emitted('select')).toEqual([[3]])
  })
  it('教练只读取本店启用COACH分页，不能借其他角色的同名码读取', async () => {
    const { wrapper, session } = await picker('coaches')
    await open(wrapper)
    expect(mocks.people).toHaveBeenCalledWith(
      expect.objectContaining({ roleId: 4, status: '1', page: 1, size: 10 }),
    )
    mocks.people.mockClear()
    session.user.roleId = 1
    await flushPromises()
    expect(mocks.people).not.toHaveBeenCalled()
    expect(wrapper.find('li button').exists()).toBe(false)
  })
  it('无读取码的新增排课仍可选择公开课程，教练列表没有请求', async () => {
    const first = await picker('courses', [])
    await open(first.wrapper)
    expect(mocks.courses).toHaveBeenCalledOnce()
    first.wrapper.unmount()
    const second = await picker('coaches', [])
    await open(second.wrapper)
    expect(mocks.people).not.toHaveBeenCalled()
    expect(second.wrapper.text()).toContain('需要人员读取权限')
  })
  it('换表单代次取消旧请求、回第一页并只接受新表单结果', async () => {
    let finish!: (value: ReturnType<typeof result<typeof course>>) => void
    const { wrapper } = await picker()
    await open(wrapper)
    mocks.courses.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    wrapper.findComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    const oldSignal = mocks.courses.mock.calls[1]![1].signal as AbortSignal
    mocks.courses.mockResolvedValueOnce(
      result([{ ...course, courseId: 4, courseName: '新表单课程' }]),
    )
    await wrapper.setProps({ formKey: 2 })
    expect(oldSignal.aborted).toBe(true)
    await flushPromises()
    finish(result([{ ...course, courseName: '旧表单晚到课程' }], 2))
    await flushPromises()
    expect(wrapper.text()).toContain('新表单课程')
    expect(wrapper.text()).not.toContain('旧表单晚到课程')
    expect(mocks.courses).toHaveBeenLastCalledWith('courses', expect.objectContaining({ page: 1 }))
  })
  it('旧分页DOM按钮不能选入新表单，即使两页恰有同编号', async () => {
    const { wrapper } = await picker()
    await open(wrapper)
    const oldButton = wrapper.get('li button')
    await wrapper.setProps({ formKey: 2 })
    await flushPromises()
    await oldButton.trigger('click')
    expect(wrapper.emitted('select')).toBeUndefined()
    await wrapper.get('li button').trigger('click')
    expect(wrapper.emitted('select')).toEqual([[3]])
  })
  it('capture同步换号不接受旧选择，换代后重新读取本店资源', async () => {
    const { wrapper, session } = await picker('coaches')
    await open(wrapper)
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.generation++
      session.user.userId = 22
      session.token = 'new-synthetic-token'
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('li button').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('select')).toBeUndefined()
    expect(mocks.people).toHaveBeenCalledTimes(2)
  })
  it('读取期间撤权或禁用取消请求并隐藏结果，晚到不再可选', async () => {
    let finish!: (value: ReturnType<typeof result<typeof coach>>) => void
    mocks.people.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper, session } = await picker('coaches')
    await open(wrapper)
    const signal = mocks.people.mock.calls[0]![0].signal as AbortSignal
    session.permissions = []
    await flushPromises()
    expect(signal.aborted).toBe(true)
    finish(result([coach]))
    await flushPromises()
    expect(wrapper.find('li button').exists()).toBe(false)
    expect(wrapper.emitted('select')).toBeUndefined()
    await wrapper.setProps({ disabled: true })
    session.permissions = ['manager:select']
    await flushPromises()
    expect(mocks.people).toHaveBeenCalledOnce()
  })
})

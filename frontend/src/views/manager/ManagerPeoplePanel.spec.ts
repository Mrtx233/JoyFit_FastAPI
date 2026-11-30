import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ManagerPeoplePanel from './ManagerPeoplePanel.vue'
import { ApiError } from '../../api/http'
import type { StorePerson } from '../../api/manager'

const mocks = vi.hoisted(() => ({
  session: null as unknown,
  list: vi.fn(),
  counts: vi.fn(),
  update: vi.fn(),
}))
vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/manager', () => ({
  getManagerPeople: mocks.list,
  getManagerPeopleCounts: mocks.counts,
  updateManagerMembership: mocks.update,
}))
const member: StorePerson = {
  userId: 3,
  roleId: 3,
  username: 'synthetic_member',
  realName: '合成会员',
  phone: null,
  status: 1,
  level: 2,
  avatarUrl: null,
  joinTime: '2026-11-01T01:02:03+08:00',
  expireDate: '2027-11-01',
}
const coach: StorePerson = {
  ...member,
  userId: 4,
  roleId: 4,
  username: 'synthetic_coach',
  realName: '合成教练',
}
const all = ['manager:select', 'manager:membership:update']
const wrappers: ReturnType<typeof mount>[] = []
function result(records = [member, coach], page = 1, size = 10, total = records.length) {
  return { records, page, size, total, totalPages: Math.ceil(total / size) }
}
async function panel(permissions = all) {
  const session = reactive({
    generation: 1,
    token: 'synthetic-token',
    authenticated: true,
    user: { userId: 2, roleId: 2 },
    permissions: [...permissions],
    capture() {
      return { generation: this.generation, token: this.token }
    },
    isCurrent(snapshot: { generation: number; token: string }) {
      return snapshot.generation === this.generation && snapshot.token === this.token
    },
  })
  mocks.session = session
  const wrapper = mount(ManagerPeoplePanel, { global: { stubs: { AppPagination: true } } })
  wrappers.push(wrapper)
  await flushPromises()
  return { wrapper, session }
}
async function edit(wrapper: Awaited<ReturnType<typeof panel>>['wrapper']) {
  await wrapper.get('[aria-label="维护会员期限合成会员"]').trigger('click')
}
beforeEach(() => {
  mocks.list
    .mockReset()
    .mockImplementation(async (query) =>
      result(
        query.roleId === 4 ? [coach] : query.roleId === 3 ? [member] : [member, coach],
        query.page,
        query.size,
      ),
    )
  mocks.counts.mockReset().mockResolvedValue({ total: 2, members: 1, coaches: 1 })
  mocks.update.mockReset().mockImplementation(async (userId, input) => ({ userId, ...input }))
})
afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount())
  vi.restoreAllMocks()
})
describe('店长人员与会员期限面板', () => {
  it('默认本店启用人员、按角色过滤不改变计数口径，翻页交服务端', async () => {
    const { wrapper } = await panel()
    expect(mocks.list).toHaveBeenCalledWith(
      expect.objectContaining({ page: 1, size: 10, status: '1', roleId: undefined }),
    )
    expect(mocks.counts).toHaveBeenCalledWith('1', expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="manager-people-counts"]').text()).toContain(
      '同状态全部人员 2',
    )
    await wrapper.get('#manager-people-role').setValue('4')
    await flushPromises()
    expect(mocks.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 1, roleId: 4, status: '1' }),
    )
    expect(mocks.counts).toHaveBeenCalledTimes(1)
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    expect(mocks.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2, roleId: 4, status: '1' }),
    )
    await wrapper.get('#manager-people-status').setValue('all')
    await flushPromises()
    expect(mocks.list).toHaveBeenLastCalledWith(expect.objectContaining({ page: 1, status: 'all' }))
    expect(mocks.counts).toHaveBeenLastCalledWith('all', expect.any(AbortSignal))
  })
  it('教练没有会员期限按钮；会员等级和他人凭据保持只读', async () => {
    const { wrapper } = await panel()
    expect(wrapper.get('[data-testid="manager-person-4"]').find('button').exists()).toBe(false)
    await edit(wrapper)
    const form = wrapper.get('[data-testid="manager-membership-form"]')
    expect(form.find('input[autocomplete="tel"],input[type="password"],select').exists()).toBe(
      false,
    )
    expect((wrapper.get('#manager-membership-target').element as HTMLInputElement).readOnly).toBe(
      true,
    )
    expect((wrapper.get('#manager-membership-join').element as HTMLInputElement).value).toBe(
      '2026-11-01T01:02:03',
    )
  })
  it('两个期限键一起提交上海偏移；明确清空发送null不自动收费', async () => {
    const { wrapper } = await panel()
    await edit(wrapper)
    await wrapper.get('#manager-membership-expire').setValue('2028-01-02')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      3,
      { joinTime: '2026-11-01T01:02:03+08:00', expireDate: '2028-01-02' },
      expect.any(AbortSignal),
    )
    expect(wrapper.text()).toContain('不涉及收费')
    await edit(wrapper)
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '清空开卡及到期日期')!
      .trigger('click')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenLastCalledWith(
      3,
      { joinTime: null, expireDate: null },
      expect.any(AbortSignal),
    )
  })
  it('到期早于开卡先在表单阻止，不发送非法期限', async () => {
    const { wrapper } = await panel()
    await edit(wrapper)
    await wrapper.get('#manager-membership-expire').setValue('2026-10-31')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('到期日期不得早于开卡日期')
  })
  it('独立期限写码无需人员读取；已知编号只提交两个允许字段', async () => {
    const { wrapper } = await panel(['manager:membership:update'])
    expect(mocks.list).not.toHaveBeenCalled()
    expect(mocks.counts).not.toHaveBeenCalled()
    await wrapper.get('#manager-membership-target').setValue('77')
    await wrapper.get('#manager-membership-expire').setValue('2028-01-02')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      77,
      { joinTime: null, expireDate: '2028-01-02' },
      expect.any(AbortSignal),
    )
    expect(mocks.list).not.toHaveBeenCalled()
  })
  it('无写码不出现期限编辑器，读取码不隐含修改权限', async () => {
    const { wrapper } = await panel(['manager:select'])
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.find('[aria-label="维护会员期限合成会员"]').exists()).toBe(false)
    expect(mocks.update).not.toHaveBeenCalled()
  })
  it('读取失败仍可显式选择已知编号维护；403保持登录且没有假成功', async () => {
    mocks.list.mockRejectedValueOnce(new ApiError(503, '人员读取暂不可用'))
    mocks.update.mockRejectedValueOnce(new ApiError(403, '目标非本店会员'))
    const { wrapper, session } = await panel()
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '按已确认会员编号维护期限')!
      .trigger('click')
    await wrapper.get('#manager-membership-target').setValue('77')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('目标非本店会员')
    expect(wrapper.text()).not.toContain('会员期限已保存')
    expect(session.token).toBe('synthetic-token')
  })
  it('人员/计数乱序晚到不覆盖最新状态筛选', async () => {
    let listFinish!: (value: ReturnType<typeof result>) => void
    let countsFinish!: (value: { total: number; members: number; coaches: number }) => void
    mocks.list.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          listFinish = resolve
        }),
    )
    mocks.counts.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          countsFinish = resolve
        }),
    )
    const { wrapper } = await panel()
    mocks.list.mockResolvedValueOnce(result([{ ...member, status: 0, realName: '当前停用会员' }]))
    mocks.counts.mockResolvedValueOnce({ total: 1, members: 1, coaches: 0 })
    await wrapper.get('#manager-people-status').setValue('0')
    await flushPromises()
    listFinish(result([{ ...member, realName: '晚到旧状态会员' }]))
    countsFinish({ total: 99, members: 98, coaches: 1 })
    await flushPromises()
    expect(wrapper.text()).toContain('当前停用会员')
    expect(wrapper.text()).not.toContain('晚到旧状态会员')
    expect(wrapper.get('[data-testid="manager-people-counts"]').text()).toContain(
      '同状态全部人员 1',
    )
  })
  it('capture同步换号或异步门前撤权不发送旧会员目标', async () => {
    const { wrapper, session } = await panel()
    await edit(wrapper)
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.generation++
      session.user.userId = 22
      session.token = 'new-synthetic-token'
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    await edit(wrapper)
    const pending = wrapper.get('form').trigger('submit')
    session.permissions = ['manager:select']
    await pending
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.find('form').exists()).toBe(false)
  })
  it('重复提交只发一次，切换分页中止旧写入并隔离晚到刷新', async () => {
    let finish!: (value: {
      userId: number
      joinTime: string | null
      expireDate: string | null
    }) => void
    mocks.update.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper } = await panel()
    await edit(wrapper)
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    await wrapper.get('form').trigger('submit')
    expect(mocks.update).toHaveBeenCalledTimes(1)
    const signal = mocks.update.mock.calls[0]![2] as AbortSignal
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    expect(signal.aborted).toBe(true)
    finish({ userId: 3, joinTime: null, expireDate: null })
    await flushPromises()
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('会员期限已保存')
    expect(mocks.list.mock.calls.map(([query]) => query.page)).toEqual([1, 2])
  })
  it('撤销读取立即清除已读人员，保留独立写码但不带入旧编辑目标', async () => {
    const { wrapper, session } = await panel()
    await edit(wrapper)
    session.permissions = ['manager:membership:update']
    await flushPromises()
    expect(wrapper.text()).not.toContain('合成会员')
    expect(wrapper.text()).not.toContain('合成教练')
    expect((wrapper.get('#manager-membership-target').element as HTMLInputElement).value).toBe('')
  })
})

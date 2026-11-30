import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/http'
import ManagerSchedulePanel from './ManagerSchedulePanel.vue'
import type { StoreSchedule } from '../../api/schedule'
const mocks = vi.hoisted(() => ({
  session: null as unknown,
  page: vi.fn(),
  detail: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  remove: vi.fn(),
}))
vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/managerSchedule', () => ({
  getManagerSchedules: mocks.page,
  getManagerSchedule: mocks.detail,
  createManagerSchedule: mocks.create,
  updateManagerSchedule: mocks.update,
  deleteManagerSchedule: mocks.remove,
}))
const row: StoreSchedule = {
  scheduleId: 9,
  storeId: 1,
  courseId: 3,
  courseName: '合成排课',
  coachId: 6,
  coachName: '合成教练',
  courseDate: '2026-12-02',
  startTime: '2026-12-02T08:00:00+08:00',
  endTime: '2026-12-02T09:30:00+08:00',
  durationMinutes: 90,
  classroomName: 'A教室',
  status: 1,
  createdAt: '2026-11-30T01:00:00Z',
  updatedAt: '2026-11-30T01:00:00Z',
}
const all = [
  'manager:select',
  'manager:schedule:create',
  'manager:schedule:update',
  'manager:schedule:delete',
]
const wrappers: ReturnType<typeof mount>[] = []
function result(records = [row], page = 1, size = 20, total = records.length) {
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
    isCurrent(snapshot: { generation: number; token: string | null }) {
      return snapshot.generation === this.generation && snapshot.token === this.token
    },
  })
  mocks.session = session
  const wrapper = mount(ManagerSchedulePanel, {
    global: { stubs: { AppPagination: true, ScheduleChoicePicker: true } },
  })
  wrappers.push(wrapper)
  await flushPromises()
  return { wrapper, session }
}
async function fill(wrapper: Awaited<ReturnType<typeof panel>>['wrapper']) {
  await wrapper.get('.schedule-heading button').trigger('click')
  await wrapper.get('.schedule-editor input[inputmode="numeric"]').setValue('3')
  await wrapper.get('.schedule-editor input[type="date"]').setValue('2026-12-03')
}
function knownControl(wrapper: Awaited<ReturnType<typeof panel>>['wrapper'], label: string) {
  const field = wrapper.findAll('.known-patch-form label').find((item) => {
    const content = item.element.cloneNode(true) as HTMLElement
    content.querySelectorAll('input, select').forEach((control) => control.remove())
    return content.textContent?.trim() === label
  })
  if (!field) throw new Error(`Missing known schedule control: ${label}`)
  return field.get('input, select')
}
async function fillKnown(wrapper: Awaited<ReturnType<typeof panel>>['wrapper']) {
  await wrapper.get('.known-schedule > label input').setValue('9')
  await knownControl(wrapper, '修改课程').setValue(true)
  await knownControl(wrapper, '指定课程编号').setValue('3')
}
beforeEach(() => {
  mocks.page.mockReset().mockImplementation(async (query) => result([row], query.page, query.size))
  mocks.detail.mockReset().mockResolvedValue(row)
  mocks.create.mockReset().mockResolvedValue({ ...row, scheduleId: 10 })
  mocks.update.mockReset().mockImplementation(async (_id, patch) => ({ ...row, ...patch }))
  mocks.remove.mockReset().mockResolvedValue(null)
})
afterEach(() => {
  wrappers.splice(0).forEach((w) => w.unmount())
  vi.restoreAllMocks()
})
describe('店长本店排课面板', () => {
  it('读取本店窗口并显示真实有效时长，不暴露可编辑结束时间', async () => {
    const { wrapper } = await panel()
    expect(mocks.page).toHaveBeenCalledOnce()
    expect(mocks.page).toHaveBeenCalledWith(
      expect.objectContaining({ page: 1, size: 20, status: 'all' }),
    )
    expect(wrapper.text()).toContain('90分钟')
    expect(wrapper.get('[data-testid="schedule-row-9"]').text()).toContain('08:00—09:30')
    expect(wrapper.find('input[name="endTime"]').exists()).toBe(false)
  })
  it('跨午夜排课在列表及只读详情显示上海结束日期', async () => {
    const overnight = {
      ...row,
      startTime: '2026-12-02T20:00:00+08:00',
      endTime: '2026-12-03T01:00:00+08:00',
      durationMinutes: 300,
    }
    mocks.page.mockImplementation(async (query) => result([overnight], query.page, query.size))
    mocks.detail.mockResolvedValue(overnight)
    const { wrapper } = await panel()
    expect(wrapper.get('[data-testid="schedule-row-9"]').text()).toContain('20:00—2026-12-03 01:00')
    await wrapper.get('[aria-label="编辑排课9"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('.schedule-editor .page-state').text()).toContain('2026-12-03 01:00（只读）')
  })
  it('查询最多31天，非法窗口不发新请求，合法状态/窗口交服务端分页', async () => {
    const { wrapper } = await panel()
    const inputs = wrapper.findAll('.schedule-filters input')
    await inputs[0]!.setValue('2026-12-01')
    await inputs[1]!.setValue('2027-01-01')
    await wrapper.get('.schedule-filters').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('1至31天')
    expect(mocks.page).toHaveBeenCalledTimes(1)
    await inputs[1]!.setValue('2026-12-31')
    await wrapper.get('.schedule-filters select').setValue('0')
    await wrapper.get('.schedule-filters').trigger('submit')
    await flushPromises()
    expect(mocks.page).toHaveBeenLastCalledWith(
      expect.objectContaining({
        fromDate: '2026-12-01',
        toDate: '2026-12-31',
        status: '0',
        page: 1,
      }),
    )
  })
  it('无读取码但有新增码仍可真实创建，只发合法上海时段和白名单', async () => {
    const { wrapper } = await panel(['manager:schedule:create'])
    expect(mocks.page).not.toHaveBeenCalled()
    await fill(wrapper)
    expect(
      wrapper
        .findAll('.schedule-editor select')[0]!
        .findAll('option')
        .map((o) => o.attributes('value')),
    ).toEqual(['08:00', '10:00', '14:00', '16:00', '20:00'])
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith(
      {
        courseId: 3,
        coachId: null,
        courseDate: '2026-12-03',
        startTime: '2026-12-03T08:00:00+08:00',
        classroomName: null,
        status: 1,
      },
      expect.any(AbortSignal),
    )
    expect(wrapper.text()).toContain('排课已创建。')
    expect(mocks.page).not.toHaveBeenCalled()
  })
  it('编辑先读取可信详情，PATCH仅提交变化并保留教练/教室null', async () => {
    const { wrapper } = await panel()
    await wrapper.get('[aria-label="编辑排课9"]').trigger('click')
    await flushPromises()
    expect(mocks.detail).toHaveBeenCalledWith(9, expect.any(AbortSignal))
    const numeric = wrapper.findAll('.schedule-editor input[inputmode="numeric"]')
    await numeric[1]!.setValue('')
    await wrapper.get('[data-testid="schedule-classroom"]').setValue('')
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      9,
      { coachId: null, classroomName: null },
      expect.any(AbortSignal),
    )
    expect(wrapper.text()).toContain('排课已保存。')
  })
  it('409冲突保留编辑内容，不伪成功也不自动重放POST', async () => {
    mocks.create.mockRejectedValueOnce(new ApiError(409, '课程或教室区间冲突'))
    const { wrapper } = await panel()
    await fill(wrapper)
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('课程或教室区间冲突')
    expect(wrapper.text()).not.toContain('排课已创建。')
    expect(wrapper.find('.schedule-editor').exists()).toBe(true)
    expect(mocks.create).toHaveBeenCalledTimes(1)
  })
  it('服务端403显示原失败并保留登录和编辑内容', async () => {
    mocks.create.mockRejectedValueOnce(new ApiError(403, '没有本店排课新增权限'))
    const { wrapper, session } = await panel()
    await fill(wrapper)
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('没有本店排课新增权限')
    expect(wrapper.find('.schedule-editor').exists()).toBe(true)
    expect(session.authenticated).toBe(true)
    expect(session.token).toBe('synthetic-token')
    expect(session.generation).toBe(1)
    expect(mocks.create).toHaveBeenCalledOnce()
  })
  it('取消/恢复是明确状态PATCH，删除需确认且无预约逻辑', async () => {
    const { wrapper } = await panel()
    await wrapper.get('[aria-label="取消排课9"]').trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(9, { status: 0 }, expect.any(AbortSignal))
    await wrapper.get('[aria-label="删除排课9"]').trigger('click')
    expect(mocks.remove).not.toHaveBeenCalled()
    await wrapper.get('[aria-label="确认删除排课9"]').trigger('click')
    await flushPromises()
    expect(mocks.remove).toHaveBeenCalledWith(9, expect.any(AbortSignal))
    expect(wrapper.text()).toContain('排课已删除。')
  })
  it('只读权限不呈现写按钮；只有更新码可用已知编号操作且不读取', async () => {
    const first = await panel(['manager:select'])
    expect(first.wrapper.find('.schedule-heading button').exists()).toBe(false)
    expect(first.wrapper.find('[aria-label="编辑排课9"]').exists()).toBe(false)
    first.wrapper.unmount()
    mocks.page.mockClear()
    const { wrapper } = await panel(['manager:schedule:update'])
    expect(mocks.page).not.toHaveBeenCalled()
    await wrapper.get('.known-schedule input').setValue('9')
    await wrapper.findAll('.known-schedule button')[0]!.trigger('click')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(9, { status: 0 }, expect.any(AbortSignal))
  })
  it('capture同步换号不会把旧排课表单发给新账号', async () => {
    const { wrapper, session } = await panel()
    await fill(wrapper)
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.generation++
      session.user.userId = 22
      session.token = 'new-synthetic-token'
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(mocks.create).not.toHaveBeenCalled()
  })
  it('validate之后撤销新增权限不发送；403保持原登录', async () => {
    const { wrapper, session } = await panel()
    await fill(wrapper)
    let captures = 0
    vi.spyOn(session, 'capture').mockImplementation(() => {
      if (++captures === 3) session.permissions = ['manager:select']
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(mocks.create).not.toHaveBeenCalled()
    expect(session.authenticated).toBe(true)
    expect(session.token).toBe('synthetic-token')
  })
  it('重复提交只发一次，离开编辑后隔离晚到成功', async () => {
    let finish!: (value: StoreSchedule) => void
    mocks.create.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper } = await panel()
    await fill(wrapper)
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    await wrapper.get('.schedule-editor').trigger('submit')
    expect(mocks.create).toHaveBeenCalledTimes(1)
    await wrapper.get('.schedule-editor button[type="button"]').trigger('click')
    finish({ ...row, scheduleId: 10 })
    await flushPromises()
    expect(wrapper.text()).not.toContain('排课已创建。')
    expect(mocks.page).toHaveBeenCalledTimes(1)
  })
  it('详情在途换代不会填入新账号的编辑器，撤权隐藏已有列表', async () => {
    let finish!: (value: StoreSchedule) => void
    mocks.detail.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper, session } = await panel()
    await wrapper.get('[aria-label="编辑排课9"]').trigger('click')
    session.generation++
    session.user.userId = 22
    session.permissions = []
    finish(row)
    await flushPromises()
    expect(wrapper.find('.schedule-editor').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('合成排课')
    expect(mocks.create).not.toHaveBeenCalled()
  })
  it('翻页立即关闭旧编辑器和删除确认，旧确认事件不发送DELETE', async () => {
    const { wrapper } = await panel()
    await wrapper.get('[aria-label="编辑排课9"]').trigger('click')
    await flushPromises()
    await wrapper.get('[aria-label="删除排课9"]').trigger('click')
    const oldConfirm = wrapper.get('[aria-label="确认删除排课9"]')
    wrapper.findComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await oldConfirm.trigger('click')
    await flushPromises()
    expect(wrapper.find('.schedule-editor').exists()).toBe(false)
    expect(wrapper.find('[role="alertdialog"]').exists()).toBe(false)
    expect(mocks.remove).not.toHaveBeenCalled()
    expect(mocks.page).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }))
  })
  it('应用新的筛选窗口关闭旧表单，阻止晚到POST为新窗口刷新', async () => {
    let finish!: (value: StoreSchedule) => void
    mocks.create.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper } = await panel()
    await fill(wrapper)
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    await wrapper.findAll('.schedule-filters input')[0]!.setValue('2026-12-01')
    await wrapper.findAll('.schedule-filters input')[1]!.setValue('2026-12-04')
    await wrapper.get('.schedule-filters').trigger('submit')
    await flushPromises()
    const requests = mocks.page.mock.calls.length
    finish({ ...row, scheduleId: 10 })
    await flushPromises()
    expect(wrapper.find('.schedule-editor').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('排课已创建。')
    expect(mocks.page).toHaveBeenCalledTimes(requests)
  })
  it('换代后旧行点击不能编辑、取消或打开删除确认', async () => {
    const { wrapper, session } = await panel()
    const oldEdit = wrapper.get('[aria-label="编辑排课9"]')
    const oldCancel = wrapper.get('[aria-label="取消排课9"]')
    const oldDelete = wrapper.get('[aria-label="删除排课9"]')
    session.generation++
    session.user.userId = 22
    session.token = 'new-synthetic-token'
    oldEdit.element.dispatchEvent(new MouseEvent('click'))
    oldCancel.element.dispatchEvent(new MouseEvent('click'))
    oldDelete.element.dispatchEvent(new MouseEvent('click'))
    await flushPromises()
    expect(mocks.detail).not.toHaveBeenCalled()
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.find('[role="alertdialog"]').exists()).toBe(false)
  })
  it('删除确认capture同步换号或撤销删除码都不发送', async () => {
    const { wrapper, session } = await panel()
    await wrapper.get('[aria-label="删除排课9"]').trigger('click')
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.generation++
      session.user.userId = 22
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('[aria-label="确认删除排课9"]').trigger('click')
    await flushPromises()
    expect(mocks.remove).not.toHaveBeenCalled()
    await wrapper.get('[aria-label="删除排课9"]').trigger('click')
    session.permissions = ['manager:select']
    await flushPromises()
    expect(wrapper.find('[role="alertdialog"]').exists()).toBe(false)
    expect(mocks.remove).not.toHaveBeenCalled()
  })
  it('已知编号删除确认绑定原输入，修改编号后不能沿用旧确认', async () => {
    const { wrapper } = await panel(['manager:schedule:delete'])
    await wrapper.get('.known-schedule input').setValue('9')
    await wrapper.get('.known-schedule button').trigger('click')
    const oldConfirm = wrapper.get('[aria-label="确认删除排课9"]')
    await wrapper.get('.known-schedule input').setValue('10')
    await oldConfirm.trigger('click')
    await flushPromises()
    expect(mocks.remove).not.toHaveBeenCalled()
  })
  it('独立更新码可按已知编号提交全部允许字段，不读取详情且明确清空可空字段', async () => {
    const { wrapper } = await panel(['manager:schedule:update'])
    await fillKnown(wrapper)
    await knownControl(wrapper, '修改教练').setValue(true)
    await knownControl(wrapper, '修改教室').setValue(true)
    await knownControl(wrapper, '修改日期与开始时段').setValue(true)
    await knownControl(wrapper, '指定排课日期').setValue('2026-12-03')
    await knownControl(wrapper, '指定开始时段').setValue('20:00')
    await knownControl(wrapper, '修改排期状态').setValue(true)
    await knownControl(wrapper, '指定排期状态').setValue('0')
    await wrapper.get('[data-testid="known-schedule-patch"]').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      9,
      {
        courseId: 3,
        coachId: null,
        classroomName: null,
        courseDate: '2026-12-03',
        startTime: '2026-12-03T20:00:00+08:00',
        status: 0,
      },
      expect.any(AbortSignal),
    )
    expect(mocks.page).not.toHaveBeenCalled()
    expect(mocks.detail).not.toHaveBeenCalled()
    expect(mocks.create).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('已知排课的指定字段已保存。')
    expect(
      wrapper
        .findAll('.known-patch-form input[type="checkbox"]')
        .every((input) => !(input.element as HTMLInputElement).checked),
    ).toBe(true)
  })
  it('指定字段PATCH只发送勾选字段，不把默认值或未选输入清空服务器数据', async () => {
    const { wrapper } = await panel(['manager:schedule:update'])
    await fillKnown(wrapper)
    await knownControl(wrapper, '修改课程').setValue(false)
    await knownControl(wrapper, '修改教练').setValue(true)
    await knownControl(wrapper, '指定教练编号').setValue('6')
    await knownControl(wrapper, '修改教室').setValue(true)
    await knownControl(wrapper, '指定教室').setValue('  合成教室  ')
    await wrapper.get('[data-testid="known-schedule-patch"]').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      9,
      { coachId: 6, classroomName: '合成教室' },
      expect.any(AbortSignal),
    )
  })
  it('已知编号PATCH无选择、非法编号及日期时段缺一时均不发送', async () => {
    const { wrapper } = await panel(['manager:schedule:update'])
    const form = wrapper.get('[data-testid="known-schedule-patch"]')
    await form.trigger('submit')
    expect(wrapper.text()).toContain('请输入合法的已知排课编号。')
    await wrapper.get('.known-schedule > label input').setValue('9')
    await form.trigger('submit')
    expect(wrapper.text()).toContain('请勾选至少一个需要修改的字段。')
    await knownControl(wrapper, '修改课程').setValue(true)
    await form.trigger('submit')
    expect(wrapper.text()).toContain('课程编号必须为正整数。')
    await knownControl(wrapper, '修改课程').setValue(false)
    await knownControl(wrapper, '修改日期与开始时段').setValue(true)
    await knownControl(wrapper, '指定排课日期').setValue('2026-12-03')
    await form.trigger('submit')
    expect(wrapper.text()).toContain('同时选择有效日期和允许的开始时段')
    await knownControl(wrapper, '指定排课日期').setValue('')
    await knownControl(wrapper, '指定开始时段').setValue('08:00')
    await form.trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
  })
  it('已知编号PATCH校验所选教练、状态和教室Unicode长度，不接受隐式默认值', async () => {
    const { wrapper } = await panel(['manager:schedule:update'])
    await wrapper.get('.known-schedule > label input').setValue('9')
    const form = wrapper.get('[data-testid="known-schedule-patch"]')
    await knownControl(wrapper, '修改教练').setValue(true)
    await knownControl(wrapper, '指定教练编号').setValue('-1')
    await form.trigger('submit')
    expect(wrapper.text()).toContain('教练编号必须为正整数或留空。')
    await knownControl(wrapper, '修改教练').setValue(false)
    await knownControl(wrapper, '修改排期状态').setValue(true)
    await form.trigger('submit')
    expect(wrapper.text()).toContain('请选择有效排期状态。')
    await knownControl(wrapper, '修改排期状态').setValue(false)
    await knownControl(wrapper, '修改教室').setValue(true)
    await knownControl(wrapper, '指定教室').setValue('🏋'.repeat(65))
    await form.trigger('submit')
    expect(wrapper.text()).toContain('教室名称最多64个字符。')
    expect(mocks.update).not.toHaveBeenCalled()
    await knownControl(wrapper, '指定教室').setValue('🏋'.repeat(64))
    await form.trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      9,
      { classroomName: '🏋'.repeat(64) },
      expect.any(AbortSignal),
    )
  })
  it('已知编号变化即清空旧指定字段，并隔离旧PATCH晚到结果与重复提交', async () => {
    let finish!: (value: StoreSchedule) => void
    mocks.update.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper } = await panel(['manager:schedule:update'])
    await fillKnown(wrapper)
    const form = wrapper.get('[data-testid="known-schedule-patch"]')
    await form.trigger('submit')
    await flushPromises()
    await form.trigger('submit')
    expect(mocks.update).toHaveBeenCalledOnce()
    const signal = mocks.update.mock.calls[0]![2] as AbortSignal
    const target = wrapper.get('.known-schedule > label input')
    // 即使合成DOM事件绕过禁用，变更目标仍须使旧写入结果失效。
    ;(target.element as HTMLInputElement).disabled = false
    await target.setValue('10')
    expect(signal.aborted).toBe(true)
    finish(row)
    await flushPromises()
    expect(wrapper.text()).not.toContain('已知排课的指定字段已保存。')
    expect((knownControl(wrapper, '指定课程编号').element as HTMLInputElement).value).toBe('')
    expect((knownControl(wrapper, '修改课程').element as HTMLInputElement).checked).toBe(false)
    await form.trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledOnce()
  })
  it('capture同步换代或最终发送前撤权不把旧指定字段PATCH发给当前账号', async () => {
    const first = await panel(['manager:schedule:update'])
    await fillKnown(first.wrapper)
    vi.spyOn(first.session, 'capture').mockImplementationOnce(() => {
      first.session.generation++
      first.session.user.userId = 22
      return { generation: first.session.generation, token: first.session.token }
    })
    await first.wrapper.get('[data-testid="known-schedule-patch"]').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    first.wrapper.unmount()
    const second = await panel(['manager:schedule:update'])
    await fillKnown(second.wrapper)
    let captures = 0
    vi.spyOn(second.session, 'capture').mockImplementation(() => {
      if (++captures === 3) second.session.permissions = []
      return { generation: second.session.generation, token: second.session.token }
    })
    await second.wrapper.get('[data-testid="known-schedule-patch"]').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    expect(second.wrapper.find('[data-testid="known-schedule-patch"]').exists()).toBe(false)
  })
  it('已知编号PATCH收到409保留输入和选择，403不清登录且不自动重放', async () => {
    mocks.update.mockRejectedValueOnce(new ApiError(409, '课程区间冲突'))
    const { wrapper, session } = await panel(['manager:schedule:update'])
    await fillKnown(wrapper)
    const form = wrapper.get('[data-testid="known-schedule-patch"]')
    await form.trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('课程区间冲突')
    expect((knownControl(wrapper, '指定课程编号').element as HTMLInputElement).value).toBe('3')
    expect((knownControl(wrapper, '修改课程').element as HTMLInputElement).checked).toBe(true)
    mocks.update.mockRejectedValueOnce(new ApiError(403, '目标不属于本店'))
    await form.trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('目标不属于本店')
    expect(session.authenticated).toBe(true)
    expect(session.generation).toBe(1)
    expect(mocks.update).toHaveBeenCalledTimes(2)
    expect(mocks.page).not.toHaveBeenCalled()
  })
  it('删除末页最后一项后真实重取并回到有效页', async () => {
    mocks.page.mockImplementation(async (query) => result([row], query.page, query.size, 21))
    const { wrapper } = await panel()
    wrapper.findComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    mocks.page.mockImplementation(async (query) =>
      result(query.page === 2 ? [] : [row], query.page, query.size, 20),
    )
    await wrapper.get('[aria-label="删除排课9"]').trigger('click')
    await wrapper.get('[aria-label="确认删除排课9"]').trigger('click')
    await flushPromises()
    expect(mocks.remove).toHaveBeenCalledOnce()
    expect(mocks.page.mock.calls.slice(-2).map(([query]) => query.page)).toEqual([2, 1])
  })
  it('只有读取码的其他角色不能读取或写店长排课', async () => {
    const { wrapper, session } = await panel()
    mocks.page.mockClear()
    session.user.roleId = 1
    await flushPromises()
    expect(wrapper.find('.schedule-heading button').exists()).toBe(false)
    expect(wrapper.find('[data-testid="schedule-row-9"]').exists()).toBe(false)
    expect(mocks.page).not.toHaveBeenCalled()
  })
  it('教室允许64个Unicode字符，HTML不会按UTF16提前截断', async () => {
    const { wrapper } = await panel(['manager:schedule:create'])
    await fill(wrapper)
    const classroom = wrapper.get('[data-testid="schedule-classroom"]')
    expect(classroom.attributes('maxlength')).toBeUndefined()
    await classroom.setValue('🏋'.repeat(64))
    await wrapper.get('.schedule-editor').trigger('submit')
    await flushPromises()
    expect(mocks.create).toHaveBeenCalledWith(
      expect.objectContaining({ classroomName: '🏋'.repeat(64) }),
      expect.any(AbortSignal),
    )
  })
})

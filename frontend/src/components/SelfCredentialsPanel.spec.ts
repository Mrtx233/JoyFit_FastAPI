import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import SelfCredentialsPanel from './SelfCredentialsPanel.vue'
import { ApiError } from '../api/http'
import type { SafeUser } from '../types/session'

const mocks = vi.hoisted(() => ({ session: null as unknown, update: vi.fn(), password: vi.fn() }))
vi.mock('../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../api/profile', () => ({ updateProfile: mocks.update, changePassword: mocks.password }))
const user = (): SafeUser => ({
  userId: 2,
  roleId: 2,
  status: 1,
  username: 'synthetic_manager',
  realName: null,
  phone: '13800138000',
})
async function setup(permissions = ['manager:self:update']) {
  const session = reactive({
    generation: 1,
    token: 'synthetic-token' as string | null,
    authenticated: true,
    user: user() as SafeUser | null,
    permissions,
    capture() {
      return { generation: this.generation, token: this.token }
    },
    isCurrent(s: { generation: number; token: string | null }) {
      return s.generation === this.generation && s.token === this.token
    },
    clearIfCurrent(s: { generation: number; token: string | null }) {
      if (!this.isCurrent(s)) return false
      this.generation++
      this.token = null
      this.authenticated = false
      this.user = null
      return true
    },
  })
  mocks.session = session
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/manager', component: { template: '<p>工作台</p>' } },
      { path: '/login', component: { template: '<p>登录</p>' } },
    ],
  })
  await router.push('/manager')
  await router.isReady()
  const wrapper = mount(SelfCredentialsPanel, {
    props: { homePath: '/manager' },
    global: { plugins: [router] },
  })
  return { wrapper, session, router }
}
const response = (phone: string | null) => ({
  user: { ...user(), phone },
  profile: null,
  reauthRequired: false,
})
beforeEach(() => {
  mocks.update.mockReset()
  mocks.password.mockReset()
})

describe('本人凭据面板', () => {
  it.each([['manager:self:update'], ['profile:update']])(
    '仅%s仍可独立更新本人手机号',
    async (code) => {
      const { wrapper, session } = await setup([code])
      mocks.update.mockResolvedValueOnce(response('13900139000'))
      await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
      await wrapper.get('.self-phone-form').trigger('submit')
      await flushPromises()
      expect(mocks.update).toHaveBeenCalledWith({ phone: '13900139000' }, expect.any(AbortSignal))
      expect(session.user?.phone).toBe('13900139000')
      expect(wrapper.text()).toContain('本人手机号已保存')
      wrapper.unmount()
    },
  )
  it('清除只提交显式phone:null，不附加资料或目标userId', async () => {
    const { wrapper } = await setup()
    mocks.update.mockResolvedValueOnce(response(null))
    await wrapper.get('input[autocomplete="tel"]').setValue('')
    await wrapper.get('.self-phone-form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith({ phone: null }, expect.any(AbortSignal))
    wrapper.unmount()
  })
  it('无写码不显示表单或暴露他人凭据操作', async () => {
    const { wrapper } = await setup(['manager:select', 'profile:upload'])
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.text()).toContain('当前授权不包含')
    expect(mocks.update).not.toHaveBeenCalled()
    expect(mocks.password).not.toHaveBeenCalled()
    wrapper.unmount()
  })
  it('无效手机号只报告校验错误', async () => {
    const { wrapper } = await setup()
    await wrapper.get('input[autocomplete="tel"]').setValue('123')
    await wrapper.get('.self-phone-form').trigger('submit')
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.get('[role="alert"]').text()).toContain('手机号格式无效')
    wrapper.unmount()
  })
  it('同步capture换号不发送旧表单手机号', async () => {
    const { wrapper, session } = await setup()
    await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
    const capture = session.capture.bind(session)
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.generation++
      session.user = { ...user(), userId: 9 }
      return capture()
    })
    await wrapper.get('.self-phone-form').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    wrapper.unmount()
  })
  it('提交校验后撤权不发请求，并清除密码草稿', async () => {
    const { wrapper, session } = await setup()
    await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
    const pending = wrapper.get('.self-phone-form').trigger('submit')
    session.permissions = []
    await pending
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.find('form').exists()).toBe(false)
    wrapper.unmount()
  })
  it('正在保存时重复提交只发送一次，卸载后晚到不覆盖账号', async () => {
    const { wrapper, session } = await setup()
    let finish!: (value: ReturnType<typeof response>) => void
    mocks.update.mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve
      }),
    )
    await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
    await wrapper.get('.self-phone-form').trigger('submit')
    await flushPromises()
    await wrapper.get('.self-phone-form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledTimes(1)
    wrapper.unmount()
    finish(response('13900139000'))
    await flushPromises()
    expect(session.user?.phone).toBe('13800138000')
  })
  it('403保持有效登录并显示安全错误', async () => {
    const { wrapper, session } = await setup()
    mocks.update.mockRejectedValueOnce(new ApiError(403, '权限不足'))
    await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
    await wrapper.get('.self-phone-form').trigger('submit')
    await flushPromises()
    expect(session.authenticated).toBe(true)
    expect(wrapper.get('[role="alert"]').text()).toContain('权限不足')
    wrapper.unmount()
  })
  it('密码空格原样发送，成功后导航登录并只清本会话', async () => {
    const { wrapper, session, router } = await setup()
    mocks.password.mockResolvedValueOnce({ reauthRequired: true })
    await wrapper.get('input[autocomplete="current-password"]').setValue(' old pass ')
    await wrapper.findAll('input[autocomplete="new-password"]')[0]!.setValue(' new pass ')
    await wrapper.findAll('input[autocomplete="new-password"]')[1]!.setValue(' new pass ')
    await wrapper.get('.self-password-form').trigger('submit')
    await flushPromises()
    expect(mocks.password).toHaveBeenCalledWith(
      { oldPassword: ' old pass ', newPassword: ' new pass ', confirmNewPassword: ' new pass ' },
      expect.any(AbortSignal),
    )
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.reason).toBe('credentials-updated')
    expect(session.token).toBeNull()
    wrapper.unmount()
  })
  it('新密码超72个UTF8字节时不发送', async () => {
    const { wrapper } = await setup()
    await wrapper.get('input[autocomplete="current-password"]').setValue('old pass')
    for (const input of wrapper.findAll('input[autocomplete="new-password"]'))
      await input.setValue('密'.repeat(25))
    await wrapper.get('.self-password-form').trigger('submit')
    await flushPromises()
    expect(mocks.password).not.toHaveBeenCalled()
    expect(wrapper.get('[role="alert"]').text()).toContain('72字节')
    wrapper.unmount()
  })
})

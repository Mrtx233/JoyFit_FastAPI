import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { makeAction, makeCourse, makeStore } from '../../components/public/fixtures'
import { ApiError } from '../../api/http'
import type { SafeUser } from '../../types/session'
import PersonalWorkspaceView from './PersonalWorkspaceView.vue'
import App from '../../App.vue'
import { createAccessGuard } from '../../router/guards'

const mocks = vi.hoisted(() => ({
  session: null as unknown,
  getProfile: vi.fn(),
  getCurrentStore: vi.fn(),
  updateProfile: vi.fn(),
  changePassword: vi.fn(),
  getFavoritePage: vi.fn(),
  setFavorite: vi.fn(),
  getMemberSchedules: vi.fn(),
}))

vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/profile', () => ({
  getProfile: mocks.getProfile,
  getCurrentStore: mocks.getCurrentStore,
  updateProfile: mocks.updateProfile,
  changePassword: mocks.changePassword,
}))
vi.mock('../../api/favorites', () => ({
  getFavoritePage: mocks.getFavoritePage,
  setFavorite: mocks.setFavorite,
}))
vi.mock('../../api/schedule', () => ({ getMemberSchedules: mocks.getMemberSchedules }))

const safeUser = (roleId: 3 | 4): SafeUser => ({
  userId: 7,
  roleId,
  username: 'member_a',
  realName: '合成会员',
  phone: '13800138000',
  status: 1,
})

const avatarProfile = {
  profileId: 4,
  userId: 7,
  level: null,
  gender: 1,
  birthday: '1990-01-02',
  heightCm: 170,
  weightKg: 65,
  avatarUrl: '/uploads/avatar/synthetic-avatar.png',
  intro: null,
  createTime: null,
  joinTime: null,
  expireDate: null,
}

function page<T>(records: T[], size = 20) {
  return {
    records,
    total: records.length,
    totalPages: Math.ceil(records.length / size),
    page: 1,
    size,
  }
}

async function mountWorkspace(
  roleId: 3 | 4,
  permissions = [
    'profile:all',
    'profile:update',
    'profile:upload',
    'profile:favorite:write',
    'member:select',
    'member:self:update',
  ],
  withApp = false,
) {
  const session = reactive({
    token: 'synthetic-token' as string | null,
    generation: 1,
    phase: 'authenticated',
    user: safeUser(roleId) as SafeUser | null,
    permissions,
    authenticated: true,
    ensureReady: () => Promise.resolve(),
    capture() {
      return { generation: this.generation, token: this.token }
    },
    isCurrent(snapshot: { generation: number; token: string | null }) {
      return this.generation === snapshot.generation && this.token === snapshot.token
    },
    clearIfCurrent(snapshot: { generation: number; token: string | null }) {
      if (!this.isCurrent(snapshot)) return false
      this.generation += 1
      this.token = null
      this.user = null
      this.phase = 'anonymous'
      this.authenticated = false
      return true
    },
  })
  mocks.session = session
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/user',
        component: PersonalWorkspaceView,
        meta: { requiresAuth: true, roles: [3] },
      },
      {
        path: '/coach',
        component: PersonalWorkspaceView,
        meta: { requiresAuth: true, roles: [4] },
      },
      { path: '/login', component: { template: '<p>登录</p>' } },
      { path: '/courses/:id', component: { template: '<p>课程</p>' } },
      { path: '/actions/:id', component: { template: '<p>动作</p>' } },
      { path: '/stores/:id', component: { template: '<p>门店</p>' } },
      { path: '/session', component: { template: '<p>会话</p>' } },
      { path: '/', component: { template: '<p>首页</p>' } },
    ],
  })
  if (withApp) router.beforeEach(createAccessGuard(() => session))
  await router.push(roleId === 4 ? '/coach' : '/user')
  await router.isReady()
  const wrapper = mount(withApp ? App : PersonalWorkspaceView, {
    global: {
      plugins: [router],
      stubs: {
        ImageUploadField: true,
        SafeImage: true,
        AppPagination: true,
        ...(withApp
          ? {
              AppLayout: { template: '<main><slot /></main>' },
              ElConfigProvider: { template: '<div><slot /></div>' },
            }
          : {}),
        PageState: {
          props: ['loading', 'error', 'empty'],
          template: '<div><slot v-if="!loading && !error && !empty" /></div>',
        },
      },
    },
  })
  await flushPromises()
  return { wrapper, router, session }
}

async function submitCredentialChange(
  wrapper: VueWrapper,
  operation: 'profile' | 'password',
  roleId: 3 | 4,
) {
  if (operation === 'profile') {
    mocks.updateProfile.mockResolvedValueOnce({
      user: { ...safeUser(roleId), username: 'synthetic_renamed' },
      profile: null,
      reauthRequired: true,
    })
    await wrapper.get('input[autocomplete="username"]').setValue('synthetic_renamed')
    await wrapper.get('.profile-form').trigger('submit')
  } else {
    mocks.changePassword.mockResolvedValueOnce({ reauthRequired: true })
    await wrapper.get('input[autocomplete="current-password"]').setValue('synthetic current')
    await wrapper.findAll('input[autocomplete="new-password"]')[0]!.setValue('synthetic next')
    await wrapper.findAll('input[autocomplete="new-password"]')[1]!.setValue('synthetic next')
    await wrapper.get('.password-form').trigger('submit')
  }
  await flushPromises()
}

beforeEach(() => {
  mocks.getProfile.mockReset().mockResolvedValue({
    profileId: 4,
    userId: 7,
    level: null,
    gender: 1,
    birthday: '1990-01-02',
    heightCm: 170,
    weightKg: 65,
    avatarUrl: null,
    intro: null,
    createTime: null,
    joinTime: null,
    expireDate: null,
  })
  mocks.getCurrentStore.mockReset().mockResolvedValue(makeStore(2))
  mocks.updateProfile.mockReset()
  mocks.changePassword.mockReset()
  mocks.getFavoritePage.mockReset().mockImplementation(async (kind) =>
    page(
      [
        kind === 'actions'
          ? {
              favoriteId: 1,
              userId: 7,
              actionId: 1,
              createdAt: '2026-11-29T01:00:00Z',
              action: makeAction(),
            }
          : {
              favoriteId: 2,
              userId: 7,
              courseId: 1,
              createdAt: '2026-11-29T01:00:00Z',
              course: makeCourse(),
            },
      ],
      10,
    ),
  )
  mocks.getMemberSchedules.mockReset().mockResolvedValue(page([]))
  mocks.setFavorite.mockReset().mockResolvedValue(false)
})

describe('会员与教练工作台', () => {
  it.each([
    [3, '我的乐练'],
    [4, '教练中心'],
  ] as const)('角色%d使用独立入口并读取本人资料和当前门店', async (roleId, title) => {
    const { wrapper } = await mountWorkspace(roleId)
    expect(wrapper.get('h1').text()).toBe(title)
    expect(wrapper.text()).toContain('合成会员')
    expect(wrapper.text()).toContain('合成门店2')
    expect(wrapper.get('#store-heading').text()).toBe('所属门店')
    expect(mocks.getProfile).toHaveBeenCalledTimes(1)
    expect(mocks.getCurrentStore).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('收藏按动作/课程分开读取并链接回公共详情', async () => {
    const { wrapper } = await mountWorkspace(3)
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('合成动作1')
    expect(mocks.getFavoritePage).toHaveBeenCalledWith(
      'actions',
      expect.objectContaining({ page: 1 }),
    )
    await wrapper.get('button[role="tab"][aria-selected="false"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('合成课程1')
    expect(mocks.getFavoritePage).toHaveBeenCalledWith(
      'courses',
      expect.objectContaining({ page: 1 }),
    )
    wrapper.unmount()
  })

  it('课表显示上海今日起七天并说明只读、无预约', async () => {
    const { wrapper } = await mountWorkspace(4)
    await wrapper.get('.personal-nav button:nth-child(3)').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('所属门店七天课表')
    expect(wrapper.text()).toContain('只读，不提供预约或签到')
    expect(mocks.getMemberSchedules).toHaveBeenCalledWith(
      expect.objectContaining({
        page: 1,
        size: 20,
        fromDate: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
      }),
    )
    wrapper.unmount()
  })

  it('用户名变化清除旧会话并要求重新登录到原角色入口', async () => {
    mocks.updateProfile.mockResolvedValueOnce({
      user: { ...safeUser(4), username: 'coach_new' },
      profile: null,
      reauthRequired: true,
    })
    const { wrapper, router, session } = await mountWorkspace(4)
    await wrapper.get('input[autocomplete="username"]').setValue('coach_new')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(session.token).toBeNull()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.redirect).toBe('/coach')
    wrapper.unmount()
  })

  it('只改简介时PATCH不附加未修改字段', async () => {
    mocks.updateProfile.mockResolvedValueOnce({
      user: safeUser(3),
      profile: {
        profileId: 4,
        userId: 7,
        level: null,
        gender: 1,
        birthday: '1990-01-02',
        heightCm: 170,
        weightKg: 65,
        avatarUrl: null,
        intro: '更新后的简介',
        createTime: null,
        joinTime: null,
        expireDate: null,
      },
      reauthRequired: false,
    })
    const { wrapper } = await mountWorkspace(3)
    await wrapper.get('textarea').setValue('更新后的简介')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(mocks.updateProfile).toHaveBeenCalledWith(
      { intro: '更新后的简介' },
      expect.any(AbortSignal),
    )
    wrapper.unmount()
  })

  it('只有本人手机号权限时只读安全会话数据且只发送phone字段', async () => {
    mocks.updateProfile.mockResolvedValueOnce({
      user: { ...safeUser(3), phone: '13900139000' },
      profile: null,
      reauthRequired: false,
    })
    const { wrapper } = await mountWorkspace(3, ['member:self:update'])
    expect(mocks.getProfile).not.toHaveBeenCalled()
    expect(mocks.getCurrentStore).not.toHaveBeenCalled()
    expect(
      (wrapper.get('input[autocomplete="username"]').element as HTMLInputElement).disabled,
    ).toBe(true)
    const phone = wrapper.get('input[autocomplete="tel"]')
    expect((phone.element as HTMLInputElement).disabled).toBe(false)
    await phone.setValue('13900139000')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(mocks.updateProfile).toHaveBeenCalledWith(
      { phone: '13900139000' },
      expect.any(AbortSignal),
    )
    wrapper.unmount()
  })

  it('会员等级、开卡日期和到期日期只读展示且不能作为资料字段提交', async () => {
    mocks.getProfile.mockResolvedValueOnce({
      profileId: 4,
      userId: 7,
      level: 2,
      gender: null,
      birthday: null,
      heightCm: null,
      weightKg: null,
      avatarUrl: null,
      intro: null,
      createTime: null,
      joinTime: '2026-11-01T00:00:00+08:00',
      expireDate: '2027-11-01',
    })
    const { wrapper } = await mountWorkspace(3)
    const membership = wrapper.get('[aria-label="只读会员信息"]')
    expect(membership.text()).toContain('会员等级2')
    expect(membership.text()).toContain('2026-11-01')
    expect(membership.text()).toContain('2027-11-01')
    expect(membership.findAll('input,select,textarea')).toHaveLength(0)
    await wrapper.get('textarea').setValue('普通简介')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(mocks.updateProfile).toHaveBeenCalledWith({ intro: '普通简介' }, expect.any(AbortSignal))
    wrapper.unmount()
  })

  it('独立profile:update权限没有读取权限时仍可修改手机号和密码', async () => {
    const { wrapper } = await mountWorkspace(3, ['profile:update'])
    expect(mocks.getProfile).not.toHaveBeenCalled()
    expect(wrapper.find('.password-form').exists()).toBe(true)
    await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(mocks.updateProfile).toHaveBeenCalledWith(
      { phone: '13900139000' },
      expect.any(AbortSignal),
    )
    wrapper.unmount()
  })

  it('撤销上传权限后仍可按资料修改权限清除既有头像，单独保存null', async () => {
    mocks.getProfile.mockResolvedValueOnce(avatarProfile)
    mocks.updateProfile.mockResolvedValueOnce({
      user: safeUser(3),
      profile: { ...avatarProfile, avatarUrl: null },
      reauthRequired: false,
    })
    const { wrapper } = await mountWorkspace(3, ['profile:all', 'profile:update'])
    expect(wrapper.findComponent({ name: 'ImageUploadField' }).exists()).toBe(false)
    await wrapper.get('button[aria-label="清除当前头像"]').trigger('click')
    expect(mocks.updateProfile).not.toHaveBeenCalled()
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(mocks.updateProfile).toHaveBeenCalledWith({ avatarUrl: null }, expect.any(AbortSignal))
    wrapper.unmount()
  })

  it.each([
    ['profile:all', 'profile:upload'],
    ['profile:all', 'member:self:update'],
  ])('上传或本人手机号权限不隐含头像清除权限：%j', async (...permissions) => {
    mocks.getProfile.mockResolvedValueOnce(avatarProfile)
    const { wrapper } = await mountWorkspace(3, permissions)
    expect(wrapper.find('button[aria-label="清除当前头像"]').exists()).toBe(false)
    expect(wrapper.findComponent({ name: 'ImageUploadField' }).exists()).toBe(false)
    expect(mocks.updateProfile).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it.each(['profile', 'password', 'favorite'] as const)(
    '%s操作在capture同步换号后不发送旧草稿或旧目标',
    async (operation) => {
      const { wrapper, session } = await mountWorkspace(3)
      if (operation === 'profile') await wrapper.get('textarea').setValue('原账号简介')
      if (operation === 'password') {
        await wrapper.get('input[autocomplete="current-password"]').setValue('old synthetic')
        await wrapper.findAll('input[autocomplete="new-password"]')[0]!.setValue('next synthetic')
        await wrapper.findAll('input[autocomplete="new-password"]')[1]!.setValue('next synthetic')
      }
      if (operation === 'favorite') {
        await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
        await flushPromises()
      }
      vi.spyOn(session, 'capture').mockImplementationOnce(() => {
        session.generation += 1
        session.token = 'synthetic-new-session'
        session.user = { ...safeUser(3), userId: 9 }
        return { generation: session.generation, token: session.token }
      })
      await wrapper
        .get(operation === 'favorite' ? '.favorite-list button' : `.${operation}-form`)
        .trigger(operation === 'favorite' ? 'click' : 'submit')
      await flushPromises()
      expect(mocks.updateProfile).not.toHaveBeenCalled()
      expect(mocks.changePassword).not.toHaveBeenCalled()
      expect(mocks.setFavorite).not.toHaveBeenCalled()
      wrapper.unmount()
    },
  )

  it.each(['profile', 'password', 'favorite'] as const)(
    '%s操作在异步提交门与实际发送之间撤权即取消',
    async (operation) => {
      const { wrapper, session } = await mountWorkspace(3)
      if (operation === 'profile') await wrapper.get('textarea').setValue('原账号简介')
      if (operation === 'password') {
        await wrapper.get('input[autocomplete="current-password"]').setValue('old synthetic')
        await wrapper.findAll('input[autocomplete="new-password"]')[0]!.setValue('next synthetic')
        await wrapper.findAll('input[autocomplete="new-password"]')[1]!.setValue('next synthetic')
      }
      if (operation === 'favorite') {
        await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
        await flushPromises()
      }
      const pending = wrapper
        .get(operation === 'favorite' ? '.favorite-list button' : `.${operation}-form`)
        .trigger(operation === 'favorite' ? 'click' : 'submit')
      session.permissions = []
      await pending
      await flushPromises()
      expect(mocks.updateProfile).not.toHaveBeenCalled()
      expect(mocks.changePassword).not.toHaveBeenCalled()
      expect(mocks.setFavorite).not.toHaveBeenCalled()
      expect(session.token).toBe('synthetic-token')
      wrapper.unmount()
    },
  )

  it('资料刷新更换表单键并阻止先前头像上传绑定当前表单', async () => {
    const { wrapper } = await mountWorkspace(3)
    const original = wrapper.getComponent({ name: 'ImageUploadField' }).props('formKey')
    await wrapper.get('.panel-heading button').trigger('click')
    await flushPromises()
    expect(wrapper.getComponent({ name: 'ImageUploadField' }).props('formKey')).not.toBe(original)
    expect(mocks.getProfile).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it('读取权限撤销后清空未提交档案和密码并卸载上传表单', async () => {
    const { wrapper, session } = await mountWorkspace(3)
    await wrapper.get('textarea').setValue('未提交的私有草稿')
    await wrapper.get('input[autocomplete="current-password"]').setValue('old synthetic')
    session.permissions = ['member:self:update']
    await flushPromises()
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe('')
    expect(
      (wrapper.get('input[autocomplete="current-password"]').element as HTMLInputElement).value,
    ).toBe('')
    expect(wrapper.findComponent({ name: 'ImageUploadField' }).exists()).toBe(false)
    wrapper.unmount()
  })

  it('切换页签取消未发送的资料写入并清除密码草稿', async () => {
    const { wrapper } = await mountWorkspace(3)
    await wrapper.get('textarea').setValue('原页面草稿')
    await wrapper.get('input[autocomplete="current-password"]').setValue('old synthetic')
    const pending = wrapper.get('.profile-form').trigger('submit')
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    await pending
    await flushPromises()
    expect(mocks.updateProfile).not.toHaveBeenCalled()
    await wrapper.get('.personal-nav button:first-child').trigger('click')
    expect(
      (wrapper.get('input[autocomplete="current-password"]').element as HTMLInputElement).value,
    ).toBe('')
    wrapper.unmount()
  })

  it('收藏删除锁住重复点击并重取列表；403显示错误且保留会话', async () => {
    const { wrapper, session } = await mountWorkspace(3)
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    await flushPromises()
    let finish!: (value: boolean) => void
    mocks.setFavorite.mockReturnValueOnce(
      new Promise<boolean>((resolve) => {
        finish = resolve
      }),
    )
    const button = wrapper.get('.favorite-list button')
    const first = button.trigger('click')
    const second = button.trigger('click')
    await Promise.all([first, second])
    await flushPromises()
    expect(mocks.setFavorite).toHaveBeenCalledTimes(1)
    finish(false)
    await flushPromises()
    expect(mocks.getFavoritePage).toHaveBeenCalledTimes(2)
    mocks.setFavorite.mockRejectedValueOnce(new ApiError(403, '当前账号无此权限'))
    await wrapper.get('.favorite-list button').trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('当前账号无此权限')
    expect(session.token).toBe('synthetic-token')
    wrapper.unmount()
  })

  it('末页收藏移除后按真实totalPages回退到有效页', async () => {
    const row = {
      favoriteId: 11,
      userId: 7,
      actionId: 1,
      createdAt: '2026-11-29T01:00:00Z',
      action: makeAction(),
    }
    let deleted = false
    mocks.getFavoritePage.mockImplementation(async (_kind, query) => ({
      records: query.page === 2 && deleted ? [] : [row],
      total: deleted ? 10 : 11,
      totalPages: deleted ? 1 : 2,
      page: query.page,
      size: query.size,
    }))
    mocks.setFavorite.mockImplementationOnce(async () => {
      deleted = true
      return false
    })
    const { wrapper } = await mountWorkspace(3)
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    await flushPromises()
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    await wrapper.get('.favorite-list button').trigger('click')
    await flushPromises()
    expect(mocks.getFavoritePage.mock.calls.map(([, query]) => query.page)).toEqual([1, 2, 2, 1])
    wrapper.unmount()
  })

  it('删除在途时换类别会隔离晚到结果而不重取旧列表', async () => {
    const { wrapper } = await mountWorkspace(3)
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    await flushPromises()
    let finish!: (value: boolean) => void
    mocks.setFavorite.mockReturnValueOnce(
      new Promise<boolean>((resolve) => {
        finish = resolve
      }),
    )
    await wrapper.get('.favorite-list button').trigger('click')
    await flushPromises()
    await wrapper.get('button[role="tab"][aria-selected="false"]').trigger('click')
    await flushPromises()
    finish(false)
    await flushPromises()
    expect(mocks.getFavoritePage.mock.calls.map(([kind]) => kind)).toEqual(['actions', 'courses'])
    expect(wrapper.text()).toContain('合成课程1')
    wrapper.unmount()
  })

  it('档案读取503不阻塞独立本人手机号与密码修改', async () => {
    mocks.getProfile.mockRejectedValueOnce(new ApiError(503, '稍后重试'))
    const { wrapper } = await mountWorkspace(3)
    expect(wrapper.find('.password-form').exists()).toBe(true)
    await wrapper.get('input[autocomplete="tel"]').setValue('13900139000')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    expect(mocks.updateProfile).toHaveBeenCalledWith(
      { phone: '13900139000' },
      expect.any(AbortSignal),
    )
    wrapper.unmount()
  })

  it('删除在途换页会中止原请求并隔离其晚到重刷', async () => {
    const row = {
      favoriteId: 11,
      userId: 7,
      actionId: 1,
      createdAt: '2026-11-29T01:00:00Z',
      action: makeAction(),
    }
    mocks.getFavoritePage.mockImplementation(async (_kind, query) => ({
      records: [row],
      total: 11,
      totalPages: 2,
      page: query.page,
      size: query.size,
    }))
    const { wrapper } = await mountWorkspace(3)
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    await flushPromises()
    let finish!: (value: boolean) => void
    mocks.setFavorite.mockReturnValueOnce(
      new Promise<boolean>((resolve) => {
        finish = resolve
      }),
    )
    await wrapper.get('.favorite-list button').trigger('click')
    await flushPromises()
    const signal = mocks.setFavorite.mock.calls[0]![3] as AbortSignal
    wrapper.getComponent({ name: 'AppPagination' }).vm.$emit('update:page', 2)
    await flushPromises()
    expect(signal.aborted).toBe(true)
    finish(false)
    await flushPromises()
    expect(mocks.getFavoritePage.mock.calls.map(([, query]) => query.page)).toEqual([1, 2])
    wrapper.unmount()
  })

  it('资料保存后离开表单不接受晚到用户对象或通知', async () => {
    let finish!: (value: unknown) => void
    mocks.updateProfile.mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve
      }),
    )
    const { wrapper, session } = await mountWorkspace(3)
    await wrapper.get('textarea').setValue('原页面草稿')
    await wrapper.get('.profile-form').trigger('submit')
    await flushPromises()
    const signal = mocks.updateProfile.mock.calls[0]![1] as AbortSignal
    await wrapper.get('.personal-nav button:nth-child(2)').trigger('click')
    expect(signal.aborted).toBe(true)
    finish({ user: { ...safeUser(3), realName: '晚到姓名' }, profile: null, reauthRequired: false })
    await flushPromises()
    expect(session.user?.realName).toBe('合成会员')
    expect(wrapper.text()).not.toContain('资料已保存')
    wrapper.unmount()
  })

  it('密码按原样提交保留空格，成功使原会话失效并重新登录', async () => {
    mocks.changePassword.mockResolvedValueOnce({ reauthRequired: true })
    const { wrapper, session, router } = await mountWorkspace(4)
    await wrapper.get('input[autocomplete="current-password"]').setValue(' old synthetic ')
    await wrapper.findAll('input[autocomplete="new-password"]')[0]!.setValue(' next synthetic ')
    await wrapper.findAll('input[autocomplete="new-password"]')[1]!.setValue(' next synthetic ')
    await wrapper.get('.password-form').trigger('submit')
    await flushPromises()
    expect(mocks.changePassword).toHaveBeenCalledWith(
      {
        oldPassword: ' old synthetic ',
        newPassword: ' next synthetic ',
        confirmNewPassword: ' next synthetic ',
      },
      expect.any(AbortSignal),
    )
    expect(session.token).toBeNull()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query).toMatchObject({
      redirect: '/coach',
      reason: 'credentials-updated',
    })
    wrapper.unmount()
  })

  it('真实根守卫复现旧顺序：受限页先清会话会覆盖明确的登录导航', async () => {
    const { wrapper, session, router } = await mountWorkspace(3, undefined, true)
    const snapshot = session.capture()
    session.clearIfCurrent(snapshot)
    await router.replace({ path: '/login', query: { redirect: '/user' } })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/session')
    expect(router.currentRoute.value.query.redirect).toBe('/user')
    wrapper.unmount()
  })

  it.each([
    [3, 'profile'],
    [4, 'password'],
  ] as const)('真实根守卫下角色%d的%s成功后停留登录页并清旧会话', async (roleId, operation) => {
    const { wrapper, session, router } = await mountWorkspace(roleId, undefined, true)
    await submitCredentialChange(wrapper, operation, roleId)
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query).toEqual({
      redirect: roleId === 4 ? '/coach' : '/user',
      reason: 'credentials-updated',
    })
    expect(session.token).toBeNull()
    expect(session.phase).toBe('anonymous')
    wrapper.unmount()
  })

  it.each([
    [3, 'profile'],
    [4, 'password'],
  ] as const)('角色%d的%s重登导航期间换号时不清新账号快照', async (roleId, operation) => {
    const { wrapper, session, router } = await mountWorkspace(roleId, undefined, true)
    router.beforeEach((to) => {
      if (to.path === '/login') {
        session.generation += 1
        session.token = 'synthetic-new-account'
        session.user = { ...safeUser(roleId), userId: 8, username: 'synthetic_next_account' }
      }
      return true
    })
    await submitCredentialChange(wrapper, operation, roleId)
    expect(router.currentRoute.value.path).toBe('/login')
    expect(session.token).toBe('synthetic-new-account')
    expect(session.user?.userId).toBe(8)
    expect(session.phase).toBe('authenticated')
    wrapper.unmount()
  })
})

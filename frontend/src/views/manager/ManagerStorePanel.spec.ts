import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ManagerStorePanel from './ManagerStorePanel.vue'
import { ApiError } from '../../api/http'
import type { Store } from '../../types/public'

const mocks = vi.hoisted(() => ({ session: null as unknown, get: vi.fn(), update: vi.fn() }))
vi.mock('../../stores/session', () => ({ useSessionStore: () => mocks.session }))
vi.mock('../../api/manager', () => ({
  getManagerStore: mocks.get,
  updateManagerStore: mocks.update,
}))
const store: Store = {
  storeId: 1,
  storeName: '合成本店',
  storeType: 1,
  provinceId: 2,
  provinceName: '合成省份',
  city: '合成城市',
  district: '合成区县',
  address: '合成地址',
  storePhone: '021-00000000',
  storeImageUrl: '/uploads/avatar/synthetic.png',
  storeIntroduction: '合成简介',
  businessHours: '08:00—22:00',
  isOperating: 1,
  storeLng: 121.123456,
  storeLat: 31.123456,
}
const all = ['manager:select', 'manager:store:update', 'profile:upload']
const wrappers: ReturnType<typeof mount>[] = []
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
  const wrapper = mount(ManagerStorePanel, {
    global: { stubs: { ImageUploadField: true } },
  })
  wrappers.push(wrapper)
  await flushPromises()
  return { wrapper, session }
}
beforeEach(() => {
  mocks.get.mockReset().mockResolvedValue(store)
  mocks.update.mockReset().mockImplementation(async (patch) => ({ ...store, ...patch }))
})
afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount())
  vi.restoreAllMocks()
})
describe('店长本店信息面板', () => {
  it.each([
    [1, '铁馆'],
    [2, '商业私教馆'],
  ])('门店类型%s沿用公共模块名称%s，读取和修改选项一致', async (storeType, label) => {
    mocks.get.mockResolvedValueOnce({ ...store, storeType })
    const { wrapper } = await panel(['manager:select'])
    expect(wrapper.get('[aria-label="只读本店资料"]').text()).toContain(label)
    mocks.get.mockResolvedValueOnce({ ...store, storeType })
    const editor = await panel()
    const select = editor.wrapper.get('#manager-store-storeType')
    expect((select.element as HTMLSelectElement).value).toBe(String(storeType))
    expect(select.find(`option[value="${storeType}"]`).text()).toBe(label)
    expect(select.find('option[value="1"]').text()).toBe('铁馆')
    expect(select.find('option[value="2"]').text()).toBe('商业私教馆')
  })
  it('只读权限展示全部可读资料与图片，没有修改表单', async () => {
    const { wrapper } = await panel(['manager:select'])
    const details = wrapper.get('[aria-label="只读本店资料"]')
    for (const value of [
      '合成城市',
      '合成区县',
      '合成地址',
      '021-00000000',
      '合成简介',
      '08:00—22:00',
      '营业中',
      '121.123456',
      '31.123456',
    ])
      expect(details.text()).toContain(value)
    expect(details.get('img').attributes('src')).toBe(store.storeImageUrl)
    expect(wrapper.find('form').exists()).toBe(false)
    expect(mocks.update).not.toHaveBeenCalled()
  })
  it('更改仅投影发生变化的允许字段，空白简介明确清空，不提交归属', async () => {
    const { wrapper } = await panel()
    await wrapper.get('#manager-store-storeIntroduction').setValue('  ')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith({ storeIntroduction: null }, expect.any(AbortSignal))
    expect(wrapper.text()).toContain('本店信息已保存。')
    expect(wrapper.find('input[name="provinceId"],input[name="storeId"]').exists()).toBe(false)
  })
  it('经纬度成对清空并拒绝单边空值或超过6位精度', async () => {
    const { wrapper } = await panel()
    await wrapper.get('#manager-store-storeLng').setValue('')
    await wrapper.get('form').trigger('submit')
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('经纬度必须一起填写或一起清空')
    await wrapper.get('#manager-store-storeLng').setValue('121.1234567')
    await wrapper.get('form').trigger('submit')
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('最多保留6位小数')
    await wrapper.get('#manager-store-storeLng').setValue('')
    await wrapper.get('#manager-store-storeLat').setValue('')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      { storeLng: null, storeLat: null },
      expect.any(AbortSignal),
    )
  })
  it('独立写码没有读取时按勾选字段提交，不从空草稿覆盖其他值', async () => {
    const { wrapper } = await panel(['manager:store:update'])
    expect(mocks.get).not.toHaveBeenCalled()
    expect((wrapper.get('#manager-store-storeName').element as HTMLInputElement).disabled).toBe(
      true,
    )
    await wrapper.get('[aria-label="修改门店简介"]').setValue(true)
    await wrapper.get('#manager-store-storeIntroduction').setValue('指定的新简介')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith(
      { storeIntroduction: '指定的新简介' },
      expect.any(AbortSignal),
    )
    expect(mocks.get).not.toHaveBeenCalled()
  })
  it('读取失败不自动发送写入；显式选择指定字段模式后仍可独立维护', async () => {
    mocks.get.mockRejectedValueOnce(new ApiError(503, '读取暂不可用'))
    const { wrapper } = await panel()
    expect((wrapper.get('#manager-store-storeName').element as HTMLInputElement).disabled).toBe(
      true,
    )
    await wrapper.get('form').trigger('submit')
    expect(mocks.update).not.toHaveBeenCalled()
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '改为仅提交指定字段')!
      .trigger('click')
    await wrapper.get('[aria-label="修改门店名称"]').setValue(true)
    await wrapper.get('#manager-store-storeName').setValue('指定名称')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith({ storeName: '指定名称' }, expect.any(AbortSignal))
  })
  it('无上传码仍可清除原图，只提交图片null', async () => {
    const { wrapper } = await panel(['manager:select', 'manager:store:update'])
    expect(wrapper.findComponent({ name: 'ImageUploadField' }).exists()).toBe(false)
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '清除门店图片')!
      .trigger('click')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).toHaveBeenCalledWith({ storeImageUrl: null }, expect.any(AbortSignal))
  })
  it('上传等待时不保存，刷新更换表单键使旧上传不能附着新表单', async () => {
    const { wrapper } = await panel()
    const upload = wrapper.getComponent({ name: 'ImageUploadField' })
    const previousKey = upload.props('formKey')
    upload.vm.$emit('busy-change', true)
    await wrapper.get('#manager-store-storeName').setValue('更新门店')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    upload.vm.$emit('busy-change', false)
    await wrapper.get('.panel-heading button').trigger('click')
    await flushPromises()
    expect(wrapper.getComponent({ name: 'ImageUploadField' }).props('formKey')).not.toBe(
      previousKey,
    )
  })
  it('capture同步换号和发送前撤权均不发送旧草稿', async () => {
    const { wrapper, session } = await panel()
    await wrapper.get('#manager-store-storeName').setValue('旧账号草稿')
    vi.spyOn(session, 'capture').mockImplementationOnce(() => {
      session.generation++
      session.user.userId = 22
      session.token = 'next-synthetic-token'
      return { generation: session.generation, token: session.token }
    })
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    await wrapper.get('#manager-store-storeName').setValue('新账号草稿')
    const pending = wrapper.get('form').trigger('submit')
    session.permissions = ['manager:select']
    await pending
    await flushPromises()
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.find('form').exists()).toBe(false)
    expect(session.authenticated).toBe(true)
  })
  it('重复提交只发一次，卸载后隔离晚到成功与刷新', async () => {
    let finish!: (result: Store) => void
    mocks.update.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    const { wrapper } = await panel()
    await wrapper.get('#manager-store-storeName').setValue('新名称')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    await wrapper.get('form').trigger('submit')
    expect(mocks.update).toHaveBeenCalledTimes(1)
    const signal = mocks.update.mock.calls[0]![1] as AbortSignal
    wrapper.unmount()
    expect(signal.aborted).toBe(true)
    finish({ ...store, storeName: '晚到新名称' })
    await flushPromises()
    expect(mocks.get).toHaveBeenCalledTimes(1)
  })
  it('撤销后重新授予写码会重新读取可信资料恢复表单', async () => {
    const { wrapper, session } = await panel()
    await wrapper.get('#manager-store-storeName').setValue('未提交旧草稿')
    session.permissions = ['manager:select']
    await flushPromises()
    session.permissions = all
    await flushPromises()
    expect((wrapper.get('#manager-store-storeName').element as HTMLInputElement).value).toBe(
      '合成本店',
    )
    expect((wrapper.get('#manager-store-storeName').element as HTMLInputElement).disabled).toBe(
      false,
    )
    expect(mocks.get).toHaveBeenCalledTimes(2)
  })
  it('403保留登录及草稿，显示实际错误，不伪报保存成功', async () => {
    mocks.update.mockRejectedValueOnce(new ApiError(403, '门店归属已变化'))
    const { wrapper, session } = await panel()
    await wrapper.get('#manager-store-storeName').setValue('待保存名称')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('门店归属已变化')
    expect(wrapper.text()).not.toContain('本店信息已保存。')
    expect((wrapper.get('#manager-store-storeName').element as HTMLInputElement).value).toBe(
      '待保存名称',
    )
    expect(session.token).toBe('synthetic-token')
  })
})

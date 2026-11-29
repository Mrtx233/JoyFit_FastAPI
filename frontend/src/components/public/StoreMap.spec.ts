import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import StoreMap from './StoreMap.vue'
import { loadMapSdk } from './mapLoader'
import type { MapSdk } from './mapLoader'
import { deferred, makeStore } from './fixtures'
vi.mock('./mapLoader', () => ({ loadMapSdk: vi.fn() }))
beforeEach(() => {
  vi.mocked(loadMapSdk).mockReset()
  vi.unstubAllEnvs()
})
describe('门店地图降级与生命周期', () => {
  it('未配置公开地图key不访问外网，仍显示坐标和文字降级', async () => {
    vi.stubEnv('VITE_AMAP_JS_KEY', '')
    const wrapper = mount(StoreMap, { props: { stores: [makeStore()] } })
    await flushPromises()
    expect(loadMapSdk).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('地图暂不可用')
    expect(wrapper.text()).toContain('门店地址、营业时间与联系方式')
    expect(wrapper.text()).toContain('121.4737, 31.2304')
    wrapper.unmount()
  })
  it('地图网络失败保留门店信息并可重试', async () => {
    vi.stubEnv('VITE_AMAP_JS_KEY', 'synthetic-browser-key')
    vi.mocked(loadMapSdk).mockRejectedValue(new Error('synthetic error'))
    const wrapper = mount(StoreMap, { props: { stores: [makeStore()] } })
    await flushPromises()
    expect(wrapper.text()).toContain('地图加载失败')
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(loadMapSdk).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('合成门店1')
    wrapper.unmount()
  })
  it('坐标无效时不创建地图，不把空值当作零点', async () => {
    vi.stubEnv('VITE_AMAP_JS_KEY', 'synthetic-browser-key')
    const wrapper = mount(StoreMap, {
      props: { stores: [{ ...makeStore(), storeLng: null, storeLat: null }] },
    })
    await flushPromises()
    expect(loadMapSdk).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('未提供有效坐标')
    wrapper.unmount()
  })
  it('异步SDK晚到不创建已卸载地图，当前地图卸载准确销毁', async () => {
    vi.stubEnv('VITE_AMAP_JS_KEY', 'synthetic-browser-key')
    const pending = deferred<MapSdk>()
    const created = vi.fn()
    const destroy = vi.fn()
    const add = vi.fn()
    const sdk: MapSdk = {
      Map: class {
        constructor(element: HTMLElement) {
          expect(element.classList.contains('hidden')).toBe(false)
          created()
        }
        destroy = destroy
        add = add
      },
      Marker: class {},
    }
    vi.mocked(loadMapSdk).mockReturnValueOnce(pending.promise)
    const old = mount(StoreMap, { props: { stores: [makeStore()] } })
    old.unmount()
    pending.resolve(sdk)
    await flushPromises()
    expect(created).not.toHaveBeenCalled()
    vi.mocked(loadMapSdk).mockResolvedValueOnce(sdk)
    const current = mount(StoreMap, { props: { stores: [makeStore()] } })
    await flushPromises()
    expect(created).toHaveBeenCalledOnce()
    expect(add).toHaveBeenCalledOnce()
    current.unmount()
    expect(destroy).toHaveBeenCalledOnce()
  })
})

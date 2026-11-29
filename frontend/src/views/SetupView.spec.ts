import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getLiveHealth, getReadyHealth } from '../api/health'
import type { HealthResponse } from '../types/api'
import SetupView from './SetupView.vue'

vi.mock('../api/health', () => ({ getLiveHealth: vi.fn(), getReadyHealth: vi.fn() }))

const live: HealthResponse = {
  httpStatus: 200,
  envelope: {
    code: 200,
    message: '操作成功',
    data: { status: 'ok' },
    timestamp: '2026-11-27T04:00:00Z',
  },
}
const ready: HealthResponse = {
  httpStatus: 503,
  envelope: {
    code: 503,
    message: '服务暂不可用',
    data: { status: 'notReady' },
    timestamp: '2026-11-27T04:00:00Z',
  },
}
const wrappers: VueWrapper[] = []

function mountView() {
  const wrapper = mount(SetupView, { global: { plugins: [createPinia()] } })
  wrappers.push(wrapper)
  return wrapper
}

describe('步骤16保留的健康页面（Vue Test Utils，接口Mock）', () => {
  beforeEach(() => {
    vi.mocked(getLiveHealth).mockReset().mockResolvedValue(live)
    vi.mocked(getReadyHealth).mockReset().mockResolvedValue(ready)
  })
  afterEach(() => wrappers.splice(0).forEach((wrapper) => wrapper.unmount()))

  it('显示真实契约中的存活和未就绪状态，并明确尚无业务', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.text()).toContain('本阶段提供路由、会话与通用交互基础')
    expect(wrapper.find('[data-state="healthy"]').text()).toContain('HTTP 200 · ok')
    expect(wrapper.find('[data-state="notReady"]').text()).toContain('HTTP 503 · notReady')
    expect(wrapper.find('[data-state="notReady"]').text()).toContain('尚未就绪')
    expect(wrapper.findAll('button')).toHaveLength(1)
  })

  it('请求失败显示失败，重新检查可以恢复，不显示伪造健康值', async () => {
    vi.mocked(getLiveHealth).mockRejectedValueOnce(new Error('network unavailable'))
    vi.mocked(getReadyHealth).mockRejectedValueOnce(new Error('network unavailable'))
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.findAll('[data-state="error"]')).toHaveLength(2)
    expect(wrapper.findAll('.response-detail')).toHaveLength(0)
    await wrapper.get('[data-testid="refresh-health"]').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('[data-state="error"]')).toHaveLength(0)
    expect(wrapper.find('[data-state="healthy"]').text()).toContain('HTTP 200')
  })

  it('检查期间禁用重复提交，单个接口失败不遮住另一个成功结果', async () => {
    let resolveLive: ((response: HealthResponse) => void) | undefined
    vi.mocked(getLiveHealth).mockReturnValueOnce(
      new Promise<HealthResponse>((resolve) => {
        resolveLive = resolve
      }),
    )
    vi.mocked(getReadyHealth).mockRejectedValueOnce(new Error('network unavailable'))
    const wrapper = mountView()
    await nextTick()
    const button = wrapper.get('[data-testid="refresh-health"]')
    expect(button.attributes('disabled')).toBeDefined()
    await button.trigger('click')
    expect(getLiveHealth).toHaveBeenCalledTimes(1)
    expect(getReadyHealth).toHaveBeenCalledTimes(1)
    resolveLive?.(live)
    await flushPromises()
    expect(button.attributes('disabled')).toBeUndefined()
    expect(wrapper.findAll('[data-state="healthy"]')).toHaveLength(1)
    expect(wrapper.findAll('[data-state="error"]')).toHaveLength(1)
  })
})

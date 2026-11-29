import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import SessionView from './SessionView.vue'
import { LogoutUnconfirmedError } from '../stores/session'
import type * as SessionModule from '../stores/session'
import { ApiError } from '../api/http'

const holder = vi.hoisted(() => ({ current: null as unknown }))
vi.mock('../stores/session', async (importOriginal) => ({
  ...(await importOriginal<typeof SessionModule>()),
  useSessionStore: () => holder.current,
}))

interface ViewStore {
  generation: number
  phase: string
  user: {
    userId: number
    roleId: number
    username: string
    realName: string | null
    status: number
  } | null
  permissions: string[]
  capture(): { generation: number; token: string | null }
  isCurrent(snapshot: { generation: number }): boolean
  ensureReady(): Promise<void>
  reload(): Promise<void>
  logout(): Promise<void>
}
let store: ViewStore
beforeEach(() => {
  store = reactive({
    generation: 1,
    phase: 'anonymous',
    user: null,
    permissions: [],
    capture() {
      return {
        generation: this.generation,
        token: this.phase === 'anonymous' ? null : 'opaque-test-token',
      }
    },
    isCurrent(snapshot) {
      return snapshot.generation === this.generation
    },
    ensureReady: vi.fn().mockResolvedValue(undefined),
    reload: vi.fn().mockResolvedValue(undefined),
    logout: vi.fn().mockResolvedValue(undefined),
  })
  holder.current = store
})

async function page(query = '') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/session', component: SessionView },
      { path: '/', component: { template: '<div />' } },
      { path: '/coach', component: { template: '<div />' } },
    ],
  })
  await router.push('/session' + query)
  await router.isReady()
  const wrapper = mount(SessionView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('SessionView', () => {
  it('presents anonymous and unavailable states honestly with retry', async () => {
    const wrapper = await page()
    expect(wrapper.text()).toContain('当前未登录')
    expect(wrapper.get('a[href="/login"]').text()).toBe('前往登录')
    store.phase = 'unavailable'
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).toContain('受限页面保持关闭')
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '重新核验')!
      .trigger('click')
    await flushPromises()
    expect(store.reload).toHaveBeenCalledTimes(1)
  })
  it('renders only server-verified account identity and a safe continuation', async () => {
    store.phase = 'authenticated'
    store.user = {
      userId: 5,
      roleId: 4,
      username: '<script>text</script>',
      realName: null,
      status: 1,
    }
    const wrapper = await page('?redirect=https://evil.invalid')
    expect(wrapper.get('h2').text()).toBe('<script>text</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.get('a[href="/coach"]').text()).toBe('进入已授权入口')
    expect(wrapper.text()).toContain('教练')
  })
  it('does not label another role entry as an authorized continuation', async () => {
    store.phase = 'authenticated'
    store.user = { userId: 5, roleId: 4, username: 'synthetic', realName: null, status: 1 }
    const wrapper = await page('?redirect=/admin')
    expect(wrapper.get('a[href="/coach"]').text()).toBe('进入已授权入口')
    expect(wrapper.find('a[href="/admin"]').exists()).toBe(false)
  })
  it('locks retry before its first await so immediate double-click sends once', async () => {
    let release!: () => void
    store.reload = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          release = resolve
        }),
    )
    const wrapper = await page()
    const button = wrapper.findAll('button').find((item) => item.text() === '重新核验')!
    void button.trigger('click')
    void button.trigger('click')
    expect(store.reload).toHaveBeenCalledTimes(1)
    release()
    await flushPromises()
    expect(button.attributes('disabled')).toBeUndefined()
  })
  it.each([1, 2])(
    'distinguishes local exit after %s transitions from unconfirmed server revocation',
    async (transitions) => {
      store.phase = 'authenticated'
      store.user = { userId: 5, roleId: 4, username: 'synthetic', realName: null, status: 1 }
      store.logout = vi.fn(async () => {
        store.user = null
        store.phase = 'anonymous'
        store.generation += transitions
        throw new LogoutUnconfirmedError(new ApiError(0), {
          generation: store.generation,
          token: null,
        })
      })
      const wrapper = await page()
      await wrapper
        .findAll('button')
        .find((item) => item.text() === '退出当前会话')!
        .trigger('click')
      await flushPromises()
      expect(wrapper.text()).toContain('本地已退出，服务端注销未确认')
    },
  )
  it('does not write an old logout error after a different account logged in and out', async () => {
    store.phase = 'authenticated'
    store.user = { userId: 5, roleId: 4, username: 'old-account', realName: null, status: 1 }
    let reject!: (reason: Error) => void
    store.logout = vi.fn(
      () =>
        new Promise<void>((_, failure) => {
          reject = failure
        }),
    )
    const wrapper = await page()
    await wrapper
      .findAll('button')
      .find((item) => item.text() === '退出当前会话')!
      .trigger('click')
    store.generation += 2
    store.user = null
    store.phase = 'anonymous'
    reject(new LogoutUnconfirmedError(new ApiError(0), { generation: 2, token: null }))
    await flushPromises()
    expect(wrapper.text()).not.toContain('本地已退出，服务端注销未确认')
  })
  it('does not display an old-account logout failure over a new logged-in identity', async () => {
    store.phase = 'authenticated'
    store.user = { userId: 5, roleId: 4, username: 'old-account', realName: null, status: 1 }
    let reject!: (reason: Error) => void
    store.logout = vi.fn(
      () =>
        new Promise<void>((_, failure) => {
          reject = failure
        }),
    )
    const wrapper = await page()
    await wrapper
      .findAll('button')
      .find((item) => item.text() === '退出当前会话')!
      .trigger('click')
    store.generation++
    store.user = { userId: 6, roleId: 4, username: 'new-account', realName: null, status: 1 }
    reject(new LogoutUnconfirmedError(new ApiError(0), null))
    await flushPromises()
    expect(wrapper.text()).toContain('new-account')
    expect(wrapper.text()).not.toContain('服务端注销未确认')
  })
})

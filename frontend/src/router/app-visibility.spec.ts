import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../App.vue'

const holder = vi.hoisted(() => ({ current: null as unknown }))
vi.mock('../stores/session', () => ({ useSessionStore: () => holder.current }))

interface AppStore {
  generation: number
  phase: string
  user: { roleId: number; status: number } | null
  permissions: string[]
  capture(): { generation: number; token: string }
  isCurrent(snapshot: { generation: number }): boolean
  ensureReady(): Promise<void>
}
let store: AppStore
beforeEach(() => {
  store = reactive({
    generation: 1,
    phase: 'authenticated',
    user: { roleId: 1, status: 1 },
    permissions: ['admin:select'],
    capture() {
      return { generation: this.generation, token: 'opaque-test-token' }
    },
    isCurrent(snapshot) {
      return snapshot.generation === this.generation
    },
    ensureReady: vi.fn().mockResolvedValue(undefined),
  })
  holder.current = store
})

async function app() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>公开服务</p>' } },
      {
        path: '/admin',
        component: { template: '<p>受限管理员内容</p>' },
        meta: { requiresAuth: true, roles: [1], permissions: ['admin:select'] },
      },
      { path: '/session', component: { template: '<p>恢复会话</p>' } },
      { path: '/forbidden', component: { template: '<p>无权访问</p>' } },
    ],
  })
  await router.push('/admin')
  await router.isReady()
  const wrapper = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

describe('currently visible protected route', () => {
  it('removes sensitive content while a changed session is being restored', async () => {
    const { wrapper, router } = await app()
    expect(wrapper.text()).toContain('受限管理员内容')
    let finish!: () => void
    const flight = new Promise<void>((resolve) => {
      finish = resolve
    })
    store.ensureReady = vi.fn(() => (store.phase === 'restoring' ? flight : Promise.resolve()))
    store.generation++
    store.phase = 'restoring'
    store.user = null
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).not.toContain('受限管理员内容')
    store.phase = 'anonymous'
    finish()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/session')
  })
  it('reacts to a same-route role/permission change without clearing the new session', async () => {
    const { wrapper, router } = await app()
    store.generation++
    store.user = { roleId: 3, status: 1 }
    store.permissions = []
    await flushPromises()
    expect(wrapper.text()).not.toContain('受限管理员内容')
    expect(router.currentRoute.value.path).toBe('/forbidden')
    expect(store.user.roleId).toBe(3)
    expect(store.phase).toBe('authenticated')
  })
})

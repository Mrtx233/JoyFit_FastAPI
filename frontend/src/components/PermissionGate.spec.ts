import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import PermissionGate from './PermissionGate.vue'

const holder = vi.hoisted(() => ({ current: null as unknown }))
vi.mock('../stores/session', () => ({ useSessionStore: () => holder.current }))

let store: { phase: string; user: { roleId: number; status: number } | null; permissions: string[] }
beforeEach(() => {
  store = reactive({
    phase: 'authenticated',
    user: { roleId: 1, status: 1 },
    permissions: ['admin:users:update'],
  })
  holder.current = store
})

function gate(props = {}) {
  return mount(PermissionGate, {
    props,
    slots: { default: '<button>编辑账号</button>', fallback: '<span>无此权限</span>' },
  })
}

describe('PermissionGate', () => {
  it('requires exact codes, no implicit administrator read or delete grant', () => {
    expect(
      gate({ permissions: ['admin:content:delete'] })
        .find('button')
        .exists(),
    ).toBe(false)
    expect(
      gate({ roles: [1], permissions: ['admin:users:update'] })
        .find('button')
        .exists(),
    ).toBe(true)
  })
  it('combines roles with an explicit any or all permission rule', () => {
    expect(gate({ roles: [2], permissions: ['admin:users:update'] }).text()).toBe('无此权限')
    expect(
      gate({ permissions: ['admin:select', 'admin:users:update'], mode: 'any' })
        .find('button')
        .exists(),
    ).toBe(true)
    expect(gate({ permissions: ['admin:select', 'admin:users:update'], mode: 'all' }).text()).toBe(
      '无此权限',
    )
  })
  it('removes old-account content immediately on identity/permission changes', async () => {
    const wrapper = gate({ permissions: ['admin:users:update'] })
    expect(wrapper.find('button').exists()).toBe(true)
    store.permissions = []
    await wrapper.vm.$nextTick()
    expect(wrapper.find('button').exists()).toBe(false)
    store.permissions = ['admin:users:update']
    store.phase = 'restoring'
    await wrapper.vm.$nextTick()
    expect(wrapper.find('button').exists()).toBe(false)
  })
})

/* eslint-disable vue/one-component-per-file -- 本文件组合多个隔离组件夹具验证状态保留。 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, reactive, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import PageState from './PageState.vue'
import AppPagination from './AppPagination.vue'
import SafeImage from './SafeImage.vue'
import ImageUploadField from './ImageUploadField.vue'
import { uploadImage } from '../api/uploads'
import type { UploadImage } from '../types/upload'

let session: ReturnType<typeof fakeSession>
function fakeSession() {
  const state = reactive({ generation: 0, token: 'a' as string | null })
  return Object.assign(state, {
    capture: () => ({ generation: state.generation, token: state.token }),
    isCurrent: (snapshot: { generation: number; token: string | null }) =>
      snapshot.generation === state.generation && snapshot.token === state.token,
  })
}
vi.mock('../stores/session', () => ({ useSessionStore: () => session }))
vi.mock('../api/uploads', () => ({ uploadImage: vi.fn() }))
beforeEach(() => {
  session = fakeSession()
  vi.clearAllMocks()
})

const PaginationStub = defineComponent({
  name: 'ElPagination',
  props: {
    currentPage: { type: Number, required: true },
    pageSize: { type: Number, required: true },
    total: { type: Number, required: true },
    pageSizes: { type: Array, required: true },
    disabled: { type: Boolean, default: false },
  },
  emits: ['update:current-page', 'update:page-size'],
  setup: () => () => h('div'),
})

describe('通用状态与分页组件', () => {
  it('加载/错误/空状态明确，失败不销毁表单草稿，重试事件真实发出', async () => {
    const DraftForm = defineComponent({
      setup() {
        const draft = ref('原文')
        return () =>
          h('input', {
            'aria-label': '草稿',
            value: draft.value,
            onInput: (event: Event) => {
              draft.value = (event.target as HTMLInputElement).value
            },
          })
      },
    })
    const wrapper = mount(PageState, { slots: { default: () => h(DraftForm) } })
    await wrapper.get('input').setValue('失败后仍保留')
    await wrapper.setProps({ loading: true })
    expect(wrapper.get('[role="status"]').text()).toBe('正在加载…')
    await wrapper.setProps({ loading: false, error: '<img onerror="alert(1)">' })
    expect(wrapper.get('[role="alert"]').text()).toContain('<img')
    expect(wrapper.find('img').exists()).toBe(false)
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
    await wrapper.setProps({ error: null })
    expect((wrapper.get('input').element as HTMLInputElement).value).toBe('失败后仍保留')
    await wrapper.setProps({ empty: true })
    expect(wrapper.get('[role="status"]').text()).toBe('暂无数据')
    wrapper.unmount()
  })

  it('分页事件携带真实page/size，改size重置第一页，不切前端数组', () => {
    const wrapper = mount(AppPagination, {
      props: { page: 2, size: 10, total: 42 },
      global: { stubs: { ElPagination: PaginationStub } },
    })
    const pager = wrapper.findComponent(PaginationStub)
    pager.vm.$emit('update:current-page', 3)
    pager.vm.$emit('update:page-size', 20)
    expect(wrapper.emitted('change')).toEqual([[{ page: 3, size: 10 }], [{ page: 1, size: 20 }]])
    expect(wrapper.emitted('update:page')).toEqual([[3], [1]])
    expect(wrapper.emitted('update:size')).toEqual([[20]])
    wrapper.unmount()
  })

  it('禁用状态或非法页码/size不发出请求事件', async () => {
    const wrapper = mount(AppPagination, {
      props: { page: 1, size: 10, total: 0 },
      global: { stubs: { ElPagination: PaginationStub } },
    })
    const pager = wrapper.findComponent(PaginationStub)
    pager.vm.$emit('update:current-page', 0)
    pager.vm.$emit('update:page-size', 201)
    expect(wrapper.emitted('change')).toBeUndefined()
    await wrapper.setProps({ disabled: true })
    pager.vm.$emit('update:current-page', 2)
    expect(wrapper.emitted('change')).toBeUndefined()
    wrapper.unmount()
  })
})

describe('SafeImage', () => {
  it('真实读取失败才切换缺图回退，换图后重新尝试', async () => {
    const wrapper = mount(SafeImage, { props: { src: '/uploads/avatar/first.png', alt: '头像' } })
    expect(wrapper.get('img').attributes('referrerpolicy')).toBe('no-referrer')
    await wrapper.get('img').trigger('error')
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.get('[role="img"]').attributes('aria-label')).toBe('头像暂不可用')
    await wrapper.setProps({ src: '/uploads/avatar/second.png' })
    expect(wrapper.get('img').attributes('src')).toBe('/uploads/avatar/second.png')
    wrapper.unmount()
  })

  it.each([
    'javascript:alert(1)',
    'data:image/svg+xml,test',
    '//foreign.invalid/x.png',
    'https://user:password@example.invalid/x.png',
    '/\\foreign.invalid/x.png',
  ])('不加载危险图片地址%s', (src) => {
    const wrapper = mount(SafeImage, { props: { src } })
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toBe('暂无图片')
    wrapper.unmount()
  })
})

describe('ImageUploadField', () => {
  it('上传中输出busy事件，成功更新绑定但明确仍需保存表单', async () => {
    let resolve!: (value: UploadImage) => void
    vi.mocked(uploadImage).mockReturnValueOnce(
      new Promise<UploadImage>((yes) => {
        resolve = yes
      }),
    )
    const wrapper = mount(ImageUploadField, {
      props: { modelValue: '/avatar/original.png', formKey: 'avatar-a' },
    })
    const input = wrapper.get('input')
    Object.defineProperty(input.element, 'files', {
      value: [new File(['synthetic'], 'x.png', { type: 'image/png' })],
    })
    await input.trigger('change')
    expect(input.attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('上传成功后仍需保存表单')
    expect(wrapper.emitted('busy-change')).toEqual([[false], [true]])
    resolve({
      imageId: 'new.png',
      url: '/uploads/avatar/new.png',
      contentType: 'image/png',
      width: 2,
      height: 2,
      size: 2,
    })
    await flushPromises()
    expect(wrapper.emitted('update:modelValue')).toEqual([['/uploads/avatar/new.png']])
    expect(wrapper.emitted('busy-change')?.at(-1)).toEqual([false])
    wrapper.unmount()
  })

  it('表单关闭/换资源后晚到上传不会发出绑定事件', async () => {
    let resolve!: (value: UploadImage) => void
    vi.mocked(uploadImage).mockReturnValueOnce(
      new Promise<UploadImage>((yes) => {
        resolve = yes
      }),
    )
    const wrapper = mount(ImageUploadField, {
      props: { modelValue: '/avatar/original.png', formKey: 'avatar-a' },
    })
    const input = wrapper.get('input')
    Object.defineProperty(input.element, 'files', {
      value: [new File(['synthetic'], 'x.png', { type: 'image/png' })],
    })
    await input.trigger('change')
    await wrapper.setProps({ formKey: 'avatar-b', active: false })
    resolve({
      imageId: 'old.png',
      url: '/uploads/avatar/old.png',
      contentType: 'image/png',
      width: 2,
      height: 2,
      size: 2,
    })
    await flushPromises()
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(wrapper.get('img').attributes('src')).toBe('/avatar/original.png')
    wrapper.unmount()
  })
})

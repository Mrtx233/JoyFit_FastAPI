<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import ImageUploadField from '../../components/ImageUploadField.vue'
import SafeImage from '../../components/SafeImage.vue'
import PageState from '../../components/PageState.vue'
import { getManagerStore, updateManagerStore } from '../../api/manager'
import { storeTypeLabel } from '../../api/public'
import type { ManagerStorePatch } from '../../api/manager'
import { StaleSessionError } from '../../api/http'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { useSubmitLock } from '../../composables/useSubmitLock'
import { useSessionStore } from '../../stores/session'
import type { Store } from '../../types/public'

type Key = keyof ManagerStorePatch
type BasicKey = Exclude<Key, 'storeImageUrl' | 'storeLng' | 'storeLat'>
const fields: { key: BasicKey; label: string; kind?: 'type' | 'status' | 'long'; max: number }[] = [
  { key: 'storeName', label: '门店名称', max: 64 },
  { key: 'storeType', label: '门店类型', kind: 'type', max: 1 },
  { key: 'city', label: '城市', max: 64 },
  { key: 'district', label: '区县', max: 64 },
  { key: 'address', label: '地址', max: 255 },
  { key: 'storePhone', label: '门店电话', max: 20 },
  { key: 'businessHours', label: '营业时间', max: 64 },
  { key: 'isOperating', label: '营业状态', kind: 'status', max: 1 },
  { key: 'storeIntroduction', label: '门店简介', kind: 'long', max: 20000 },
]
const emptyDraft = () => ({
  storeName: '',
  storeType: '',
  city: '',
  district: '',
  address: '',
  storePhone: '',
  businessHours: '',
  isOperating: '',
  storeIntroduction: '',
  storeLng: '',
  storeLat: '',
  storeImageUrl: null as string | null,
})
const session = useSessionStore()
const manager = computed(() => session.authenticated && session.user?.roleId === 2)
const readable = computed(() => manager.value && session.permissions.includes('manager:select'))
const writable = computed(
  () => manager.value && session.permissions.includes('manager:store:update'),
)
const reader = useLatestRequest<Store>()
const draft = reactive(emptyDraft())
const baseline = ref<ReturnType<typeof emptyDraft> | null>(null)
const selected = reactive<Partial<Record<Key, boolean>>>({})
const manual = ref(!readable.value)
const formKey = ref(0)
const uploading = ref(false)
const notice = ref('')
const canEdit = computed(
  () =>
    writable.value &&
    !reader.loading.value &&
    (manual.value || (!reader.error.value && baseline.value !== null)),
)
const canUpload = computed(() => canEdit.value && session.permissions.includes('profile:upload'))
const save = useSubmitLock(() => `${session.user?.userId}:${formKey.value}`, uploading)
const storeDetails = computed(() => {
  const store = reader.data.value
  if (!store) return []
  return fields.map((field) => ({
    label: field.label,
    value:
      field.kind === 'type'
        ? storeTypeLabel(store.storeType)
        : field.kind === 'status'
          ? store.isOperating === 1
            ? '营业中'
            : '暂停营业'
          : (store[field.key] ?? '未设置'),
  }))
})

function sync(store: Store) {
  for (const field of fields)
    draft[field.key] = store[field.key] === null ? '' : String(store[field.key])
  draft.storeLng = store.storeLng === null ? '' : String(store.storeLng)
  draft.storeLat = store.storeLat === null ? '' : String(store.storeLat)
  draft.storeImageUrl = store.storeImageUrl
  baseline.value = { ...draft }
  for (const key of Object.keys(selected) as Key[]) delete selected[key]
}
function clear() {
  Object.assign(draft, emptyDraft())
  baseline.value = null
  for (const key of Object.keys(selected) as Key[]) delete selected[key]
  notice.value = ''
}
async function load() {
  const key = ++formKey.value
  const origin = session.generation
  clear()
  manual.value = !readable.value
  if (!readable.value) {
    reader.reset()
    return
  }
  const result = await reader.run((signal) => {
    if (!readable.value || session.generation !== origin) throw new StaleSessionError()
    return getManagerStore(signal)
  })
  if (
    result &&
    readable.value &&
    key === formKey.value &&
    origin === session.generation &&
    reader.data.value === result
  )
    sync(result)
}
function useManual() {
  formKey.value++
  reader.reset()
  clear()
  manual.value = true
}
function enabled(key: Key) {
  return canEdit.value && !save.pending.value && (!manual.value || selected[key] === true)
}
function patch() {
  const output: Record<string, string | number | null> = {}
  for (const field of fields) {
    const value = draft[field.key]
    if (manual.value ? !selected[field.key] : value === baseline.value?.[field.key]) continue
    if (field.kind === 'type' || field.kind === 'status') output[field.key] = Number(value)
    else output[field.key] = field.key === 'storeName' ? value.trim() : value.trim() || null
  }
  if (manual.value ? selected.storeImageUrl : draft.storeImageUrl !== baseline.value?.storeImageUrl)
    output.storeImageUrl = draft.storeImageUrl
  if (
    manual.value
      ? selected.storeLng
      : draft.storeLng !== baseline.value?.storeLng || draft.storeLat !== baseline.value?.storeLat
  ) {
    output.storeLng = draft.storeLng.trim() === '' ? null : Number(draft.storeLng)
    output.storeLat = draft.storeLat.trim() === '' ? null : Number(draft.storeLat)
  }
  return output as ManagerStorePatch
}
function validate(input: ManagerStorePatch) {
  if (!Object.keys(input).length) return '请选择并填写需要修改的字段。'
  if (input.storeName !== undefined && !input.storeName) return '门店名称不能为空。'
  for (const field of fields) {
    const value = input[field.key]
    if (typeof value === 'string' && [...value].length > field.max)
      return `${field.label}超过允许长度。`
  }
  if (input.storeType !== undefined && ![1, 2].includes(input.storeType))
    return '请选择有效门店类型。'
  if (
    input.isOperating !== undefined &&
    (draft.isOperating === '' || ![0, 1].includes(input.isOperating))
  )
    return '请选择有效营业状态。'
  if ('storeLng' in input) {
    if ((input.storeLng === null) !== (input.storeLat === null))
      return '经纬度必须一起填写或一起清空。'
    for (const [value, limit] of [
      [input.storeLng, 180],
      [input.storeLat, 90],
    ] as const) {
      if (
        value !== null &&
        (value === undefined || !Number.isFinite(value) || Math.abs(value) > limit)
      )
        return '经纬度超出有效范围。'
    }
    if (
      [draft.storeLng, draft.storeLat].some(
        (value) => value && !/^-?\d+(?:\.\d{1,6})?$/.test(value),
      )
    )
      return '坐标最多保留6位小数。'
  }
  return ''
}
async function submit() {
  const origin = session.generation
  const key = formKey.value
  const snapshot = session.capture()
  const current = () =>
    session.isCurrent(snapshot) &&
    origin === session.generation &&
    key === formKey.value &&
    canEdit.value &&
    !uploading.value
  if (!current()) return
  const input = patch()
  const error = validate(input)
  if (error) {
    save.error.value = error
    return
  }
  const result = await save.run(
    (signal) => {
      if (!current()) throw new StaleSessionError()
      return updateManagerStore(input, signal)
    },
    { validate: current },
  )
  if (!result || !current()) return
  reader.data.value = result
  sync(result)
  manual.value = false
  formKey.value++
  notice.value = '本店信息已保存。'
}
function clearImage() {
  if (!canEdit.value || save.pending.value || uploading.value) return
  draft.storeImageUrl = null
  selected.storeImageUrl = true
}
watch(
  () => session.generation,
  () => {
    void load()
  },
  { flush: 'post' },
)
watch(readable, () => {
  void load()
})
watch(
  writable,
  (allowed) => {
    if (!allowed) {
      save.cancel()
      formKey.value++
      clear()
    } else void load()
  },
  { flush: 'sync' },
)
onMounted(() => {
  void load()
})
</script>

<template>
  <section class="manager-panel" aria-labelledby="manager-store-heading">
    <header class="panel-heading">
      <div>
        <p class="eyebrow">YOUR HOME CLUB</p>
        <h2 id="manager-store-heading">本店信息</h2>
      </div>
      <button
        v-if="readable"
        class="quiet-button"
        type="button"
        :disabled="reader.loading.value || save.pending.value"
        @click="load"
      >
        刷新本店信息
      </button>
    </header>
    <p class="scope-note">门店归属由服务器确定；省份归属仅由管理员维护。</p>
    <PageState
      v-if="readable && !manual"
      :loading="reader.loading.value"
      :error="reader.error.value"
      @retry="load"
      ><p v-if="reader.data.value">
        当前门店：{{ reader.data.value.storeName }} · {{ reader.data.value.provinceName }}
      </p>
      <section v-if="reader.data.value && !writable" aria-label="只读本店资料">
        <SafeImage :src="reader.data.value.storeImageUrl" alt="本店图片" class="store-image" />
        <dl class="store-details">
          <div v-for="item in storeDetails" :key="item.label">
            <dt>{{ item.label }}</dt>
            <dd>{{ item.value }}</dd>
          </div>
          <div>
            <dt>省份</dt>
            <dd>{{ reader.data.value.provinceName }}</dd>
          </div>
          <div>
            <dt>经纬度</dt>
            <dd>
              {{ reader.data.value.storeLng ?? '未设置' }} /
              {{ reader.data.value.storeLat ?? '未设置' }}
            </dd>
          </div>
        </dl>
      </section></PageState
    >
    <p v-if="manual" class="scope-note" role="status">
      当前为指定字段提交模式：仅提交勾选字段，空值代表明确清空；未勾选的原值保持不变。
    </p>
    <button
      v-if="writable && readable && reader.error.value && !manual"
      class="quiet-button"
      type="button"
      @click="useManual"
    >
      改为仅提交指定字段
    </button>
    <p v-if="!writable" class="scope-note">当前授权不包含本店信息修改。</p>
    <form
      v-if="writable"
      class="manager-form"
      data-testid="manager-store-form"
      @submit.prevent="submit"
    >
      <div class="form-grid">
        <label
          v-for="field in fields"
          :key="field.key"
          class="field"
          :for="`manager-store-${field.key}`"
        >
          <span>{{ field.label }}</span><span v-if="manual" class="field-check"
            ><input
              v-model="selected[field.key]"
              type="checkbox"
              :aria-label="`修改${field.label}`"
              :disabled="!canEdit || save.pending.value"
            />
            修改此字段</span
          >
          <select
            v-if="field.kind === 'type' || field.kind === 'status'"
            :id="`manager-store-${field.key}`"
            v-model="draft[field.key]"
            :disabled="!enabled(field.key)"
          >
            <option value="">请选择</option>
            <template v-if="field.kind === 'type'"
              ><option value="1">{{ storeTypeLabel(1) }}</option>
              <option value="2">{{ storeTypeLabel(2) }}</option></template
            ><template v-else
              ><option value="1">营业中</option>
              <option value="0">暂停营业</option></template
            >
          </select>
          <textarea
            v-else-if="field.kind === 'long'"
            :id="`manager-store-${field.key}`"
            v-model="draft[field.key]"
            rows="4"
            :disabled="!enabled(field.key)"
          />
          <input
            v-else
            :id="`manager-store-${field.key}`"
            v-model="draft[field.key]"
            :disabled="!enabled(field.key)"
          />
        </label>
      </div>
      <label v-if="manual" class="field-check"
        ><input
          v-model="selected.storeLng"
          type="checkbox"
          :disabled="!canEdit || save.pending.value"
        />
        修改门店坐标</label
      >
      <div class="form-grid">
        <label class="field" for="manager-store-storeLng"
          >经度<input
            id="manager-store-storeLng"
            v-model="draft.storeLng"
            inputmode="decimal"
            :disabled="!enabled('storeLng')" /></label
        ><label class="field" for="manager-store-storeLat"
          >纬度<input
            id="manager-store-storeLat"
            v-model="draft.storeLat"
            inputmode="decimal"
            :disabled="!enabled('storeLng')"
        /></label>
      </div>
      <label v-if="manual" class="field-check"
        ><input
          v-model="selected.storeImageUrl"
          type="checkbox"
          :disabled="!canEdit || save.pending.value"
        />
        修改门店图片</label
      >
      <ImageUploadField
        v-if="canUpload"
        v-model="draft.storeImageUrl"
        :form-key="`${session.generation}:${formKey}`"
        :disabled="save.pending.value || (manual && !selected.storeImageUrl)"
        label="上传门店图片"
        @busy-change="uploading = $event"
      />
      <button
        v-else-if="canEdit && draft.storeImageUrl"
        type="button"
        class="quiet-button"
        :disabled="save.pending.value || uploading"
        @click="clearImage"
      >
        清除门店图片
      </button>
      <p v-if="!canUpload" class="scope-note">上传新图片还需要独立的图片上传权限。</p>
      <p v-if="save.error.value" class="error-note" role="alert">{{ save.error.value }}</p>
      <p v-if="notice" class="success-note" role="status">{{ notice }}</p>
      <button
        class="primary-button"
        type="submit"
        :disabled="!canEdit || save.pending.value || uploading"
      >
        {{ save.pending.value ? '正在保存…' : '保存本店信息' }}
      </button>
    </form>
  </section>
</template>

<style scoped src="./managerPanel.css"></style>

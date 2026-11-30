<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import AppPagination from '../../components/AppPagination.vue'
import PageState from '../../components/PageState.vue'
import {
  getManagerPeople,
  getManagerPeopleCounts,
  updateManagerMembership,
} from '../../api/manager'
import type { PeopleStatus, StorePerson } from '../../api/manager'
import { StaleSessionError } from '../../api/http'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { usePagedQuery } from '../../composables/usePagedQuery'
import { useSubmitLock } from '../../composables/useSubmitLock'
import { useSessionStore } from '../../stores/session'

const session = useSessionStore()
const manager = computed(() => session.authenticated && session.user?.roleId === 2)
const readable = computed(() => manager.value && session.permissions.includes('manager:select'))
const writable = computed(
  () => manager.value && session.permissions.includes('manager:membership:update'),
)
const role = ref('')
const status = ref<PeopleStatus>('1')
const filters = computed(() => ({
  roleId: role.value === '' ? undefined : (Number(role.value) as 3 | 4),
  status: status.value,
  allowed: readable.value,
}))
const people = usePagedQuery<
  StorePerson,
  { roleId: 3 | 4 | undefined; status: PeopleStatus; allowed: boolean }
>(
  ({ page, size, filters, signal }) =>
    readable.value && filters.allowed
      ? getManagerPeople({ page, size, roleId: filters.roleId, status: filters.status, signal })
      : Promise.resolve({ records: [], page, size, total: 0, totalPages: 0 }),
  { filters, immediate: false },
)
const counts = useLatestRequest<{ total: number; members: number; coaches: number }>()
const target = ref('')
const targetName = ref('')
const join = ref('')
const expire = ref('')
const editorKey = ref(0)
const manualEntry = ref(false)
const notice = ref('')
const validation = ref('')
const save = useSubmitLock(() => `${session.user?.userId}:${editorKey.value}:${target.value}`)
const editorVisible = computed(
  () => writable.value && (!readable.value || manualEntry.value || target.value !== ''),
)
const editableTarget = computed(() => !readable.value || manualEntry.value)

function shanghaiLocal(instant: string | null) {
  if (!instant) return ''
  return new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  })
    .format(new Date(instant))
    .replace(' ', 'T')
}
function displayTime(value: string | null) {
  return value ? `${shanghaiLocal(value).replace('T', ' ')}（上海）` : '未设置'
}
function closeEditor() {
  editorKey.value++
  target.value = ''
  targetName.value = ''
  join.value = ''
  expire.value = ''
  manualEntry.value = false
  validation.value = ''
}
function edit(person: StorePerson) {
  const origin = session.generation
  const snapshot = session.capture()
  if (
    !session.isCurrent(snapshot) ||
    origin !== session.generation ||
    !writable.value ||
    !readable.value ||
    person.roleId !== 3 ||
    !people.records.value.includes(person)
  )
    return
  closeEditor()
  target.value = String(person.userId)
  targetName.value = person.realName || person.username
  join.value = shanghaiLocal(person.joinTime)
  expire.value = person.expireDate ?? ''
  notice.value = ''
}
function useManual() {
  closeEditor()
  manualEntry.value = true
}
function clearDates() {
  if (writable.value && !save.pending.value) {
    join.value = ''
    expire.value = ''
  }
}
async function loadCounts() {
  const expectedStatus = status.value
  if (!readable.value) {
    counts.reset()
    return
  }
  await counts.run((signal) => {
    if (!readable.value || expectedStatus !== status.value) throw new StaleSessionError()
    return getManagerPeopleCounts(expectedStatus, signal)
  })
}
function refresh() {
  closeEditor()
  if (readable.value) {
    void people.refresh()
    void loadCounts()
  }
}
async function submit() {
  const origin = session.generation
  const key = editorKey.value
  const memberId = Number(target.value)
  const snapshot = session.capture()
  const current = () =>
    session.isCurrent(snapshot) &&
    origin === session.generation &&
    key === editorKey.value &&
    writable.value &&
    editorVisible.value &&
    Number(target.value) === memberId
  if (!current()) return
  validation.value = ''
  if (!/^[1-9][0-9]*$/.test(target.value) || !Number.isSafeInteger(memberId)) {
    validation.value = '请输入有效会员编号。'
    return
  }
  const joinTime = join.value
    ? `${join.value.length === 16 ? `${join.value}:00` : join.value}+08:00`
    : null
  const expireDate = expire.value || null
  if (
    joinTime &&
    (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$/.test(joinTime) ||
      !Number.isFinite(Date.parse(joinTime)))
  ) {
    validation.value = '开卡时间必须是有效上海日期时间。'
    return
  }
  if (expireDate && !/^\d{4}-\d{2}-\d{2}$/.test(expireDate)) {
    validation.value = '到期日期格式无效。'
    return
  }
  if (joinTime && expireDate && expireDate < joinTime.slice(0, 10)) {
    validation.value = '到期日期不得早于开卡日期。'
    return
  }
  const result = await save.run(
    (signal) => {
      if (!current()) throw new StaleSessionError()
      return updateManagerMembership(memberId, { joinTime, expireDate }, signal)
    },
    { validate: current },
  )
  if (!result || !current()) return
  closeEditor()
  notice.value = '会员期限已保存；此操作不涉及收费。'
  if (readable.value) await people.refreshAfterDelete()
}
watch(
  [() => people.page.value, () => people.size.value, role, status],
  () => {
    closeEditor()
    notice.value = ''
  },
  { flush: 'sync' },
)
watch([status, readable], () => {
  void loadCounts()
  if (!readable.value) {
    people.reset()
    closeEditor()
  }
})
watch(
  writable,
  (allowed) => {
    if (!allowed) {
      save.cancel()
      closeEditor()
    }
  },
  { flush: 'sync' },
)
watch(
  () => session.generation,
  () => {
    closeEditor()
    notice.value = ''
    if (readable.value) {
      void people.setPage(1)
      void loadCounts()
    }
  },
  { flush: 'post' },
)
onMounted(() => {
  if (readable.value) {
    void people.refresh()
    void loadCounts()
  }
})
</script>

<template>
  <section class="manager-panel" aria-labelledby="manager-people-heading">
    <header class="panel-heading">
      <div>
        <p class="eyebrow">PEOPLE AT YOUR CLUB</p>
        <h2 id="manager-people-heading">本店人员与会员期限</h2>
      </div>
      <button
        v-if="readable"
        type="button"
        class="quiet-button"
        :disabled="people.loading.value"
        @click="refresh"
      >
        刷新本店人员
      </button>
    </header>
    <p class="scope-note">
      只读取当前本店会员与教练；会员期限维护不能修改会员等级、他人手机号或密码。
    </p>
    <p v-if="!readable" class="scope-note" role="status">
      当前授权不包含人员读取；若有会员期限维护权限，可按已确认编号提交，归属由服务器复核。
    </p>
    <template v-else>
      <div class="filters">
        <label for="manager-people-role"
          >人员角色<select id="manager-people-role" v-model="role">
            <option value="">会员与教练</option>
            <option value="3">会员</option>
            <option value="4">教练</option>
          </select></label
        ><label for="manager-people-status"
          >账号状态<select id="manager-people-status" v-model="status">
            <option value="1">启用</option>
            <option value="0">停用</option>
            <option value="all">全部状态</option>
          </select></label
        >
      </div>
      <PageState :loading="counts.loading.value" :error="counts.error.value" @retry="loadCounts"
        ><div v-if="counts.data.value" class="counts" data-testid="manager-people-counts">
          <span>同状态全部人员 {{ counts.data.value.total }}</span
          ><span>会员 {{ counts.data.value.members }}</span
          ><span>教练 {{ counts.data.value.coaches }}</span>
        </div></PageState
      >
      <p class="scope-note">计数采用所选账号状态，包含会员与教练；列表可进一步按角色筛选。</p>
      <PageState
        :loading="people.loading.value"
        :error="people.error.value"
        :empty="people.records.value.length === 0"
        empty-text="当前筛选下没有本店人员。"
        @retry="people.refresh"
      >
        <ul class="people-list">
          <li
            v-for="person in people.records.value"
            :key="person.userId"
            :data-testid="`manager-person-${person.userId}`"
          >
            <h3>
              {{ person.realName || person.username }} <small>#{{ person.userId }}</small>
            </h3>
            <p>
              {{ person.roleId === 3 ? '会员' : '教练' }} ·
              {{ person.status === 1 ? '启用' : '停用' }} · 账号 {{ person.username }}
            </p>
            <p>手机号：{{ person.phone || '未设置' }} · 会员等级：{{ person.level ?? '未设置' }}</p>
            <p>
              开卡：{{ displayTime(person.joinTime) }} · 到期：{{ person.expireDate || '未设置' }}
            </p>
            <button
              v-if="writable && person.roleId === 3"
              class="quiet-button"
              type="button"
              :aria-label="`维护会员期限${person.realName || person.username}`"
              @click="edit(person)"
            >
              维护会员期限
            </button>
          </li>
        </ul>
      </PageState>
      <AppPagination
        :page="people.page.value"
        :size="people.size.value"
        :total="people.total.value"
        :disabled="people.loading.value"
        @update:page="people.setPage"
        @update:size="people.setSize"
      />
      <button
        v-if="writable && people.error.value"
        type="button"
        class="quiet-button"
        @click="useManual"
      >
        按已确认会员编号维护期限
      </button>
    </template>
    <p v-if="notice" role="status" class="success-note">{{ notice }}</p>
    <section
      v-if="editorVisible"
      class="membership-editor"
      aria-labelledby="manager-membership-heading"
    >
      <h3 id="manager-membership-heading">会员期限{{ targetName ? ` · ${targetName}` : '' }}</h3>
      <p class="scope-note">两个字段一起提交；空值明确清空，不自动续费或收费。</p>
      <form class="membership-form" data-testid="manager-membership-form" @submit.prevent="submit">
        <label class="field" for="manager-membership-target"
          >会员编号<input
            id="manager-membership-target"
            v-model="target"
            inputmode="numeric"
            :readonly="!editableTarget"
            :disabled="save.pending.value"
        /></label>
        <div class="form-grid">
          <label class="field" for="manager-membership-join"
            >开卡时间（上海）<input
              id="manager-membership-join"
              v-model="join"
              type="datetime-local"
              step="1"
              :disabled="save.pending.value" /></label
          ><label class="field" for="manager-membership-expire"
            >到期日期<input
              id="manager-membership-expire"
              v-model="expire"
              type="date"
              :disabled="save.pending.value"
          /></label>
        </div>
        <p v-if="validation || save.error.value" class="error-note" role="alert">
          {{ validation || save.error.value }}
        </p>
        <button
          type="button"
          class="quiet-button"
          :disabled="save.pending.value"
          @click="clearDates"
        >
          清空开卡及到期日期</button
        ><button class="primary-button" type="submit" :disabled="save.pending.value">
          {{ save.pending.value ? '正在保存…' : '保存会员期限' }}</button
        ><button
          v-if="readable && !manualEntry"
          type="button"
          class="quiet-button"
          :disabled="save.pending.value"
          @click="closeEditor"
        >
          取消维护
        </button>
      </form>
    </section>
  </section>
</template>

<style scoped src="./managerPanel.css"></style>

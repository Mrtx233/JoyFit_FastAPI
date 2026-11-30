<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { StaleSessionError } from '../../api/http'
import {
  createManagerSchedule,
  deleteManagerSchedule,
  getManagerSchedule,
  getManagerSchedules,
  updateManagerSchedule,
} from '../../api/managerSchedule'
import type { ScheduleInput, ScheduleStatusFilter } from '../../api/managerSchedule'
import type { StoreSchedule } from '../../api/schedule'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { usePagedQuery } from '../../composables/usePagedQuery'
import {
  addCalendarDays,
  formatShanghaiTime,
  shanghaiDateKey,
} from '../../composables/useShanghaiDate'
import { useSubmitLock } from '../../composables/useSubmitLock'
import { useSessionStore } from '../../stores/session'
import AppPagination from '../../components/AppPagination.vue'
import PageState from '../../components/PageState.vue'
import ScheduleChoicePicker from './ScheduleChoicePicker.vue'

const session = useSessionStore()
const roleAllowed = computed(() => session.authenticated && session.user?.roleId === 2)
const allowed = (code: string) => roleAllowed.value && session.permissions.includes(code)
const readable = computed(() => allowed('manager:select'))
const creatable = computed(() => allowed('manager:schedule:create'))
const updatable = computed(() => allowed('manager:schedule:update'))
const deletable = computed(() => allowed('manager:schedule:delete'))
const today = shanghaiDateKey()
const rangeDraft = reactive({
  fromDate: today,
  toDate: addCalendarDays(today, 6),
  status: 'all' as ScheduleStatusFilter,
})
const appliedRange = ref({ ...rangeDraft })
const rangeError = ref('')
const notice = ref('')
const formVisible = ref(false)
const editingId = ref<number | null>(null)
const formVersion = ref(0)
const manualId = ref('')
const knownDraft = reactive({
  courseId: '',
  coachId: '',
  courseDate: '',
  hour: '',
  classroomName: '',
  status: '',
})
const knownFields = reactive({
  courseId: false,
  coachId: false,
  timing: false,
  classroomName: false,
  status: false,
})
const knownContext = computed(() => JSON.stringify([manualId.value, knownFields, knownDraft]))
const deleteTarget = ref<number | null>(null)
let deleteContext: { generation: number; context: string; manualId: string | null } | null = null
const formError = ref('')
let alive = true
const hours = ['08:00', '10:00', '14:00', '16:00', '20:00']
const draft = reactive({
  courseId: '',
  coachId: '',
  courseDate: today,
  hour: '08:00',
  classroomName: '',
  status: '1',
})
const baseline = ref({ ...draft })
const filters = computed(() => ({ ...appliedRange.value, allowed: readable.value }))
const list = usePagedQuery<
  StoreSchedule,
  { fromDate: string; toDate: string; status: ScheduleStatusFilter; allowed: boolean }
>(
  ({ page, size, filters, signal }) =>
    readable.value && filters.allowed
      ? getManagerSchedules({
          page,
          size,
          fromDate: filters.fromDate,
          toDate: filters.toDate,
          status: filters.status,
          signal,
        })
      : Promise.resolve({ records: [], page, size, total: 0, totalPages: 0 }),
  { filters, immediate: false, size: 20 },
)
const details = useLatestRequest<StoreSchedule>()
const context = computed(
  () =>
    `${session.user?.userId ?? 'none'}:${formVersion.value}:${list.page.value}:${list.size.value}:${appliedRange.value.fromDate}:${appliedRange.value.toDate}:${appliedRange.value.status}:${knownContext.value}`,
)
const mutation = useSubmitLock(context)
const editorReady = computed(
  () =>
    editingId.value === null ||
    (readable.value &&
      details.data.value?.scheduleId === editingId.value &&
      !details.loading.value &&
      !details.error.value),
)
const editorWritable = computed(
  () =>
    formVisible.value &&
    editorReady.value &&
    (editingId.value === null ? creatable.value : updatable.value),
)

function validDate(value: string) {
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value
  )
}
function positiveId(value: string) {
  return /^[1-9][0-9]*$/.test(value) && Number.isSafeInteger(Number(value))
}
function endLabel(row: StoreSchedule) {
  const endDate = shanghaiDateKey(new Date(row.endTime))
  return `${endDate === row.courseDate ? '' : `${endDate} `}${formatShanghaiTime(row.endTime)}`
}
function applyRange() {
  rangeError.value = ''
  if (!validDate(rangeDraft.fromDate) || !validDate(rangeDraft.toDate))
    rangeError.value = '请选择有效起止日期。'
  else {
    const days = (Date.parse(rangeDraft.toDate) - Date.parse(rangeDraft.fromDate)) / 86400000
    if (days < 0 || days > 30) rangeError.value = '查询日期必须为1至31天的闭区间。'
  }
  if (rangeError.value || !readable.value) return
  const same = Object.keys(rangeDraft).every(
    (key) =>
      rangeDraft[key as keyof typeof rangeDraft] ===
      appliedRange.value[key as keyof typeof rangeDraft],
  )
  if (same) void list.setPage(1)
  else appliedRange.value = { ...rangeDraft }
}
function closeEditor() {
  formVersion.value += 1
  formVisible.value = false
  editingId.value = null
  formError.value = ''
  details.reset()
  Object.assign(draft, {
    courseId: '',
    coachId: '',
    courseDate: shanghaiDateKey(),
    hour: '08:00',
    classroomName: '',
    status: '1',
  })
  baseline.value = { ...draft }
}
function newSchedule() {
  const generation = session.generation
  const snapshot = session.capture()
  if (snapshot.generation !== generation || !session.isCurrent(snapshot) || !creatable.value) return
  closeEditor()
  notice.value = ''
  formVisible.value = true
}
function editSchedule(row: StoreSchedule) {
  const generation = session.generation
  const snapshot = session.capture()
  if (
    snapshot.generation !== generation ||
    !session.isCurrent(snapshot) ||
    !readable.value ||
    !updatable.value ||
    !list.records.value.includes(row)
  )
    return
  closeEditor()
  const id = row.scheduleId
  notice.value = ''
  formVisible.value = true
  editingId.value = id
  const version = formVersion.value
  void details
    .run((signal) => {
      if (!readable.value || !session.isCurrent(snapshot) || version !== formVersion.value)
        throw new StaleSessionError()
      return getManagerSchedule(id, signal)
    })
    .then((row) => {
      if (
        !row ||
        !alive ||
        !readable.value ||
        !updatable.value ||
        !session.isCurrent(snapshot) ||
        formVersion.value !== version ||
        editingId.value !== row.scheduleId
      )
        return
      Object.assign(draft, {
        courseId: String(row.courseId),
        coachId: row.coachId === null ? '' : String(row.coachId),
        courseDate: row.courseDate,
        hour: formatShanghaiTime(row.startTime),
        classroomName: row.classroomName ?? '',
        status: String(row.status),
      })
      baseline.value = { ...draft }
    })
}
async function perform(
  code: string,
  task: (signal: AbortSignal) => Promise<StoreSchedule | null>,
  success: (result: StoreSchedule | null) => Promise<unknown> | void,
  targetCurrent: () => boolean = () => true,
) {
  if (mutation.pending.value) return
  const generation = session.generation
  const originalContext = context.value
  const snapshot = session.capture()
  const current = () =>
    session.isCurrent(snapshot) &&
    snapshot.generation === generation &&
    alive &&
    allowed(code) &&
    context.value === originalContext &&
    targetCurrent()
  if (!current()) return
  const result = await mutation.run(
    (signal) => {
      if (!current()) throw new StaleSessionError()
      return task(signal)
    },
    { validate: current },
  )
  if (result === undefined || !current()) return
  await success(result)
}
function input(): ScheduleInput | null {
  formError.value = ''
  if (!positiveId(draft.courseId)) formError.value = '课程编号必须为正整数。'
  else if (draft.coachId && !positiveId(draft.coachId))
    formError.value = '教练编号必须为正整数或留空。'
  else if (!validDate(draft.courseDate) || !hours.includes(draft.hour))
    formError.value = '请选择有效日期和允许的开始时段。'
  else if ([...draft.classroomName.trim()].length > 64) formError.value = '教室名称最多64个字符。'
  if (formError.value) return null
  return {
    courseId: Number(draft.courseId),
    coachId: draft.coachId ? Number(draft.coachId) : null,
    courseDate: draft.courseDate,
    startTime: `${draft.courseDate}T${draft.hour}:00+08:00`,
    classroomName: draft.classroomName.trim() || null,
    status: draft.status === '0' ? 0 : 1,
  }
}
async function save() {
  if (!editorWritable.value) return
  const payload = input()
  if (!payload) return
  const id = editingId.value
  if (id !== null) {
    const previous = baseline.value
    const patch: Partial<ScheduleInput> = {}
    if (draft.courseId !== previous.courseId) patch.courseId = payload.courseId
    if (draft.coachId !== previous.coachId) patch.coachId = payload.coachId
    if (draft.courseDate !== previous.courseDate || draft.hour !== previous.hour) {
      patch.courseDate = payload.courseDate
      patch.startTime = payload.startTime
    }
    if (draft.classroomName !== previous.classroomName) patch.classroomName = payload.classroomName
    if (draft.status !== previous.status) patch.status = payload.status
    if (!Object.keys(patch).length) {
      formError.value = '没有需要保存的排课变更。'
      return
    }
    await perform(
      'manager:schedule:update',
      (signal) => updateManagerSchedule(id, patch, signal),
      async () => {
        notice.value = '排课已保存。'
        closeEditor()
        if (readable.value) await list.refresh()
      },
    )
  } else
    await perform(
      'manager:schedule:create',
      (signal) => createManagerSchedule(payload, signal),
      async () => {
        notice.value = '排课已创建。'
        closeEditor()
        if (readable.value) await list.refresh()
      },
    )
}
async function change(id: number, patch: Partial<ScheduleInput>) {
  await perform(
    'manager:schedule:update',
    (signal) => updateManagerSchedule(id, patch, signal),
    async () => {
      notice.value = '排课已更新。'
      if (readable.value) await list.refresh()
    },
  )
}
function changeRow(row: StoreSchedule, patch: Partial<ScheduleInput>) {
  if (readable.value && list.records.value.includes(row)) void change(row.scheduleId, patch)
}
function confirmDelete(id: number, row?: StoreSchedule) {
  const generation = session.generation
  const originalContext = context.value
  const snapshot = session.capture()
  if (
    snapshot.generation !== generation ||
    !session.isCurrent(snapshot) ||
    !deletable.value ||
    mutation.pending.value ||
    (row ? !readable.value || !list.records.value.includes(row) : readable.value)
  )
    return
  deleteTarget.value = id
  deleteContext = { generation, context: originalContext, manualId: row ? null : manualId.value }
}
async function remove() {
  const id = deleteTarget.value
  const confirmation = deleteContext
  const current = () =>
    confirmation !== null &&
    confirmation === deleteContext &&
    deleteTarget.value === id &&
    confirmation.generation === session.generation &&
    confirmation.context === context.value &&
    (confirmation.manualId === null || confirmation.manualId === manualId.value)
  if (id === null || !current()) return
  await perform(
    'manager:schedule:delete',
    (signal) => deleteManagerSchedule(id, signal),
    async () => {
      deleteTarget.value = null
      notice.value = '排课已删除。'
      if (readable.value) await list.refreshAfterDelete()
    },
    current,
  )
}
function knownId() {
  if (!positiveId(manualId.value)) {
    formError.value = '请输入合法的已知排课编号。'
    return null
  }
  return Number(manualId.value)
}
function resetKnownPatch() {
  for (const key of Object.keys(knownFields) as (keyof typeof knownFields)[])
    knownFields[key] = false
  for (const key of Object.keys(knownDraft) as (keyof typeof knownDraft)[]) knownDraft[key] = ''
}
function knownInput(): Partial<ScheduleInput> | null {
  formError.value = ''
  const patch: Partial<ScheduleInput> = {}
  if (knownFields.courseId) {
    if (!positiveId(knownDraft.courseId)) formError.value = '课程编号必须为正整数。'
    else patch.courseId = Number(knownDraft.courseId)
  }
  if (knownFields.coachId) {
    if (knownDraft.coachId && !positiveId(knownDraft.coachId))
      formError.value = '教练编号必须为正整数或留空。'
    else patch.coachId = knownDraft.coachId ? Number(knownDraft.coachId) : null
  }
  if (knownFields.timing) {
    if (!validDate(knownDraft.courseDate) || !hours.includes(knownDraft.hour))
      formError.value = '修改排课时间时，请同时选择有效日期和允许的开始时段。'
    else {
      patch.courseDate = knownDraft.courseDate
      patch.startTime = `${knownDraft.courseDate}T${knownDraft.hour}:00+08:00`
    }
  }
  if (knownFields.classroomName) {
    if ([...knownDraft.classroomName.trim()].length > 64) formError.value = '教室名称最多64个字符。'
    else patch.classroomName = knownDraft.classroomName.trim() || null
  }
  if (knownFields.status) {
    if (!['0', '1'].includes(knownDraft.status)) formError.value = '请选择有效排期状态。'
    else patch.status = knownDraft.status === '0' ? 0 : 1
  }
  if (!formError.value && !Object.keys(patch).length)
    formError.value = '请勾选至少一个需要修改的字段。'
  return formError.value ? null : patch
}
async function saveKnown() {
  if (readable.value || !updatable.value || mutation.pending.value) return
  const id = knownId()
  if (id === null) return
  const patch = knownInput()
  if (!patch) return
  const originalKnownContext = knownContext.value
  await perform(
    'manager:schedule:update',
    (signal) => updateManagerSchedule(id, patch, signal),
    () => {
      resetKnownPatch()
      notice.value = '已知排课的指定字段已保存。'
    },
    () => !readable.value && originalKnownContext === knownContext.value,
  )
}
function changeKnown(patch: Partial<ScheduleInput>) {
  const id = knownId()
  if (id !== null) void change(id, patch)
}
watch(
  manualId,
  () => {
    resetKnownPatch()
    formError.value = ''
    notice.value = ''
    deleteTarget.value = null
    deleteContext = null
  },
  { flush: 'sync' },
)
watch(
  () => session.generation,
  () => {
    closeEditor()
    deleteTarget.value = null
    deleteContext = null
    notice.value = ''
    manualId.value = ''
  },
  { flush: 'sync' },
)
watch(
  () => session.generation,
  () => {
    if (readable.value) void list.setPage(1)
  },
  { flush: 'post' },
)
watch(
  [
    () => list.page.value,
    () => list.size.value,
    () => appliedRange.value.fromDate,
    () => appliedRange.value.toDate,
    () => appliedRange.value.status,
  ],
  () => {
    // 换页/筛选后关闭原上下文的编辑和删除确认，防止旧表单继续提交。
    if (formVisible.value) closeEditor()
    deleteTarget.value = null
    deleteContext = null
  },
  { flush: 'sync' },
)
watch(
  [readable, creatable, updatable, deletable],
  () => {
    mutation.cancel()
    if (readable.value || !updatable.value) resetKnownPatch()
    if (!readable.value) {
      list.reset()
      details.reset()
      if (editingId.value !== null) closeEditor()
    }
    if (formVisible.value && !(editingId.value === null ? creatable.value : updatable.value))
      closeEditor()
    if (!deletable.value) deleteTarget.value = null
  },
  { flush: 'sync' },
)
onBeforeUnmount(() => {
  alive = false
})
onMounted(() => {
  if (readable.value) void list.refresh()
})
</script>

<template>
  <section class="manager-schedule-panel" aria-labelledby="manager-schedule-heading">
    <header class="schedule-heading">
      <div>
        <p class="eyebrow">SCHEDULE YOUR CLUB</p>
        <h2 id="manager-schedule-heading">本店排课</h2>
      </div>
      <button
        v-if="creatable"
        type="button"
        class="primary-button"
        :disabled="mutation.pending.value"
        @click="newSchedule"
      >
        新增排课
      </button>
    </header>
    <p class="scope-note">
      门店由服务器按当前归属确定。开始时间仅五个时段，结束时间与时长由课程决定；冲突以服务器最终校验为准。
    </p>
    <form v-if="readable" class="schedule-filters" @submit.prevent="applyRange">
      <label>起始日期<input v-model="rangeDraft.fromDate" type="date" /></label
      ><label>结束日期<input v-model="rangeDraft.toDate" type="date" /></label>
      <label
        >排期筛选<select v-model="rangeDraft.status">
          <option value="all">全部状态</option>
          <option value="1">正常</option>
          <option value="0">已取消</option>
        </select></label
      ><button type="submit">查询排课</button>
    </form>
    <p v-if="rangeError" role="alert" class="error-note">{{ rangeError }}</p>
    <p v-if="!readable" role="status" class="scope-note">
      当前没有本店排课读取权限。新增排课及已知编号操作仍按独立写权限提供，服务器会重新检查本店归属。
    </p>
    <PageState
      v-else
      :loading="list.loading.value"
      :error="list.error.value"
      :empty="list.records.value.length === 0"
      empty-text="该日期范围和状态没有排课。"
      @retry="list.refresh"
    >
      <ul class="schedule-list">
        <li
          v-for="row in list.records.value"
          :key="row.scheduleId"
          :data-testid="`schedule-row-${row.scheduleId}`"
        >
          <div>
            <h3>
              {{ row.courseName }}
              <small>#{{ row.scheduleId }} · {{ row.status === 1 ? '正常' : '已取消' }}</small>
            </h3>
            <p>
              {{ row.courseDate }} {{ formatShanghaiTime(row.startTime) }}—{{ endLabel(row) }} ·
              {{ row.durationMinutes }}分钟
            </p>
            <p>教练：{{ row.coachName || '未指定' }} · 教室：{{ row.classroomName || '未指定' }}</p>
          </div>
          <div class="row-actions">
            <button
              v-if="updatable"
              type="button"
              :aria-label="`编辑排课${row.scheduleId}`"
              :disabled="mutation.pending.value"
              @click="editSchedule(row)"
            >
              编辑</button
            ><button
              v-if="updatable"
              type="button"
              :aria-label="`${row.status === 1 ? '取消' : '恢复'}排课${row.scheduleId}`"
              :disabled="mutation.pending.value"
              @click="changeRow(row, { status: row.status === 1 ? 0 : 1 })"
            >
              {{ row.status === 1 ? '取消排课' : '恢复排课' }}</button
            ><button
              v-if="deletable"
              type="button"
              :aria-label="`删除排课${row.scheduleId}`"
              :disabled="mutation.pending.value"
              @click="confirmDelete(row.scheduleId, row)"
            >
              删除
            </button>
          </div>
        </li>
      </ul>
    </PageState>
    <AppPagination
      v-if="readable"
      :page="list.page.value"
      :size="list.size.value"
      :total="list.total.value"
      :disabled="list.loading.value"
      @update:page="list.setPage"
      @update:size="list.setSize"
    />
    <form
      v-if="formVisible"
      class="schedule-editor"
      data-testid="schedule-editor"
      @submit.prevent="save"
    >
      <h3>{{ editingId === null ? '新增本店排课' : `编辑本店排课 #${editingId}` }}</h3>
      <PageState
        v-if="editingId !== null"
        :loading="details.loading.value"
        :error="details.error.value"
        ><p v-if="details.data.value">
          服务器有效时长 {{ details.data.value.durationMinutes }}分钟；结束时间
          {{ endLabel(details.data.value) }}（只读）
        </p></PageState
      >
      <div class="schedule-form-grid">
        <label
          >课程编号<input
            v-model="draft.courseId"
            inputmode="numeric"
            :disabled="!editorWritable || mutation.pending.value" /></label
        ><label
          >教练编号<input
            v-model="draft.coachId"
            inputmode="numeric"
            placeholder="留空表示不指定教练"
            :disabled="!editorWritable || mutation.pending.value" /></label
        ><label
          >排课日期<input
            v-model="draft.courseDate"
            type="date"
            :disabled="!editorWritable || mutation.pending.value" /></label
        ><label
          >开始时段<select
            v-model="draft.hour"
            :disabled="!editorWritable || mutation.pending.value"
          >
            <option v-for="hour in hours" :key="hour" :value="hour">{{ hour }}</option>
          </select></label
        ><label
          >教室<input
            v-model="draft.classroomName"
            data-testid="schedule-classroom"
            :disabled="!editorWritable || mutation.pending.value" /></label
        ><label
          >排期状态<select
            v-model="draft.status"
            :disabled="!editorWritable || mutation.pending.value"
          >
            <option value="1">正常</option>
            <option value="0">已取消</option>
          </select></label
        >
      </div>
      <ScheduleChoicePicker
        kind="courses"
        :form-key="formVersion"
        :disabled="!editorWritable || mutation.pending.value"
        @select="draft.courseId = String($event)"
      /><ScheduleChoicePicker
        kind="coaches"
        :form-key="formVersion"
        :disabled="!editorWritable || mutation.pending.value"
        @select="draft.coachId = String($event)"
      />
      <p v-if="formError" role="alert" class="error-note">{{ formError }}</p>
      <div class="row-actions">
        <button
          class="primary-button"
          type="submit"
          :disabled="!editorWritable || mutation.pending.value"
        >
          {{ mutation.pending.value ? '正在保存…' : '保存排课' }}</button><button
          type="button"
          @click="closeEditor"
        >
          取消编辑
        </button>
      </div>
    </form>
    <div v-if="!readable && (updatable || deletable)" class="known-schedule">
      <h3>已知排课编号操作</h3>
      <label
        >已知排课编号<input
          v-model="manualId"
          inputmode="numeric"
          :disabled="mutation.pending.value"
      /></label>
      <div class="row-actions">
        <template v-if="updatable"
          ><button
            type="button"
            :disabled="mutation.pending.value"
            @click="changeKnown({ status: 0 })"
          >
            取消已知排课</button
          ><button
            type="button"
            :disabled="mutation.pending.value"
            @click="changeKnown({ status: 1 })"
          >
            恢复已知排课</button
          ><button
            type="button"
            :disabled="mutation.pending.value"
            @click="changeKnown({ coachId: null })"
          >
            清空已知排课教练</button
          ><button
            type="button"
            :disabled="mutation.pending.value"
            @click="changeKnown({ classroomName: null })"
          >
            清空已知排课教室
          </button></template
        ><button
          v-if="deletable"
          type="button"
          :disabled="mutation.pending.value"
          @click="
            () => {
              const id = knownId()
              if (id !== null) confirmDelete(id)
            }
          "
        >
          删除已知排课
        </button>
      </div>
      <form
        v-if="updatable"
        class="known-patch-form"
        data-testid="known-schedule-patch"
        @submit.prevent="saveKnown"
      >
        <h4>修改已知排课的指定字段</h4>
        <p class="scope-note">
          仅提交勾选字段；未勾选字段保留服务器当前值。教练和教室勾选后留空表示明确清空。
          日期与开始时段一起修改，归属、资源状态、有效时长及冲突仍由服务器复核。
        </p>
        <fieldset :disabled="mutation.pending.value" class="known-patch-fields">
          <div class="known-patch-field">
            <label class="patch-field-toggle"
              ><input v-model="knownFields.courseId" type="checkbox" />修改课程</label
            >
            <label
              >指定课程编号<input
                v-model="knownDraft.courseId"
                inputmode="numeric"
                :disabled="!knownFields.courseId"
            /></label>
          </div>
          <div class="known-patch-field">
            <label class="patch-field-toggle"
              ><input v-model="knownFields.coachId" type="checkbox" />修改教练</label
            >
            <label
              >指定教练编号<input
                v-model="knownDraft.coachId"
                inputmode="numeric"
                placeholder="留空明确清空教练"
                :disabled="!knownFields.coachId"
            /></label>
          </div>
          <div class="known-patch-field known-patch-timing">
            <label class="patch-field-toggle"
              ><input v-model="knownFields.timing" type="checkbox" />修改日期与开始时段</label
            >
            <div class="known-timing-grid">
              <label
                >指定排课日期<input
                  v-model="knownDraft.courseDate"
                  type="date"
                  :disabled="!knownFields.timing"
              /></label>
              <label
                >指定开始时段<select v-model="knownDraft.hour" :disabled="!knownFields.timing">
                  <option value="">请选择</option>
                  <option v-for="hour in hours" :key="hour" :value="hour">{{ hour }}</option>
                </select></label
              >
            </div>
          </div>
          <div class="known-patch-field">
            <label class="patch-field-toggle"
              ><input v-model="knownFields.classroomName" type="checkbox" />修改教室</label
            >
            <label
              >指定教室<input
                v-model="knownDraft.classroomName"
                placeholder="留空明确清空教室"
                :disabled="!knownFields.classroomName"
            /></label>
          </div>
          <div class="known-patch-field">
            <label class="patch-field-toggle"
              ><input v-model="knownFields.status" type="checkbox" />修改排期状态</label
            >
            <label
              >指定排期状态<select v-model="knownDraft.status" :disabled="!knownFields.status">
                <option value="">请选择</option>
                <option value="1">正常</option>
                <option value="0">已取消</option>
              </select></label
            >
          </div>
        </fieldset>
        <button type="submit" :disabled="mutation.pending.value">保存已知排课指定字段</button>
      </form>
      <p v-if="formError" role="alert" class="error-note">{{ formError }}</p>
    </div>
    <div
      v-if="deleteTarget !== null"
      role="alertdialog"
      aria-label="删除排课确认"
      class="delete-confirm"
    >
      <p>确认删除排课 #{{ deleteTarget }}？此操作只删除本店排期。</p>
      <button
        type="button"
        :aria-label="`确认删除排课${deleteTarget}`"
        :disabled="mutation.pending.value"
        @click="remove"
      >
        确认删除</button
      ><button type="button" :disabled="mutation.pending.value" @click="deleteTarget = null">
        保留排课
      </button>
    </div>
    <p v-if="mutation.error.value" role="alert" class="error-note">{{ mutation.error.value }}</p>
    <p v-if="notice" role="status" class="success-note">{{ notice }}</p>
  </section>
</template>

<style scoped src="./managerSchedule.css"></style>

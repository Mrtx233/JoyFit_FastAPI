<script setup lang="ts">
import { computed, ref } from 'vue'
import { getCatalog } from '../../api/public'
import { getManagerPeople } from '../../api/manager'
import { useSessionStore } from '../../stores/session'
import { usePagedQuery } from '../../composables/usePagedQuery'
import AppPagination from '../../components/AppPagination.vue'
import PageState from '../../components/PageState.vue'

const props = defineProps<{ kind: 'courses' | 'coaches'; formKey: number; disabled?: boolean }>()
const emit = defineEmits<{ select: [number] }>()
const session = useSessionStore()
const opened = ref(false)
const available = computed(
  () =>
    opened.value &&
    !props.disabled &&
    session.authenticated &&
    session.user?.roleId === 2 &&
    (props.kind === 'courses' || session.permissions.includes('manager:select')),
)
const filters = computed(() => ({
  kind: props.kind,
  available: available.value,
  formKey: props.formKey,
  generation: session.generation,
}))
type Choice = { id: number; label: string; detail: string }
const choices = usePagedQuery<
  Choice,
  { kind: 'courses' | 'coaches'; available: boolean; formKey: number; generation: number }
>(
  async ({ page, size, filters, signal }) => {
    if (
      !available.value ||
      !filters.available ||
      filters.formKey !== props.formKey ||
      filters.generation !== session.generation ||
      filters.kind !== props.kind
    )
      return { page, size, records: [], total: 0, totalPages: 0 }
    if (filters.kind === 'courses') {
      const result = await getCatalog('courses', { page, size, signal })
      return {
        ...result,
        records: result.records.map((item) => ({
          id: item.courseId,
          label: item.courseName,
          detail: `${item.durationMinutes ?? 120}分钟`,
        })),
      }
    }
    const result = await getManagerPeople({ page, size, roleId: 4, status: '1', signal })
    return {
      ...result,
      records: result.records.map((item) => ({
        id: item.userId,
        label: item.realName || item.username,
        detail: '本店启用教练',
      })),
    }
  },
  { filters, immediate: false, size: 10 },
)
function select(item: Choice) {
  const generation = session.generation
  const form = props.formKey
  const snapshot = session.capture()
  if (
    snapshot.generation !== generation ||
    !session.isCurrent(snapshot) ||
    !available.value ||
    form !== props.formKey ||
    choices.loading.value ||
    !choices.records.value.includes(item)
  )
    return
  emit('select', item.id)
}
</script>

<template>
  <details
    class="schedule-choice-picker"
    @toggle="opened = ($event.target as HTMLDetailsElement).open"
  >
    <summary>{{ kind === 'courses' ? '从公开课程分页选择' : '从本店启用教练分页选择' }}</summary>
    <p v-if="kind === 'coaches' && opened && !available">
      本店教练选择需要人员读取权限；可填写已知教练编号，由服务器重新核验归属。
    </p>
    <template v-if="available">
      <PageState
        :loading="choices.loading.value"
        :error="choices.error.value"
        :empty="choices.records.value.length === 0"
        empty-text="当前页没有可选资源。"
        @retry="choices.refresh"
      >
        <ul>
          <li v-for="item in choices.records.value" :key="item.id">
            <button type="button" :disabled="disabled" @click="select(item)">
              {{ item.label }} · #{{ item.id }} · {{ item.detail }}
            </button>
          </li>
        </ul>
      </PageState>
      <AppPagination
        :page="choices.page.value"
        :size="choices.size.value"
        :total="choices.total.value"
        :disabled="choices.loading.value"
        @update:page="choices.setPage"
        @update:size="choices.setSize"
      />
    </template>
  </details>
</template>

<style scoped>
.schedule-choice-picker {
  border: 1px solid #e3e4e9;
  border-radius: 6px;
  padding: 12px;
  min-width: 0;
}
summary {
  cursor: pointer;
  color: #9b391c;
}
ul {
  list-style: none;
  padding: 0;
  display: grid;
  gap: 6px;
}
li button {
  border: 0;
  padding: 8px;
  background: #fff2ec;
  color: #333;
  text-align: left;
  cursor: pointer;
  width: 100%;
  overflow-wrap: anywhere;
}
p {
  color: #666;
  line-height: 1.6;
}
</style>

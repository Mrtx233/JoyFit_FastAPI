<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppPagination from '../../components/AppPagination.vue'
import PageState from '../../components/PageState.vue'
import { getMemberSchedules } from '../../api/schedule'
import type { StoreSchedule } from '../../api/schedule'
import { usePagedQuery } from '../../composables/usePagedQuery'
import {
  useShanghaiDate,
  addCalendarDays,
  formatShanghaiTime,
  formatShanghaiWeekday,
} from '../../composables/useShanghaiDate'
import { useSessionStore } from '../../stores/session'
const session = useSessionStore()
const clock = useShanghaiDate()
const scheduleReadable = computed(
  () =>
    session.authenticated &&
    [3, 4].includes(session.user?.roleId ?? 0) &&
    session.permissions.includes('member:select'),
)
const weekRange = computed(() => ({
  fromDate: scheduleReadable.value ? clock.today.value : '',
  toDate: scheduleReadable.value ? addCalendarDays(clock.today.value, 6) : '',
}))
const schedules = usePagedQuery<StoreSchedule, { fromDate: string; toDate: string }>(
  ({ page, size, filters, signal }) => {
    if (!scheduleReadable.value || !filters.fromDate || !filters.toDate) {
      return Promise.resolve({ records: [], total: 0, totalPages: 0, page, size })
    }
    return getMemberSchedules({ page, size, ...filters, signal })
  },
  { filters: weekRange, immediate: false, size: 20 },
)

function scheduleDays() {
  return Array.from({ length: 7 }, (_, index) => addCalendarDays(clock.today.value, index))
}

const displayedScheduleDays = computed(() =>
  scheduleDays().map((date) => ({
    date,
    label: formatShanghaiWeekday(date),
    records: schedules.records.value.filter((item) => item.courseDate === date),
  })),
)

watch(
  scheduleReadable,
  (allowed) => {
    if (!allowed) schedules.reset()
  },
  { flush: 'sync' },
)
watch(
  () => session.generation,
  () => {
    if (scheduleReadable.value) void schedules.refresh()
  },
)
onMounted(() => {
  if (scheduleReadable.value) void schedules.refresh()
})
</script>

<template>
  <section class="panel" aria-labelledby="schedule-heading">
    <p class="eyebrow">THIS WEEK AT YOUR CLUB</p>
    <h2 id="schedule-heading">所属门店七天课表</h2>
    <p v-if="!scheduleReadable" role="status" class="scope-note">
      当前身份没有读取门店课表的权限。
    </p>
    <template v-else>
      <p class="scope-note">
        按上海时间显示 {{ clock.today.value }} 至
        {{ weekRange.toDate }}，只展示当前所属门店的正常排期。
      </p>
      <PageState
        :loading="schedules.loading.value"
        :error="schedules.error.value"
        @retry="schedules.refresh"
      >
        <div v-if="schedules.total.value === 0" class="empty-week" role="status">
          本周暂无已发布课表。
        </div>
        <div v-else class="week-grid">
          <section v-for="day in displayedScheduleDays" :key="day.date" class="day-card">
            <h3>
              {{ day.label }} <small>{{ day.date }}</small>
            </h3>
            <ul v-if="day.records.length">
              <li v-for="item in day.records" :key="item.scheduleId">
                <RouterLink :to="`/courses/${item.courseId}`"
                  ><strong>{{ item.courseName }}</strong
                  ><time
                    >{{ formatShanghaiTime(item.startTime) }}–{{
                      formatShanghaiTime(item.endTime)
                    }}</time
                  ></RouterLink
                >
                <p>
                  <span v-if="item.coachName">教练：{{ item.coachName }}</span
                  ><span v-if="item.classroomName"> · {{ item.classroomName }}</span>
                </p>
                <small>{{ item.durationMinutes }}分钟</small>
              </li>
            </ul>
            <p v-else class="no-schedule">当前页没有当天课程</p>
          </section>
        </div>
      </PageState>
      <AppPagination
        :page="schedules.page.value"
        :size="schedules.size.value"
        :total="schedules.total.value"
        :disabled="schedules.loading.value"
        @update:page="schedules.setPage"
        @update:size="schedules.setSize"
      />
      <p class="scope-note">课程安排由门店维护；此页面只读，不提供预约或签到。</p>
    </template>
  </section>
</template>

<style scoped>
.panel {
  padding: clamp(18px, 3vw, 30px);
  background: #fff;
  border: 1px solid #e3e4e9;
  border-radius: 10px;
}
h2 {
  margin: 4px 0 20px;
}
.scope-note {
  color: #666;
  line-height: 1.7;
}
.day-card ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
.week-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.day-card {
  border: 1px solid #e4e5ea;
  border-radius: 7px;
  padding: 14px;
  min-width: 0;
}
.day-card h3 {
  margin: 0 0 12px;
}
.day-card h3 small {
  display: block;
  color: #777782;
  font-size: 12px;
  font-weight: 400;
  margin-top: 4px;
}
.day-card li {
  border-top: 1px solid #ececf0;
  padding: 12px 0;
}
.day-card li > a {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  color: #33333b;
  text-decoration: none;
}
.day-card li p,
.day-card li > small,
.no-schedule {
  color: #686873;
  font-size: 13px;
}
.day-card li p {
  margin: 7px 0 3px;
}
.empty-week {
  padding: 28px;
  background: #faf9f8;
  text-align: center;
  color: #686873;
}
.week-grid + nav {
  margin-top: 18px;
}

@media (max-width: 760px) {
  .week-grid {
    grid-template-columns: 1fr;
  }
}
</style>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  activityTiming,
  difficultyLabel,
  getActionCategories,
  getCatalog,
  getCourseCategories,
  getProvinces,
  storeTypeLabel,
} from '../../api/public'
import type { PublicFilters } from '../../api/public'
import type { Action, Activity, CatalogItems, CatalogKind, Course, Store } from '../../types/public'
import { usePagedQuery } from '../../composables/usePagedQuery'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { useSessionStore } from '../../stores/session'
import AppPagination from '../AppPagination.vue'
import PageState from '../PageState.vue'
import SafeImage from '../SafeImage.vue'
import StoreMap from './StoreMap.vue'
const props = defineProps<{ kind: CatalogKind }>()
const session = useSessionStore()
const titles = {
  stores: '找到我的门店',
  actions: '把动作练对',
  courses: '跟着课程练',
  activities: '和乐练一起动起来',
}
const descriptions = {
  stores: '查看门店地址、营业时间与联系方式，选择适合你的训练场。',
  actions: '按部位分类、训练难度与器材查找动作，认真完成每一次训练。',
  courses: '发现适合自己的训练方式，了解课程内容与训练节奏。',
  activities: '查看活动日期、地点与详情，一起分享运动的快乐。',
}
const selection = ref<number | ''>('')
const difficulty = ref<number | ''>('')
const storeType = ref<number | ''>('')
const keyword = ref('')
const appliedKeyword = ref<string>()
const keywordError = ref('')
const filters = computed<PublicFilters>(() =>
  props.kind === 'stores'
    ? { provinceId: selection.value || undefined, storeType: storeType.value || undefined }
    : props.kind === 'actions'
      ? {
          categoryId: selection.value || undefined,
          actionDifficulty: difficulty.value || undefined,
          keyword: appliedKeyword.value,
        }
      : props.kind === 'courses'
        ? {
            categoryId: selection.value || undefined,
            courseDifficulty: difficulty.value || undefined,
          }
        : {},
)
const list = usePagedQuery<CatalogItems[CatalogKind], PublicFilters>(
  (query) => getCatalog(props.kind, query),
  { filters },
)
const dictionaries = useLatestRequest<Array<{ value: number; label: string }>>()
async function loadOptions() {
  dictionaries.reset()
  if (props.kind === 'activities') return
  await dictionaries.run(async (signal) =>
    props.kind === 'stores'
      ? (await getProvinces(signal)).map((item) => ({
          value: item.provinceId,
          label: item.provinceName,
        }))
      : props.kind === 'actions'
        ? (await getActionCategories(signal)).map((item) => ({
            value: item.categoryId,
            label: item.categoryName,
          }))
        : (await getCourseCategories(signal)).map((item) => ({
            value: item.categoryId,
            label: item.categoryName,
          })),
  )
}
watch([() => props.kind, () => session.generation], () => void loadOptions(), { immediate: true })
watch(
  () => session.generation,
  () => void list.refresh(),
  { flush: 'post' },
)
function search() {
  const normalized = keyword.value.trim()
  if (Array.from(normalized).length > 64 || normalized.includes('\0')) {
    keywordError.value = '关键词须为1—64个有效字符，也可清空搜索。'
    return
  }
  keywordError.value = ''
  const next = normalized || undefined
  if (appliedKeyword.value === next) {
    void list.setPage(1)
    return
  }
  appliedKeyword.value = next
}
interface Card {
  id: number
  title: string
  image: string | null
  meta: string[]
  body: string
  status?: string
}
const cards = computed<Card[]>(() =>
  list.records.value.map((record) => {
    if (props.kind === 'stores') {
      const item = record as Store
      return {
        id: item.storeId,
        title: item.storeName,
        image: item.storeImageUrl,
        meta: [
          storeTypeLabel(item.storeType),
          item.businessHours || '营业时间待更新',
          item.storePhone || '联系电话待更新',
        ],
        body: [item.provinceName, item.city, item.district, item.address].filter(Boolean).join(' '),
        status: item.isOperating === 1 ? '营业中' : '休息中',
      }
    }
    if (props.kind === 'actions') {
      const item = record as Action
      return {
        id: item.actionId,
        title: item.actionName,
        image: item.actionImageUrl,
        meta: [
          difficultyLabel(item.actionDifficulty),
          `器材：${item.applicableEquipment || '徒手/通用'}`,
          storeTypeLabel(item.applicableStoreType),
        ],
        body: item.actionSteps || '动作步骤待更新',
      }
    }
    if (props.kind === 'courses') {
      const item = record as Course
      return {
        id: item.courseId,
        title: item.courseName,
        image: null,
        meta: [
          difficultyLabel(item.courseDifficulty),
          item.durationMinutes === null ? '时长待更新' : `${item.durationMinutes}分钟`,
          item.maxParticipants === null ? '人数待更新' : `最多${item.maxParticipants}人`,
        ],
        body: item.description || '课程介绍待更新',
      }
    }
    const item = record as Activity
    return {
      id: item.eventId,
      title: item.title,
      image: null,
      meta: [item.eventDate, item.location, activityTiming(item)],
      body: item.description,
      status: item.status,
    }
  }),
)
const currentStores = computed(() =>
  props.kind === 'stores' ? (list.records.value as Store[]) : [],
)
</script>

<template>
  <section class="public-catalog" :data-catalog="kind">
    <header class="page-heading">
      <div>
        <p class="eyebrow">
          JOYFIT /
          {{ { stores: '门店', actions: '动作库', courses: '课程', activities: '活动' }[kind] }}
        </p>
        <h1>{{ titles[kind] }}</h1>
        <p class="page-description">{{ descriptions[kind] }}</p>
      </div>
    </header>
    <form v-if="kind !== 'activities'" class="filters" @submit.prevent="search">
      <label :for="`${kind}-category`"
        >{{ kind === 'stores' ? '省份' : '分类' }}
        <select :id="`${kind}-category`" v-model="selection">
          <option value="">{{ kind === 'stores' ? '全部省份' : '全部分类' }}</option>
          <option
            v-for="option in dictionaries.data.value ?? []"
            :key="option.value"
            :value="option.value"
          >
            {{ option.label }}
          </option>
        </select>
      </label>
      <label v-if="kind === 'stores'" for="store-type"
        >门店类型<select id="store-type" v-model="storeType">
          <option value="">全部类型</option>
          <option :value="1">铁馆</option>
          <option :value="2">商业私教馆</option>
        </select></label
      >
      <label v-else :for="`${kind}-difficulty`"
        >难度<select :id="`${kind}-difficulty`" v-model="difficulty">
          <option value="">全部难度</option>
          <option :value="1">入门</option>
          <option :value="2">进阶</option>
          <option :value="3">挑战</option>
        </select></label
      >
      <template v-if="kind === 'actions'"
        ><label for="action-keyword"
          >关键词<input
            id="action-keyword"
            v-model="keyword"
            type="search"
            placeholder="动作名称或器材" /></label
        ><button type="submit">搜索动作</button></template
      >
      <p v-if="keywordError" role="alert">{{ keywordError }}</p>
    </form>
    <p v-if="dictionaries.loading.value" role="status">
      正在加载{{ kind === 'stores' ? '省份' : '分类' }}…
    </p>
    <p v-if="dictionaries.error.value" role="alert">
      筛选字典暂不可用，仍可浏览全部内容。<button type="button" @click="loadOptions">
        重试筛选字典
      </button>
    </p>
    <PageState
      :loading="list.loading.value"
      :error="list.error.value"
      :empty="list.records.value.length === 0"
      :empty-text="kind === 'stores' ? '当前筛选暂无门店' : '当前筛选暂无内容'"
      @retry="list.refresh"
    >
      <div class="content-grid">
        <article
          v-for="item in cards"
          :key="item.id"
          class="content-card"
          data-testid="public-card"
        >
          <SafeImage
            v-if="item.image || kind === 'actions' || kind === 'stores'"
            :src="item.image"
            :alt="item.title"
          />
          <div class="card-copy">
            <p v-if="item.status" class="status">{{ item.status }}</p>
            <h2>
              <RouterLink :to="`/${kind}/${item.id}`">{{ item.title }}</RouterLink>
            </h2>
            <p class="meta">{{ item.meta.join(' · ') }}</p>
            <p class="summary">{{ item.body }}</p>
            <RouterLink :to="`/${kind}/${item.id}`"
              >查看{{
                { stores: '门店', actions: '动作', courses: '课程', activities: '活动' }[kind]
              }}详情</RouterLink
            >
          </div>
        </article>
      </div>
    </PageState>
    <AppPagination
      :page="list.page.value"
      :size="list.size.value"
      :total="list.total.value"
      :disabled="list.loading.value"
      @update:page="list.setPage"
      @update:size="list.setSize"
    />
    <StoreMap v-if="kind === 'stores'" :stores="currentStores" />
    <p v-if="kind === 'activities'" class="scope-note">
      本页展示活动信息；目前不提供在线报名、预约或支付。
    </p>
  </section>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: end;
  margin-bottom: 24px;
  padding: 18px;
  background: #fff;
  border: 1px solid #e6e7ec;
  border-radius: 8px;
}
.filters label {
  display: grid;
  gap: 8px;
  font-size: 14px;
}
select,
input {
  min-height: 38px;
  padding: 7px 10px;
  border: 1px solid #c7c8d0;
  border-radius: 4px;
  color: #282831;
  background: #fff;
  font: inherit;
  max-width: 100%;
}
button {
  padding: 9px 14px;
  min-height: 38px;
  cursor: pointer;
  border: 1px solid #c64d20;
  color: #a73e18;
  background: #fff1eb;
  border-radius: 4px;
}
.content-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 22px;
}
.content-card {
  background: #fff;
  border: 1px solid #e6e7ec;
  border-radius: 8px;
  overflow: hidden;
  min-width: 0;
}
.content-card :deep(img) {
  width: 100%;
  height: 210px;
  object-fit: cover;
  display: block;
}
.content-card :deep(.image-fallback) {
  width: 100%;
  min-height: 130px;
  border: 0;
  border-bottom: 1px solid #e6e7ec;
  border-radius: 0;
}
.card-copy {
  padding: 22px;
}
h2 {
  margin: 0 0 12px;
  font-size: 20px;
  overflow-wrap: anywhere;
}
h2 a {
  color: #282831;
}
.meta {
  color: #686873;
  font-size: 13px;
  line-height: 1.8;
}
.summary {
  color: #4e4e59;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.8;
}
.status {
  margin: 0 0 12px;
  color: #a14723;
  font-size: 13px;
}
@media (max-width: 640px) {
  .content-grid {
    grid-template-columns: 1fr;
    gap: 16px;
  }
  .filters label {
    width: 100%;
  }
  input,
  select {
    width: 100%;
  }
}
</style>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ApiError } from '../../api/http'
import {
  activityTiming,
  difficultyLabel,
  getPublicDetail,
  resourceId,
  storeTypeLabel,
} from '../../api/public'
import type { Action, Activity, CatalogItems, CatalogKind, Course, Store } from '../../types/public'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { useSessionStore } from '../../stores/session'
import PageState from '../PageState.vue'
import SafeImage from '../SafeImage.vue'
import FavoriteButton from './FavoriteButton.vue'
import StoreMap from './StoreMap.vue'
const props = defineProps<{ kind: CatalogKind }>()
const route = useRoute()
const session = useSessionStore()
const request = useLatestRequest<CatalogItems[CatalogKind]>()
const id = computed(() =>
  resourceId(
    route.params[
      { stores: 'storeId', actions: 'actionId', courses: 'courseId', activities: 'activityId' }[
        props.kind
      ]
    ],
  ),
)
async function load() {
  request.reset()
  await request.run((signal) => {
    if (!id.value) throw new ApiError(400, '内容编号无效，请从列表重新选择。')
    return getPublicDetail(props.kind, id.value, signal)
  })
}
watch([() => props.kind, id, () => session.generation], () => void load(), { immediate: true })
const store = computed(() =>
  props.kind === 'stores' ? (request.data.value as Store | undefined) : undefined,
)
const action = computed(() =>
  props.kind === 'actions' ? (request.data.value as Action | undefined) : undefined,
)
const course = computed(() =>
  props.kind === 'courses' ? (request.data.value as Course | undefined) : undefined,
)
const activity = computed(() =>
  props.kind === 'activities' ? (request.data.value as Activity | undefined) : undefined,
)
const name = computed(
  () =>
    store.value?.storeName ||
    action.value?.actionName ||
    course.value?.courseName ||
    activity.value?.title ||
    '内容详情',
)
</script>

<template>
  <section class="public-detail" :data-detail="kind">
    <RouterLink :to="`/${kind}`"
      >返回{{
        { stores: '门店', actions: '动作', courses: '课程', activities: '活动' }[kind]
      }}列表</RouterLink
    >
    <PageState :loading="request.loading.value" :error="request.error.value" @retry="load">
      <article v-if="request.data.value" class="detail-content">
        <p class="eyebrow">JOYFIT / 详情</p>
        <h1>{{ name }}</h1>
        <template v-if="store">
          <p class="tags">
            {{ storeTypeLabel(store.storeType) }} ·
            {{ store.isOperating === 1 ? '营业中' : '休息中' }}
          </p>
          <SafeImage :src="store.storeImageUrl" :alt="store.storeName" />
          <dl>
            <div>
              <dt>门店地址</dt>
              <dd>
                {{
                  [store.provinceName, store.city, store.district, store.address]
                    .filter(Boolean)
                    .join(' ') || '地址待更新'
                }}
              </dd>
            </div>
            <div>
              <dt>营业时间</dt>
              <dd>{{ store.businessHours || '营业时间待更新' }}</dd>
            </div>
            <div>
              <dt>联系电话</dt>
              <dd>{{ store.storePhone || '联系电话待更新' }}</dd>
            </div>
          </dl>
          <h2>门店介绍</h2>
          <p class="body-copy">{{ store.storeIntroduction || '门店介绍待更新' }}</p>
          <StoreMap :stores="[store]" />
        </template>
        <template v-else-if="action">
          <p class="tags">
            {{ difficultyLabel(action.actionDifficulty) }} ·
            {{ storeTypeLabel(action.applicableStoreType) }}
          </p>
          <SafeImage :src="action.actionImageUrl" :alt="action.actionName" />
          <dl>
            <div>
              <dt>适用器材</dt>
              <dd>{{ action.applicableEquipment || '徒手/通用' }}</dd>
            </div>
          </dl>
          <h2>动作步骤指南</h2>
          <p class="body-copy">{{ action.actionSteps || '动作步骤待更新' }}</p>
          <h2>注意事项</h2>
          <p class="body-copy">{{ action.attentionPoints || '注意事项待更新' }}</p>
          <FavoriteButton
            :id="action.actionId"
            :key="`actions:${action.actionId}`"
            kind="actions"
          />
        </template>
        <template v-else-if="course">
          <p class="tags">{{ difficultyLabel(course.courseDifficulty) }}</p>
          <dl>
            <div>
              <dt>课程时长</dt>
              <dd>
                {{
                  course.durationMinutes === null ? '时长待更新' : `${course.durationMinutes}分钟`
                }}
              </dd>
            </div>
            <div>
              <dt>最多人数</dt>
              <dd>
                {{ course.maxParticipants === null ? '人数待更新' : `${course.maxParticipants}人` }}
              </dd>
            </div>
          </dl>
          <h2>课程介绍</h2>
          <p class="body-copy">{{ course.description || '课程介绍待更新' }}</p>
          <h2>排课说明</h2>
          <p class="body-copy">{{ course.scheduleInfo || '排课信息待更新，请联系门店。' }}</p>
          <FavoriteButton
            :id="course.courseId"
            :key="`courses:${course.courseId}`"
            kind="courses"
          />
        </template>
        <template v-else-if="activity">
          <p class="tags">{{ activity.status }} · {{ activityTiming(activity) }}</p>
          <dl>
            <div>
              <dt>活动日期</dt>
              <dd>{{ activity.eventDate }}</dd>
            </div>
            <div>
              <dt>活动地点</dt>
              <dd>{{ activity.location }}</dd>
            </div>
            <div>
              <dt>活动标签</dt>
              <dd>{{ activity.tags || '未设置' }}</dd>
            </div>
            <div>
              <dt>活动规模</dt>
              <dd>{{ activity.scale || '未设置' }}</dd>
            </div>
            <div>
              <dt>奖品说明</dt>
              <dd>{{ activity.prize || '未设置' }}</dd>
            </div>
          </dl>
          <h2>活动详情</h2>
          <p class="body-copy">{{ activity.description }}</p>
          <p class="scope-note">本页仅展示活动信息，目前不提供在线报名、预约或支付。</p>
        </template>
      </article>
    </PageState>
  </section>
</template>

<style scoped>
.detail-content {
  margin-top: 24px;
  background: #fff;
  padding: 28px;
  border: 1px solid #e6e7ec;
  border-radius: 8px;
}
.detail-content :deep(img) {
  max-width: 100%;
  max-height: 440px;
  object-fit: contain;
  display: block;
  margin-block: 24px;
}
.detail-content :deep(.image-fallback) {
  margin-top: 16px;
  min-width: 160px;
}
h1,
h2,
dd {
  overflow-wrap: anywhere;
}
h2 {
  font-size: 20px;
  margin-top: 28px;
}
.tags {
  color: #a14723;
  font-size: 14px;
  line-height: 1.8;
}
dl {
  margin-block: 24px;
}
dl div {
  display: grid;
  grid-template-columns: 100px minmax(0, 1fr);
  border-bottom: 1px solid #ececf0;
  padding: 14px 0;
  gap: 16px;
}
dt {
  color: #686873;
}
dd {
  margin: 0;
  line-height: 1.7;
}
.body-copy {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.9;
}
@media (max-width: 640px) {
  .detail-content {
    padding: 20px;
  }
  dl div {
    grid-template-columns: 1fr;
    gap: 6px;
  }
}
</style>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Store } from '../../types/public'
import { loadMapSdk } from './mapLoader'
import type { MapHandle } from './mapLoader'
const props = defineProps<{ stores: Store[] }>()
const container = ref<HTMLElement | null>(null)
const state = ref<'loading' | 'ready' | 'unavailable'>('loading')
const explanation = ref('')
const located = computed(() =>
  props.stores.filter(
    (store) =>
      typeof store.storeLng === 'number' &&
      typeof store.storeLat === 'number' &&
      Number.isFinite(store.storeLng) &&
      Number.isFinite(store.storeLat) &&
      Math.abs(store.storeLng) <= 180 &&
      Math.abs(store.storeLat) <= 90,
  ),
)
let mounted = false
let epoch = 0
let map: MapHandle | undefined
async function renderMap() {
  if (!mounted || !container.value) return
  const current = ++epoch
  map?.destroy()
  map = undefined
  state.value = 'loading'
  const key = import.meta.env.VITE_AMAP_JS_KEY as string | undefined
  if (!key) {
    explanation.value = '地图未配置，可继续查看门店地址、营业时间与联系方式。'
    state.value = 'unavailable'
    return
  }
  if (!located.value.length) {
    explanation.value = '当前门店暂未提供有效坐标，请以门店文字地址为准。'
    state.value = 'unavailable'
    return
  }
  try {
    const sdk = await loadMapSdk(key)
    if (!mounted || current !== epoch || !container.value) return
    const stores = located.value
    const first = stores[0]!
    map = new sdk.Map(container.value, { center: [first.storeLng!, first.storeLat!], zoom: 12 })
    for (const store of stores)
      map.add(
        new sdk.Marker({ position: [store.storeLng!, store.storeLat!], title: store.storeName }),
      )
    if (stores.length > 1) map.setFitView?.()
    state.value = 'ready'
  } catch {
    if (!mounted || current !== epoch) return
    map?.destroy()
    map = undefined
    explanation.value = '地图加载失败，可继续通过门店文字信息查询或联系门店。'
    state.value = 'unavailable'
  }
}
onMounted(() => {
  mounted = true
  void renderMap()
})
watch(
  () => props.stores,
  () => void renderMap(),
  { deep: true },
)
onBeforeUnmount(() => {
  mounted = false
  epoch++
  map?.destroy()
})
</script>

<template>
  <section class="store-map" aria-label="门店地图">
    <div
      ref="container"
      class="map-canvas"
      :class="{ hidden: state === 'unavailable' }"
      aria-label="门店位置地图"
    ></div>
    <p v-if="state === 'loading'" role="status">正在加载门店地图…</p>
    <div v-else-if="state === 'unavailable'" class="map-fallback" role="status">
      <h2>地图暂不可用</h2>
      <p>{{ explanation }}</p>
      <button type="button" @click="renderMap">重新加载地图</button>
    </div>
    <p v-if="located.length" class="coordinates">
      当前页门店坐标：<span v-for="store in located" :key="store.storeId"
        >{{ store.storeName }}（{{ store.storeLng }}, {{ store.storeLat }}）
      </span>
    </p>
  </section>
</template>

<style scoped>
.store-map {
  border: 1px solid #e6e7ec;
  background: #fff;
  border-radius: 8px;
  overflow: hidden;
  margin-block: 24px;
}
.map-canvas {
  width: 100%;
  min-height: 330px;
}
.hidden {
  display: none;
}
.map-fallback {
  padding: 24px;
  background: #f7f8fa;
}
.map-fallback h2 {
  font-size: 18px;
  margin-top: 0;
}
.map-fallback p,
.coordinates {
  color: #686873;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.coordinates {
  margin: 0;
  padding: 14px 24px;
  font-size: 13px;
  border-top: 1px solid #e6e7ec;
}
button {
  cursor: pointer;
  background: #fff;
  border: 1px solid #c64d20;
  color: #a73e18;
  padding: 8px 12px;
  border-radius: 4px;
}
</style>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getSlogans } from '../../api/public'
import type { Slogan } from '../../types/public'
import { usePagedQuery } from '../../composables/usePagedQuery'
import { useSessionStore } from '../../stores/session'
import AppPagination from '../../components/AppPagination.vue'
import PageState from '../../components/PageState.vue'
import SafeImage from '../../components/SafeImage.vue'
const session = useSessionStore()
const slogans = usePagedQuery<Slogan, Record<string, never>>(
  ({ page, size, signal }) => getSlogans({ page, size, signal }),
  { filters: {} },
)
const hero = computed(() => slogans.records.value[0])
watch(
  () => session.generation,
  () => void slogans.refresh(),
  { flush: 'post' },
)
</script>

<template>
  <div class="public-home">
    <section class="home-hero">
      <div class="hero-copy">
        <p class="eyebrow">MOVE AT YOUR OWN PACE.</p>
        <h1>去练，<br /><span>就现在。</span></h1>
        <p class="page-description">
          不必等状态满分，也不用和谁比较。<br />从今天的这一练开始，找到自己的节奏。
        </p>
        <div class="hero-actions">
          <RouterLink class="primary-link" to="/stores">找到我的门店 →</RouterLink
          ><RouterLink to="/courses">探索课程</RouterLink>
        </div>
        <p class="hero-caption">JOYFIT TRAINING CLUB · 你的日常训练场</p>
      </div>
      <div class="hero-visual">
        <SafeImage
          :src="hero?.sloganImageUrl || '/images/training-floor.jpg'"
          :alt="hero?.sloganImageUrl ? hero.sloganName : '健身房训练空间品牌示意图'"
        />
        <p>让运动成为日常，<br />让坚持多一点快乐。</p>
      </div>
    </section>
    <nav class="training-index" aria-label="探索乐练">
      <RouterLink to="/actions"
        ><span>01 /</span><strong>把动作练对</strong
        ><small>查看动作示范与训练要点 →</small></RouterLink
      ><RouterLink to="/courses"
        ><span>02 /</span><strong>跟着课程练</strong
        ><small>发现适合自己的训练方式 →</small></RouterLink
      ><RouterLink to="/forum"
        ><span>03 /</span><strong>和同好一起</strong><small>分享训练日常与进步 →</small></RouterLink
      >
    </nav>
    <section class="club-notes" aria-labelledby="slogan-heading">
      <header>
        <p class="eyebrow">WORDS FROM THE CLUB</p>
        <h2 id="slogan-heading">乐练，想和你说。</h2>
      </header>
      <PageState
        :loading="slogans.loading.value"
        :error="slogans.error.value"
        :empty="slogans.records.value.length === 0"
        empty-text="暂无品牌动态，你仍可探索门店与课程。"
        @retry="slogans.refresh"
        ><article v-for="item in slogans.records.value" :key="item.sloganId">
          <h3>{{ item.sloganName }}</h3>
          <p>{{ item.sloganContent }}</p>
        </article></PageState
      ><AppPagination
        :page="slogans.page.value"
        :size="slogans.size.value"
        :total="slogans.total.value"
        :disabled="slogans.loading.value"
        @update:page="slogans.setPage"
        @update:size="slogans.setSize"
      />
    </section>
    <section class="club-invite">
      <h2>从一次开始，<br />让下一次更容易。</h2>
      <RouterLink to="/activities">看看最近的活动 →</RouterLink>
    </section>
  </div>
</template>

<style scoped>
.home-hero {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 40px;
}
.hero-copy {
  padding-block: 20px;
}
h1 {
  font-size: clamp(54px, 7vw, 88px);
  font-weight: 800;
  line-height: 1.18;
  letter-spacing: -0.04em;
  margin: 20px 0;
}
h1 span {
  color: #e55d2b;
}
.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 28px;
  align-items: center;
  margin-top: 30px;
}
.primary-link {
  background: #e55d2b;
  color: #fff;
  padding: 13px 18px;
  border-radius: 4px;
  text-decoration: none;
}
.hero-caption {
  margin-top: 40px;
  font-size: 12px;
  color: #686873;
}
.hero-visual {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: end;
  min-height: 360px;
  background: #25252c;
  color: #fff;
  overflow: hidden;
  border-radius: 8px;
}
.hero-visual :deep(img) {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0.5;
}
.hero-visual :deep(.image-fallback) {
  position: absolute;
  inset: 0;
  background: #25252c;
  border: none;
  color: #a9a9b0;
  border-radius: 0;
}
.hero-visual > p {
  position: relative;
  margin: 0;
  padding: 28px;
  font-size: 25px;
  line-height: 1.6;
  background: linear-gradient(transparent, #25252c);
}
.training-index {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-block: 1px solid #d9d9e0;
  margin-block: 40px;
  padding: 24px 0;
}
.training-index a {
  display: grid;
  gap: 12px;
  padding: 12px 24px;
  border-right: 1px solid #d9d9e0;
  text-decoration: none;
  color: #282831;
}
.training-index a:last-child {
  border: none;
}
.training-index span {
  color: #c64d20;
  font-size: 12px;
}
.training-index strong {
  font-size: 20px;
}
.training-index small {
  color: #686873;
  line-height: 1.7;
}
.club-notes h2,
.club-invite h2 {
  font-size: 26px;
}
.club-notes article {
  padding-block: 18px;
  border-bottom: 1px solid #dedee6;
}
.club-notes article h3 {
  margin-top: 0;
}
.club-notes article p {
  color: #686873;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.club-invite {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  justify-content: space-between;
  gap: 24px;
  margin-top: 48px;
}
@media (max-width: 700px) {
  .home-hero {
    grid-template-columns: 1fr;
    gap: 24px;
  }
  .hero-visual {
    min-height: 260px;
  }
  .training-index {
    grid-template-columns: 1fr;
  }
  .training-index a {
    padding: 20px 0;
    border-right: 0;
    border-bottom: 1px solid #d9d9e0;
  }
}
</style>

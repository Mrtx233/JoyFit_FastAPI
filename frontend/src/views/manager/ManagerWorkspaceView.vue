<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import ManagerStorePanel from './ManagerStorePanel.vue'
import ManagerPeoplePanel from './ManagerPeoplePanel.vue'
import ManagerSchedulePanel from './ManagerSchedulePanel.vue'
import SelfCredentialsPanel from '../../components/SelfCredentialsPanel.vue'
import { useSessionStore } from '../../stores/session'

const session = useSessionStore()
const section = ref('store')
const tabs = [
  { key: 'store', title: '本店信息', hint: '门店资料与营业信息' },
  { key: 'people', title: '本店人员', hint: '会员、教练与会员期限' },
  { key: 'schedule', title: '本店课表', hint: '排课、取消与冲突提示' },
  { key: 'security', title: '本人安全', hint: '本人的手机号与密码' },
]
const displayName = computed(() => session.user?.realName || session.user?.username || '店长')
</script>

<template>
  <section class="personal-workspace manager-workspace" aria-labelledby="manager-heading">
    <header class="workspace-intro">
      <div>
        <p class="eyebrow">JOYFIT / MANAGER SPACE</p>
        <h1 id="manager-heading">店长工作台</h1>
        <p class="page-description">{{ displayName }}，维护当前所属门店的信息、人员与课程安排。</p>
      </div>
      <RouterLink class="public-link" to="/">返回乐练首页</RouterLink>
    </header>
    <div class="personal-layout">
      <nav class="personal-nav" aria-label="店长工作台">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          :aria-current="section === tab.key ? 'page' : undefined"
          @click="section = tab.key"
        >
          <strong>{{ tab.title }}</strong><span>{{ tab.hint }}</span>
        </button>
        <RouterLink to="/session">会话与安全</RouterLink>
      </nav>
      <main class="personal-content">
        <ManagerStorePanel v-if="section === 'store'" />
        <ManagerPeoplePanel v-else-if="section === 'people'" />
        <ManagerSchedulePanel v-else-if="section === 'schedule'" />
        <SelfCredentialsPanel v-else home-path="/manager" />
      </main>
    </div>
  </section>
</template>

<style scoped src="../personal/personalWorkspace.css"></style>

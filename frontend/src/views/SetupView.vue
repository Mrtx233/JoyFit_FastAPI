<script setup lang="ts">
import { onMounted } from 'vue'
import { ElAlert, ElButton } from 'element-plus'
import HealthStatusCard from '../components/HealthStatusCard.vue'
import { useHealthStore } from '../stores/health'

const health = useHealthStore()
onMounted(() => void health.refresh())
</script>

<template>
  <section aria-labelledby="setup-heading">
    <div class="page-heading">
      <div>
        <p class="eyebrow">JOYFIT / 服务检查</p>
        <h1 id="setup-heading">服务连通性检查</h1>
        <p class="page-description">公共内容与登录注册已接通，服务状态以下方真实检查为准。</p>
      </div>
      <ElButton
        type="primary"
        :loading="health.checking"
        :disabled="health.checking"
        data-testid="refresh-health"
        @click="health.refresh"
      >
        重新检查
      </ElButton>
    </div>

    <ElAlert
      title="服务就绪状态来自真实接口，数据库迁移需显式执行。"
      description="未迁移时显示 503 / notReady；数据库与必要迁移核验通过后显示 200 / ready。"
      type="info"
      :closable="false"
      show-icon
    />

    <div class="health-grid" aria-live="polite" :aria-busy="health.checking">
      <HealthStatusCard title="进程存活" endpoint="GET /api/health/live" :result="health.live" />
      <HealthStatusCard title="服务就绪" endpoint="GET /api/health/ready" :result="health.ready" />
    </div>
    <p class="scope-note">
      会员、教练及管理工作台在步骤18—20接入；本页仅显示服务连通与数据库就绪状态。
    </p>
  </section>
</template>

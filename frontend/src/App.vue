<script setup lang="ts">
import { RouterView } from 'vue-router'
import { ElConfigProvider } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import AppLayout from './layouts/AppLayout.vue'
</script>

<template>
  <ElConfigProvider :locale="zhCn">
    <AppLayout>
      <RouterView />
    </AppLayout>
  </ElConfigProvider>
</template>

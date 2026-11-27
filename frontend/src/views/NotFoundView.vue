<script setup lang="ts">
import { RouterLink } from 'vue-router'
</script>

<template>
  <section class="not-found">
    <p class="eyebrow">404</p>
    <h1>页面不存在</h1>
    <p>当前仅提供步骤 02 的工程骨架首页。</p>
    <RouterLink to="/">返回服务检查</RouterLink>
  </section>
</template>

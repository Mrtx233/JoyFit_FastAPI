<script setup lang="ts">
import { RouterLink } from 'vue-router'
</script>

<template>
  <section class="not-found" aria-labelledby="not-found-heading">
    <p class="eyebrow">404</p>
    <h1 id="not-found-heading">页面不存在</h1>
    <p>请检查地址，或通过服务检查与当前会话入口继续。</p>
    <RouterLink to="/">返回服务检查</RouterLink>
  </section>
</template>

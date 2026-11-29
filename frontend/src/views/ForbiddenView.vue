<script setup lang="ts">
import { RouterLink } from 'vue-router'
</script>

<template>
  <section aria-labelledby="forbidden-heading">
    <p class="eyebrow">403</p>
    <h1 id="forbidden-heading">无权访问此页面</h1>
    <p class="page-description">当前账号的角色或功能权限不允许访问此入口。登录状态已保留。</p>
    <p><RouterLink to="/session">查看当前会话</RouterLink></p>
    <RouterLink to="/">返回服务检查</RouterLink>
  </section>
</template>

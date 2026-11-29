<script setup lang="ts">
import { computed } from 'vue'
import { useSessionStore } from '../stores/session'
import { canAccess } from '../router/access'

const props = withDefaults(
  defineProps<{
    roles?: readonly number[]
    permissions?: readonly string[]
    mode?: 'all' | 'any'
  }>(),
  { roles: () => [], permissions: () => [], mode: 'all' },
)
const session = useSessionStore()
const allowed = computed(() =>
  canAccess(session, {
    roles: props.roles,
    permissions: props.permissions,
    permissionMode: props.mode,
  }),
)
</script>

<template>
  <slot v-if="allowed" />
  <slot v-else name="fallback" />
</template>

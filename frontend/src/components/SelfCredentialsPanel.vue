<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { changePassword, updateProfile } from '../api/profile'
import { ApiError, StaleSessionError } from '../api/http'
import { useSessionStore } from '../stores/session'
import { useSubmitLock } from '../composables/useSubmitLock'

const props = defineProps<{ homePath: '/manager' | '/admin' | '/user' | '/coach' }>()
const session = useSessionStore()
const router = useRouter()
const active = ref(true)
const phone = ref(session.user?.phone ?? '')
const baseline = ref(session.user?.phone ?? '')
const password = reactive({ oldPassword: '', newPassword: '', confirmNewPassword: '' })
const notice = ref('')
const validation = ref('')
const allowed = computed(
  () =>
    session.authenticated &&
    (session.permissions.includes('profile:update') ||
      (session.user?.roleId === 2 && session.permissions.includes('manager:self:update')) ||
      ([3, 4].includes(session.user?.roleId ?? 0) &&
        session.permissions.includes('member:self:update'))),
)
const save = useSubmitLock(() => `${session.user?.userId}:${props.homePath}`)
function clearPasswords() {
  password.oldPassword = ''
  password.newPassword = ''
  password.confirmNewPassword = ''
}
watch(
  () => [session.generation, session.user?.userId],
  () => {
    phone.value = session.user?.phone ?? ''
    baseline.value = phone.value
    clearPasswords()
    notice.value = ''
    validation.value = ''
  },
  { flush: 'sync' },
)
watch(
  allowed,
  (value) => {
    if (!value) {
      save.cancel()
      clearPasswords()
      phone.value = baseline.value
      notice.value = ''
    }
  },
  { flush: 'sync' },
)
onBeforeUnmount(() => {
  active.value = false
  clearPasswords()
})

async function submit(kind: 'phone' | 'password') {
  if (save.pending.value) return
  const initiatingGeneration = session.generation
  const userId = session.user?.userId
  const destination = props.homePath
  const snapshot = session.capture()
  const current = () =>
    session.isCurrent(snapshot) &&
    snapshot.generation === initiatingGeneration &&
    active.value &&
    allowed.value &&
    session.user?.userId === userId &&
    props.homePath === destination
  if (!current()) return
  notice.value = ''
  validation.value = ''
  const nextPhone = phone.value.trim() || null
  if (kind === 'phone') {
    if (nextPhone && !/^1[3-9][0-9]{9}$/.test(nextPhone)) validation.value = '手机号格式无效。'
    else if (nextPhone === (baseline.value || null)) validation.value = '手机号没有变化。'
  } else {
    if (!password.oldPassword) validation.value = '请输入当前密码。'
    else if ([...password.newPassword].length < 6) validation.value = '新密码至少需要6个字符。'
    else if (new TextEncoder().encode(password.newPassword).length > 72)
      validation.value = '新密码UTF-8长度不能超过72字节。'
    else if (password.newPassword !== password.confirmNewPassword)
      validation.value = '两次输入的新密码不一致。'
  }
  if (validation.value) return
  const passwordInput = { ...password }
  const result = await save.run(
    async (signal) => {
      if (!current()) throw new StaleSessionError()
      if (kind === 'password') return changePassword(passwordInput, signal)
      const response = await updateProfile({ phone: nextPhone }, signal)
      if (response.user.userId !== userId) throw new ApiError(0, '本人资料响应归属不一致')
      return response
    },
    { validate: current },
  )
  if (!result || !current()) return
  if (kind === 'phone' && 'user' in result && !result.reauthRequired) {
    session.user = result.user
    phone.value = result.user.phone ?? ''
    baseline.value = phone.value
    notice.value = '本人手机号已保存。'
    return
  }
  try {
    await router.replace({
      path: '/login',
      query: { redirect: destination, reason: 'credentials-updated' },
    })
  } finally {
    session.clearIfCurrent(snapshot)
    clearPasswords()
  }
}
</script>

<template>
  <section class="credentials-panel" aria-labelledby="credentials-heading">
    <p class="eyebrow">YOUR ACCOUNT SECURITY</p>
    <h2 id="credentials-heading">本人账号安全</h2>
    <p>账号：{{ session.user?.username }}。本页仅修改本人手机号和密码。</p>
    <p v-if="!allowed" role="status">当前授权不包含本人手机号或密码修改。</p>
    <template v-else>
      <form class="self-phone-form" @submit.prevent="submit('phone')">
        <label
          >本人手机号<input
            v-model="phone"
            autocomplete="tel"
            inputmode="tel"
            :disabled="save.pending.value"
        /></label>
        <small>留空并保存可清除手机号。</small>
        <button type="submit" :disabled="save.pending.value">保存本人手机号</button>
      </form>
      <form class="self-password-form" @submit.prevent="submit('password')">
        <h3>修改本人密码</h3>
        <label
          >当前密码<input
            v-model="password.oldPassword"
            type="password"
            autocomplete="current-password"
            :disabled="save.pending.value"
        /></label>
        <label
          >新密码<input
            v-model="password.newPassword"
            type="password"
            autocomplete="new-password"
            :disabled="save.pending.value"
        /></label>
        <label
          >确认新密码<input
            v-model="password.confirmNewPassword"
            type="password"
            autocomplete="new-password"
            :disabled="save.pending.value"
        /></label>
        <small>至少6个字符、UTF-8最多72字节；空格保留。修改后需重新登录。</small>
        <button type="submit" :disabled="save.pending.value">更新本人密码并重新登录</button>
      </form>
    </template>
    <p v-if="validation || save.error.value" role="alert" class="error-note">
      {{ validation || save.error.value }}
    </p>
    <p v-if="notice" role="status" class="success-note">{{ notice }}</p>
  </section>
</template>

<style scoped>
.credentials-panel {
  padding: clamp(18px, 3vw, 30px);
  background: white;
  border: 1px solid #e3e4e9;
  border-radius: 10px;
}
h2 {
  margin: 4px 0 18px;
}
p,
small {
  color: #686873;
  line-height: 1.7;
}
form {
  display: grid;
  gap: 14px;
  max-width: 480px;
  margin: 24px 0;
}
label {
  display: grid;
  gap: 7px;
}
input {
  font: inherit;
  width: 100%;
  border: 1px solid #cfd0d7;
  border-radius: 5px;
  padding: 10px;
}
button {
  justify-self: start;
  border: 0;
  border-radius: 5px;
  color: white;
  background: #cf4f22;
  padding: 11px 18px;
  cursor: pointer;
}
button:disabled {
  opacity: 0.65;
  cursor: wait;
}
.error-note {
  color: #a12e23;
}
.success-note {
  color: #247346;
}
</style>

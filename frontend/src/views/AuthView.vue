<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ElButton } from 'element-plus'
import { register } from '../api/auth'
import { ApiError, isDiscardedError } from '../api/http'
import { useSessionStore } from '../stores/session'
import { loginDestination, safeRedirect } from '../router/guards'
import { validateAuth } from '../composables/authValidation'
import type { AuthDraft, AuthErrors, AuthMode } from '../composables/authValidation'

const props = defineProps<{ mode: AuthMode }>()
const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const draft = reactive<AuthDraft>({
  username: '',
  password: '',
  confirmPassword: '',
  phone: '',
  realName: '',
})
const errors = ref<AuthErrors>({})
const pending = ref(false)
const failure = ref('')
const registered = ref(false)
const registering = computed(() => props.mode === 'register')
const redirect = computed(() => safeRedirect(route.query.redirect))
const opposite = computed(() => ({
  path: registering.value ? '/login' : '/register',
  query: redirect.value ? { redirect: redirect.value } : {},
}))
let version = 0
let mounted = true
let controller: AbortController | undefined

function clearPasswords() {
  draft.password = ''
  draft.confirmPassword = ''
}
function reset() {
  version++
  controller?.abort()
  pending.value = false
  failure.value = ''
  errors.value = {}
  registered.value = false
  clearPasswords()
}
watch(() => [props.mode, route.fullPath], reset, { flush: 'sync' })
watch(
  () => session.generation,
  () => {
    clearPasswords()
    registered.value = false
    if (props.mode === 'register') {
      draft.username = ''
      draft.realName = ''
      draft.phone = ''
    }
    failure.value = ''
    errors.value = {}
  },
  { flush: 'sync' },
)
onBeforeUnmount(() => {
  mounted = false
  reset()
})

async function submit() {
  if (pending.value) return
  pending.value = true
  failure.value = ''
  registered.value = false
  const originalGeneration = session.generation
  const snapshot = session.capture()
  if (snapshot.generation !== originalGeneration) {
    pending.value = false
    return
  }
  errors.value = validateAuth(draft, props.mode)
  if (Object.keys(errors.value).length) {
    pending.value = false
    return
  }
  const ticket = ++version
  const mode = props.mode
  const target = redirect.value
  const input = {
    ...draft,
    username: draft.username.trim(),
    realName: draft.realName.trim() || null,
  }
  const request = new AbortController()
  controller = request
  const active = () => mounted && ticket === version && !request.signal.aborted
  try {
    if (mode === 'register') {
      await register(input, request.signal)
      if (!active() || !session.isCurrent(snapshot)) return
      registered.value = true
      clearPasswords()
    } else {
      const accepted = await session.login(
        { username: input.username, password: input.password },
        request.signal,
      )
      if (!active() || !session.isCurrent(accepted)) return
      clearPasswords()
      await router.replace(loginDestination(target, session.user?.roleId))
    }
  } catch (error) {
    if (!active() || !session.isCurrent(snapshot) || isDiscardedError(error)) return
    failure.value = error instanceof ApiError ? error.message : '暂时无法完成操作，请稍后重试。'
    if (error instanceof ApiError) {
      for (const item of error.errors) {
        if (Object.hasOwn(draft, item.field))
          errors.value[item.field as keyof AuthDraft] = item.message
      }
    }
  } finally {
    if (ticket === version) {
      pending.value = false
      controller = undefined
    }
  }
}
</script>

<template>
  <div class="auth-shell">
    <section class="auth-intro">
      <p class="eyebrow">
        {{ registering ? 'YOUR FIRST STEP STARTS HERE' : 'GOOD TO HAVE YOU BACK' }}
      </p>
      <h1>{{ registering ? '新的日常，从这一练开始。' : '好久不见，今天也一起练。' }}</h1>
      <p class="page-description">
        {{
          registering
            ? '创建乐练账号，收藏训练动作、探索课程，和同好分享每一点进步。'
            : '登录乐练账号，回到熟悉的训练节奏。'
        }}
      </p>
      <RouterLink to="/">返回首页</RouterLink>
      <figure class="auth-photo">
        <img src="/images/training-floor.jpg" alt="乐练健身训练空间" width="600" height="320" />
      </figure>
    </section>
    <section class="auth-card" aria-labelledby="auth-heading">
      <h2 id="auth-heading">{{ registering ? '加入乐练' : '欢迎回来' }}</h2>
      <p v-if="session.authenticated" class="scope-note">
        {{
          registering
            ? '注册不会替换当前已登录的会话。'
            : '当前已有登录会话。登录其他账号会切换当前会话。'
        }}
      </p>
      <p v-if="route.query.reason === 'credentials-updated'" class="scope-note" role="status">
        账号凭据已更新，请使用新凭据重新登录。
      </p>
      <div v-if="registered" role="status" class="registration-success">
        <p>注册成功，请登录。</p>
        <p>新账号为普通会员；门店及会员期限由有权人员另行维护。</p>
        <RouterLink :to="opposite">前往登录</RouterLink>
      </div>
      <form
        v-else
        :data-testid="registering ? 'register-form' : 'login-form'"
        novalidate
        :aria-busy="pending"
        @submit.prevent="submit"
      >
        <div class="auth-field">
          <label for="auth-username">用户名</label>
          <input
            id="auth-username"
            v-model="draft.username"
            autocomplete="username"
            :disabled="pending"
            :aria-invalid="Boolean(errors.username)"
            :aria-describedby="errors.username ? 'error-username' : undefined"
          />
          <p v-if="errors.username" id="error-username" class="field-error">
            {{ errors.username }}
          </p>
        </div>
        <template v-if="registering">
          <div class="auth-field">
            <label for="auth-name">姓名（可选）</label>
            <input
              id="auth-name"
              v-model="draft.realName"
              autocomplete="name"
              :disabled="pending"
              :aria-invalid="Boolean(errors.realName)"
            />
            <p v-if="errors.realName" class="field-error">{{ errors.realName }}</p>
          </div>
          <div class="auth-field">
            <label for="auth-phone">手机号</label>
            <input
              id="auth-phone"
              v-model="draft.phone"
              type="tel"
              inputmode="tel"
              autocomplete="tel"
              :disabled="pending"
              :aria-invalid="Boolean(errors.phone)"
            />
            <p v-if="errors.phone" class="field-error">{{ errors.phone }}</p>
          </div>
        </template>
        <div class="auth-field">
          <label for="auth-password">密码</label>
          <input
            id="auth-password"
            v-model="draft.password"
            type="password"
            :autocomplete="registering ? 'new-password' : 'current-password'"
            :disabled="pending"
            :aria-invalid="Boolean(errors.password)"
          />
          <p v-if="errors.password" class="field-error">{{ errors.password }}</p>
          <p class="field-hint">
            {{
              registering
                ? '至少6个字符，UTF-8最多72字节；密码中的空格会保留。'
                : '密码中的空格会原样保留。'
            }}
          </p>
        </div>
        <div v-if="registering" class="auth-field">
          <label for="auth-confirm">确认密码</label>
          <input
            id="auth-confirm"
            v-model="draft.confirmPassword"
            type="password"
            autocomplete="new-password"
            :disabled="pending"
            :aria-invalid="Boolean(errors.confirmPassword)"
          />
          <p v-if="errors.confirmPassword" class="field-error">{{ errors.confirmPassword }}</p>
        </div>
        <p v-if="failure" role="alert" class="field-error">{{ failure }}</p>
        <ElButton type="primary" native-type="submit" :loading="pending" :disabled="pending">{{
          registering ? '注册' : '登录'
        }}</ElButton>
        <p class="scope-note">
          <RouterLink :to="opposite">{{
            registering ? '已有账号，前往登录' : '还没有账号？创建账号'
          }}</RouterLink>
        </p>
      </form>
    </section>
  </div>
</template>

<style scoped>
.auth-shell {
  display: grid;
  grid-template-columns: 1fr 1fr;
  align-items: start;
  gap: 64px;
  padding-block: 20px;
}
.auth-intro {
  padding-top: 34px;
}
.auth-intro h1 {
  font-size: clamp(32px, 4vw, 48px);
  line-height: 1.3;
  max-width: 460px;
}
.auth-intro a {
  display: inline-block;
  margin-top: 30px;
}
.auth-photo {
  margin: 28px 0 0;
}
.auth-photo img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 8px;
}
.auth-card {
  background: #fff;
  border: 1px solid #e6e7ec;
  border-radius: 10px;
  padding: 32px;
}
.auth-card h2 {
  margin: 0 0 24px;
}
.auth-field {
  display: grid;
  gap: 8px;
  margin-bottom: 20px;
}
.auth-field label {
  font-size: 14px;
  font-weight: 600;
}
.auth-field input {
  width: 100%;
  padding: 11px 12px;
  font: inherit;
  border: 1px solid #c8c8d0;
  border-radius: 4px;
  background: #fff;
  color: inherit;
}
.auth-field input:disabled {
  background: #f4f6f9;
}
.auth-field input[aria-invalid='true'] {
  border-color: #b33a22;
}
.field-error {
  color: #a33820;
  line-height: 1.6;
  font-size: 14px;
  margin: 0;
  overflow-wrap: anywhere;
}
.field-hint {
  color: #686873;
  font-size: 12px;
  margin: 0;
  line-height: 1.6;
}
.auth-card form > button {
  width: 100%;
}
.registration-success {
  line-height: 1.9;
}
@media (max-width: 720px) {
  .auth-shell {
    grid-template-columns: minmax(0, 1fr);
    gap: 28px;
  }
  .auth-intro {
    padding-top: 0;
  }
  .auth-card {
    padding: 24px;
  }
}
</style>

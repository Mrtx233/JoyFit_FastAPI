<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppPagination from '../../components/AppPagination.vue'
import PersonalSchedulePanel from './PersonalSchedulePanel.vue'
import PersonalHistoryPanel from './PersonalHistoryPanel.vue'
import ImageUploadField from '../../components/ImageUploadField.vue'
import PageState from '../../components/PageState.vue'
import SafeImage from '../../components/SafeImage.vue'
import { getFavoritePage, setFavorite } from '../../api/favorites'
import type { FavoriteItem, FavoriteKind } from '../../api/favorites'
import { changePassword, getCurrentStore, getProfile, updateProfile } from '../../api/profile'
import type { Profile, ProfilePatch } from '../../api/profile'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { usePagedQuery } from '../../composables/usePagedQuery'
import { shanghaiDateKey } from '../../composables/useShanghaiDate'
import { useSubmitLock } from '../../composables/useSubmitLock'
import { useSessionStore } from '../../stores/session'
import { StaleSessionError } from '../../api/http'
import type { Store } from '../../types/public'

type Section = 'profile' | 'favorites' | 'schedule' | 'history'
interface ProfileDraft {
  username: string
  realName: string
  phone: string
  gender: string
  birthday: string
  heightCm: string
  weightKg: string
  avatarUrl: string | null
  intro: string
}
const session = useSessionStore()
const router = useRouter()
const activeSection = ref<Section>('profile')
const viewActive = ref(true)
const favoriteKind = ref<FavoriteKind>('actions')
const profileReader = useLatestRequest<Profile | null>()
const storeReader = useLatestRequest<Store | null>()
const avatarUploading = ref(false)
const profileFormKey = ref(0)
const profileNotice = ref('')
const passwordDraft = reactive({ oldPassword: '', newPassword: '', confirmNewPassword: '' })
const passwordValidation = ref('')
const profileDraft = reactive({
  username: '',
  realName: '',
  phone: '',
  gender: '',
  birthday: '',
  heightCm: '',
  weightKg: '',
  avatarUrl: null as string | null,
  intro: '',
})
const profileBaseline = ref<ProfileDraft>({ ...profileDraft })

const roleId = computed(() => session.user?.roleId)
const coach = computed(() => roleId.value === 4)
const profileReadable = computed(
  () =>
    session.permissions.includes('profile:all') ||
    (roleId.value === 1 && session.permissions.includes('admin:select')),
)
const currentStoreReadable = computed(
  () =>
    profileReadable.value ||
    (roleId.value === 2 && session.permissions.includes('manager:select')) ||
    ([3, 4].includes(roleId.value ?? 0) && session.permissions.includes('member:select')),
)
const favoritesReadable = computed(() => currentStoreReadable.value)
const profileReadyForEdit = computed(
  () =>
    profileReadable.value &&
    profileReader.data.value !== undefined &&
    !profileReader.loading.value &&
    !profileReader.error.value,
)
const profileWritable = computed(
  () => profileReadyForEdit.value && session.permissions.includes('profile:update'),
)
const phoneWritable = computed(
  () =>
    session.permissions.includes('profile:update') ||
    ([3, 4].includes(roleId.value ?? 0) && session.permissions.includes('member:self:update')),
)
const passwordWritable = phoneWritable
const avatarWritable = computed(
  () => profileWritable.value && session.permissions.includes('profile:upload'),
)
const displayName = computed(() => session.user?.realName || session.user?.username || '乐练会员')
const profileBusy = computed(() => avatarUploading.value)
const profileSave = useSubmitLock(
  () => `profile:${session.user?.userId ?? 'none'}:${activeSection.value}:${profileFormKey.value}`,
  profileBusy,
)
const passwordSave = useSubmitLock(
  () => `password:${session.user?.userId ?? 'none'}:${activeSection.value}`,
)
const removingFavoriteKey = ref<string | null>(null)
const favoriteWritable = computed(() => session.permissions.includes('profile:favorite:write'))

const actionFavorites = usePagedQuery<FavoriteItem, Record<string, never>>(
  ({ page, size, signal }) => getFavoritePage('actions', { page, size, signal }),
  { filters: {}, immediate: false, size: 10 },
)
const courseFavorites = usePagedQuery<FavoriteItem, Record<string, never>>(
  ({ page, size, signal }) => getFavoritePage('courses', { page, size, signal }),
  { filters: {}, immediate: false, size: 10 },
)
const favoriteRemove = useSubmitLock(
  () =>
    `favorite:${session.user?.userId ?? 'none'}:${activeSection.value}:${favoriteKind.value}:${favoritePage().page.value}:${favoritePage().size.value}`,
)
function syncProfileDraft(profile: Profile | null | undefined) {
  profileDraft.username = session.user?.username ?? ''
  profileDraft.realName = session.user?.realName ?? ''
  profileDraft.phone = session.user?.phone ?? ''
  profileDraft.gender =
    profile?.gender === null || profile?.gender === undefined ? '' : String(profile.gender)
  profileDraft.birthday = profile?.birthday ?? ''
  profileDraft.heightCm =
    profile?.heightCm === null || profile?.heightCm === undefined ? '' : String(profile.heightCm)
  profileDraft.weightKg =
    profile?.weightKg === null || profile?.weightKg === undefined ? '' : String(profile.weightKg)
  profileDraft.avatarUrl = profile?.avatarUrl ?? null
  profileDraft.intro = profile?.intro ?? ''
  profileBaseline.value = { ...profileDraft }
}

function loadProfile() {
  profileFormKey.value += 1
  profileNotice.value = ''
  const formKey = profileFormKey.value
  const initiatingGeneration = session.generation
  syncProfileDraft(null)
  if (!profileReadable.value) {
    profileReader.reset()
    syncProfileDraft(null)
    return
  }
  const expectedUserId = session.user?.userId
  void profileReader
    .run((signal) => getProfile(signal, expectedUserId))
    .then((profile) => {
      if (
        profile !== undefined &&
        viewActive.value &&
        session.generation === initiatingGeneration &&
        profileFormKey.value === formKey &&
        profileReadable.value &&
        profileReader.data.value === profile
      )
        syncProfileDraft(profile)
    })
}

function loadStore() {
  if (!currentStoreReadable.value) {
    storeReader.reset()
    return
  }
  void storeReader.run((signal) => getCurrentStore(signal))
}

function activateSection(section: Section) {
  activeSection.value = section
}

function switchFavoriteKind(kind: FavoriteKind) {
  favoriteKind.value = kind
}

function favoritePage() {
  return favoriteKind.value === 'actions' ? actionFavorites : courseFavorites
}

function favoriteTitle(item: FavoriteItem) {
  return 'action' in item ? item.action.actionName : item.course.courseName
}
function favoriteImage(item: FavoriteItem) {
  return 'action' in item ? item.action.actionImageUrl : null
}
function favoriteHref(item: FavoriteItem) {
  return 'action' in item ? `/actions/${item.actionId}` : `/courses/${item.courseId}`
}
function favoriteKey(item: FavoriteItem) {
  return `${'action' in item ? 'action' : 'course'}:${item.favoriteId}`
}
function favoriteTargetId(item: FavoriteItem) {
  return 'action' in item ? item.actionId : item.courseId
}

async function removeFavorite(item: FavoriteItem) {
  const initiatingGeneration = session.generation
  const key = favoriteKey(item)
  const kind = favoriteKind.value
  const pageState = favoritePage()
  const originalPage = pageState.page.value
  const originalSize = pageState.size.value
  const targetId = favoriteTargetId(item)
  const snapshot = session.capture()
  const current = () =>
    session.isCurrent(snapshot) &&
    snapshot.generation === initiatingGeneration &&
    viewActive.value &&
    favoriteWritable.value &&
    favoritesReadable.value &&
    activeSection.value === 'favorites' &&
    favoriteKind.value === kind &&
    pageState.page.value === originalPage &&
    pageState.size.value === originalSize &&
    !pageState.loading.value &&
    item.userId === session.user?.userId &&
    ('action' in item ? 'actions' : 'courses') === kind &&
    pageState.records.value.some((record) => favoriteKey(record) === key)
  if (!current() || favoriteRemove.pending.value) return
  removingFavoriteKey.value = key
  try {
    const result = await favoriteRemove.run(
      (signal) => {
        if (!current()) throw new StaleSessionError()
        return setFavorite(kind, targetId, false, signal)
      },
      { validate: current },
    )
    if (result !== false || !current()) return
    await pageState.refreshAfterDelete()
  } finally {
    if (removingFavoriteKey.value === key) removingFavoriteKey.value = null
  }
}

function patchFromDraft(): ProfilePatch {
  const baseline = profileBaseline.value
  const patch: ProfilePatch = {}
  if (profileDraft.phone !== baseline.phone) patch.phone = profileDraft.phone.trim() || null
  if (profileWritable.value) {
    if (profileDraft.username !== baseline.username) patch.username = profileDraft.username.trim()
    if (profileDraft.realName !== baseline.realName)
      patch.realName = profileDraft.realName.trim() || null
    if (profileDraft.gender !== baseline.gender)
      patch.gender = profileDraft.gender === '' ? null : Number(profileDraft.gender)
    if (profileDraft.birthday !== baseline.birthday) patch.birthday = profileDraft.birthday || null
    if (profileDraft.heightCm !== baseline.heightCm)
      patch.heightCm = profileDraft.heightCm === '' ? null : Number(profileDraft.heightCm)
    if (profileDraft.weightKg !== baseline.weightKg)
      patch.weightKg = profileDraft.weightKg === '' ? null : Number(profileDraft.weightKg)
    if (profileDraft.avatarUrl !== baseline.avatarUrl) patch.avatarUrl = profileDraft.avatarUrl
    if (profileDraft.intro !== baseline.intro) patch.intro = profileDraft.intro.trim() || null
  }
  return patch
}

function validateProfile() {
  if (!phoneWritable.value) return '当前账号没有修改本人资料的权限。'
  if (profileWritable.value && !profileDraft.username.trim()) return '用户名不能为空。'
  if (profileDraft.phone.trim() && !/^1[3-9][0-9]{9}$/.test(profileDraft.phone.trim()))
    return '手机号格式无效。'
  if (
    profileWritable.value &&
    profileDraft.birthday &&
    !/^\d{4}-\d{2}-\d{2}$/.test(profileDraft.birthday)
  )
    return '生日必须为YYYY-MM-DD。'
  for (const [label, value] of [
    ['身高', profileDraft.heightCm],
    ['体重', profileDraft.weightKg],
  ]) {
    if (
      profileWritable.value &&
      value !== '' &&
      (!Number.isFinite(Number(value)) || Number(value) <= 0)
    )
      return `${label}必须是大于0的数字。`
  }
  if (profileWritable.value && [...profileDraft.intro].length > 20000)
    return '个人简介不能超过20000个字符。'
  if (Object.keys(patchFromDraft()).length === 0) return '没有需要保存的资料变更。'
  return ''
}

function clearAvatar() {
  if (!profileWritable.value || profileSave.pending.value || avatarUploading.value) return
  profileDraft.avatarUrl = null
}

async function saveProfile() {
  const initiatingGeneration = session.generation
  const originalFormKey = profileFormKey.value
  const destination = coach.value ? '/coach' : '/user'
  const snapshot = session.capture()
  if (snapshot.generation !== initiatingGeneration || profileFormKey.value !== originalFormKey)
    return
  profileNotice.value = ''
  const validation = validateProfile()
  if (validation) {
    profileSave.error.value = validation
    return
  }
  const patch = patchFromDraft()
  const current = () =>
    session.isCurrent(snapshot) &&
    viewActive.value &&
    activeSection.value === 'profile' &&
    profileFormKey.value === originalFormKey &&
    phoneWritable.value &&
    !avatarUploading.value &&
    (!Object.keys(patch).some((key) => key !== 'phone') || profileWritable.value)
  if (!current()) return
  const result = await profileSave.run(
    (signal) => {
      if (!current()) throw new StaleSessionError()
      return updateProfile(patch, signal)
    },
    { validate: current },
  )
  if (!result || !current()) return
  session.user = result.user
  profileReader.data.value = result.profile
  syncProfileDraft(result.profile)
  profileFormKey.value += 1
  profileNotice.value = '资料已保存。'
  if (result.reauthRequired) {
    // 先离开受限页面，避免根路由守卫与明确的重新登录导航竞争。
    try {
      await router.replace({
        path: '/login',
        query: { redirect: destination, reason: 'credentials-updated' },
      })
    } finally {
      session.clearIfCurrent(snapshot)
    }
  }
}

async function savePassword() {
  const initiatingGeneration = session.generation
  const destination = coach.value ? '/coach' : '/user'
  const snapshot = session.capture()
  const current = () =>
    session.isCurrent(snapshot) &&
    snapshot.generation === initiatingGeneration &&
    viewActive.value &&
    activeSection.value === 'profile' &&
    passwordWritable.value
  if (!current()) return
  passwordValidation.value = ''
  if (!passwordDraft.oldPassword) passwordValidation.value = '请输入当前密码。'
  else if ([...passwordDraft.newPassword].length < 6)
    passwordValidation.value = '新密码至少需要6个字符。'
  else if (new TextEncoder().encode(passwordDraft.newPassword).length > 72)
    passwordValidation.value = '新密码的UTF-8长度不能超过72字节。'
  else if (passwordDraft.newPassword !== passwordDraft.confirmNewPassword)
    passwordValidation.value = '两次输入的新密码不一致。'
  if (passwordValidation.value) return
  const input = { ...passwordDraft }
  const result = await passwordSave.run(
    (signal) => {
      if (!current()) throw new StaleSessionError()
      return changePassword(input, signal)
    },
    { validate: current },
  )
  if (!result || !current()) return
  try {
    await router.replace({
      path: '/login',
      query: { redirect: destination, reason: 'credentials-updated' },
    })
  } finally {
    session.clearIfCurrent(snapshot)
    clearPasswordDraft()
  }
}

function clearPasswordDraft() {
  passwordDraft.oldPassword = ''
  passwordDraft.newPassword = ''
  passwordDraft.confirmNewPassword = ''
  passwordValidation.value = ''
}

watch(
  activeSection,
  (section) => {
    if (section !== 'profile') clearPasswordDraft()
  },
  { flush: 'sync' },
)
watch(
  [profileReadable, () => session.permissions.includes('profile:update'), phoneWritable],
  ([readAllowed, updateAllowed, phoneAllowed]) => {
    if (!readAllowed || !updateAllowed) {
      profileSave.cancel()
      passwordSave.cancel()
      clearPasswordDraft()
      profileFormKey.value += 1
      syncProfileDraft(readAllowed ? profileReader.data.value : null)
    }
    if (!phoneAllowed) profileSave.cancel()
    if (!passwordWritable.value) {
      passwordSave.cancel()
      clearPasswordDraft()
    }
  },
  { flush: 'sync' },
)
watch([favoritesReadable, favoriteWritable], () => favoriteRemove.cancel(), { flush: 'sync' })
onBeforeUnmount(() => {
  viewActive.value = false
  clearPasswordDraft()
})

watch(
  () => session.generation,
  () => {
    profileNotice.value = ''
    clearPasswordDraft()
    syncProfileDraft(null)
    loadProfile()
    loadStore()
    if (activeSection.value === 'favorites' && favoritesReadable.value)
      void favoritePage().refresh()
  },
  { flush: 'post' },
)
watch([profileReadable, currentStoreReadable], () => {
  loadProfile()
  loadStore()
})
watch(
  [activeSection, favoriteKind, favoritesReadable],
  () => {
    if (!favoritesReadable.value) {
      actionFavorites.reset()
      courseFavorites.reset()
      return
    }
    if (activeSection.value === 'favorites' && favoritesReadable.value)
      void favoritePage().refresh()
  },
  { flush: 'post' },
)
onMounted(() => {
  loadProfile()
  loadStore()
})
</script>

<template>
  <section class="personal-workspace" :aria-labelledby="coach ? 'coach-heading' : 'member-heading'">
    <header class="workspace-intro">
      <div>
        <p class="eyebrow">{{ coach ? 'JOYFIT / COACH SPACE' : 'JOYFIT / MEMBER SPACE' }}</p>
        <h1 :id="coach ? 'coach-heading' : 'member-heading'">
          {{ coach ? '教练中心' : '我的乐练' }}
        </h1>
        <p class="page-description">
          {{ displayName }}，{{
            coach
              ? '维护你的个人资料并查看所属门店信息与课表。'
              : '管理个人资料、训练收藏和所属门店七天课表。'
          }}
        </p>
      </div>
      <RouterLink class="public-link" to="/">返回乐练首页</RouterLink>
    </header>

    <div class="personal-layout">
      <nav class="personal-nav" aria-label="个人工作台">
        <button
          type="button"
          :aria-current="activeSection === 'profile' ? 'page' : undefined"
          @click="activateSection('profile')"
        >
          <strong>个人资料</strong><span>账号信息与头像</span>
        </button>
        <button
          type="button"
          :aria-current="activeSection === 'favorites' ? 'page' : undefined"
          @click="activateSection('favorites')"
        >
          <strong>我的收藏</strong><span>已收藏的动作和课程</span>
        </button>
        <button
          type="button"
          :aria-current="activeSection === 'schedule' ? 'page' : undefined"
          @click="activateSection('schedule')"
        >
          <strong>七天课表</strong><span>当前门店的公开排期</span>
        </button>
        <button
          type="button"
          :aria-current="activeSection === 'history' ? 'page' : undefined"
          @click="activateSection('history')"
        >
          <strong>个人历史</strong><span>论坛记录与门店历史</span>
        </button>
        <RouterLink to="/session">会话与安全</RouterLink>
      </nav>

      <main class="personal-content">
        <section
          v-if="activeSection === 'profile'"
          class="panel-stack"
          aria-labelledby="profile-heading"
        >
          <article class="panel">
            <header class="panel-heading">
              <div>
                <p class="eyebrow">YOUR PROFILE</p>
                <h2 id="profile-heading">个人资料</h2>
              </div>
              <button
                type="button"
                class="quiet-button"
                :disabled="profileReader.loading.value"
                @click="loadProfile"
              >
                刷新资料
              </button>
            </header>
            <p v-if="!profileReadable" class="scope-note" role="status">
              当前授权不包含完整个人档案读取；仍可按本人权限修改手机号或密码。
            </p>
            <PageState
              v-if="profileReadable"
              :loading="profileReader.loading.value"
              :error="profileReader.error.value"
              @retry="loadProfile"
              ><div class="profile-overview">
                <SafeImage :src="profileDraft.avatarUrl" :alt="`${displayName}的头像`" />
                <div>
                  <h3>{{ displayName }}</h3>
                  <p>账号：{{ session.user?.username }}</p>
                  <p>角色：{{ coach ? '教练' : '会员' }}</p>
                </div>
              </div>
              <p v-if="profileReader.data.value === null" class="scope-note">
                你还没有建立个人档案，保存资料后会按授权创建。
              </p>
            </PageState>
            <dl
              v-if="profileReadyForEdit && profileReader.data.value"
              class="membership-summary"
              aria-label="只读会员信息"
            >
              <div>
                <dt>会员等级</dt>
                <dd>{{ profileReader.data.value.level ?? '未设置' }}</dd>
              </div>
              <div>
                <dt>开卡日期</dt>
                <dd>
                  {{
                    profileReader.data.value.joinTime
                      ? shanghaiDateKey(new Date(profileReader.data.value.joinTime))
                      : '未设置'
                  }}
                </dd>
              </div>
              <div>
                <dt>到期日期</dt>
                <dd>{{ profileReader.data.value.expireDate || '未设置' }}</dd>
              </div>
            </dl>
            <form class="profile-form" @submit.prevent="saveProfile">
              <div class="form-grid">
                <label
                  >用户名<input
                    v-model="profileDraft.username"
                    autocomplete="username"
                    :disabled="!profileWritable || profileSave.pending.value"
                /></label>
                <label
                  >姓名<input
                    v-model="profileDraft.realName"
                    autocomplete="name"
                    :disabled="!profileWritable || profileSave.pending.value"
                /></label>
                <label
                  >手机号<input
                    v-model="profileDraft.phone"
                    autocomplete="tel"
                    inputmode="tel"
                    :disabled="!phoneWritable || profileSave.pending.value"
                /></label>
                <label
                  >性别<select
                    v-model="profileDraft.gender"
                    :disabled="!profileWritable || profileSave.pending.value"
                  >
                    <option value="">未设置</option>
                    <option value="0">未说明</option>
                    <option value="1">男</option>
                    <option value="2">女</option>
                  </select></label
                >
                <label
                  >生日<input
                    v-model="profileDraft.birthday"
                    type="date"
                    :disabled="!profileWritable || profileSave.pending.value"
                /></label>
                <label
                  >身高（厘米）<input
                    v-model="profileDraft.heightCm"
                    type="number"
                    min="1"
                    max="300"
                    step="0.01"
                    :disabled="!profileWritable || profileSave.pending.value"
                /></label>
                <label
                  >体重（千克）<input
                    v-model="profileDraft.weightKg"
                    type="number"
                    min="1"
                    max="999.99"
                    step="0.01"
                    :disabled="!profileWritable || profileSave.pending.value"
                /></label>
              </div>
              <label class="full-field"
                >个人简介<textarea
                  v-model="profileDraft.intro"
                  rows="4"
                  :disabled="!profileWritable || profileSave.pending.value"
                />
              </label>
              <ImageUploadField
                v-if="avatarWritable"
                v-model="profileDraft.avatarUrl"
                :form-key="`${session.generation}:${profileFormKey}`"
                :disabled="profileSave.pending.value"
                label="更换头像"
                @busy-change="avatarUploading = $event"
              />
              <p v-else class="scope-note">
                {{
                  profileReadable ? '头像上传需要独立的上传和资料修改权限。' : '头像当前不可编辑。'
                }}
              </p>
              <button
                v-if="profileWritable && !avatarWritable && profileDraft.avatarUrl"
                type="button"
                class="quiet-button"
                aria-label="清除当前头像"
                :disabled="profileSave.pending.value || avatarUploading"
                @click="clearAvatar"
              >
                清除当前头像
              </button>
              <p v-if="profileSave.error.value" role="alert" class="error-note">
                {{ profileSave.error.value }}
              </p>
              <p v-if="profileNotice" role="status" class="success-note">{{ profileNotice }}</p>
              <button
                v-if="phoneWritable"
                class="primary-button"
                type="submit"
                :disabled="profileSave.pending.value || avatarUploading"
              >
                {{ profileSave.pending.value ? '正在保存…' : '保存资料' }}
              </button>
            </form>
          </article>

          <article class="panel" aria-labelledby="store-heading">
            <p class="eyebrow">YOUR HOME CLUB</p>
            <h2 id="store-heading">所属门店</h2>
            <p v-if="!currentStoreReadable" class="scope-note" role="status">
              当前授权不包含门店读取。
            </p>
            <PageState
              v-else
              :loading="storeReader.loading.value"
              :error="storeReader.error.value"
              :empty="storeReader.data.value === null"
              empty-text="当前没有所属门店；历史门店不会自动恢复为当前门店。"
              @retry="loadStore"
            >
              <div v-if="storeReader.data.value" class="store-summary">
                <SafeImage
                  :src="storeReader.data.value.storeImageUrl"
                  :alt="storeReader.data.value.storeName"
                />
                <div>
                  <h3>
                    <RouterLink :to="`/stores/${storeReader.data.value.storeId}`">{{
                      storeReader.data.value.storeName
                    }}</RouterLink>
                  </h3>
                  <p>
                    {{ storeReader.data.value.provinceName }}{{ storeReader.data.value.city || ''
                    }}{{ storeReader.data.value.district || ''
                    }}{{ storeReader.data.value.address || '' }}
                  </p>
                  <p>
                    {{ storeReader.data.value.storePhone || '暂未提供联系电话' }} ·
                    {{ storeReader.data.value.isOperating === 1 ? '营业中' : '暂停营业' }}
                  </p>
                  <p v-if="storeReader.data.value.businessHours">
                    营业时间：{{ storeReader.data.value.businessHours }}
                  </p>
                </div>
              </div>
            </PageState>
          </article>
          <article v-if="passwordWritable" class="panel" aria-labelledby="password-heading">
            <p class="eyebrow">ACCOUNT SECURITY</p>
            <h2 id="password-heading">修改密码</h2>
            <form class="password-form" @submit.prevent="savePassword">
              <label
                >当前密码<input
                  v-model="passwordDraft.oldPassword"
                  type="password"
                  autocomplete="current-password"
                  :disabled="passwordSave.pending.value"
              /></label>
              <label
                >新密码<input
                  v-model="passwordDraft.newPassword"
                  type="password"
                  autocomplete="new-password"
                  :disabled="passwordSave.pending.value"
                /><small>至少6个字符，UTF-8最多72字节；密码空格会保留。</small></label
              >
              <label
                >确认新密码<input
                  v-model="passwordDraft.confirmNewPassword"
                  type="password"
                  autocomplete="new-password"
                  :disabled="passwordSave.pending.value"
              /></label>
              <p
                v-if="passwordValidation || passwordSave.error.value"
                role="alert"
                class="error-note"
              >
                {{ passwordValidation || passwordSave.error.value }}
              </p>
              <button class="primary-button" type="submit" :disabled="passwordSave.pending.value">
                {{ passwordSave.pending.value ? '正在更新…' : '更新密码并重新登录' }}
              </button>
            </form>
          </article>
        </section>

        <section
          v-else-if="activeSection === 'favorites'"
          class="panel"
          aria-labelledby="favorites-heading"
        >
          <p class="eyebrow">SAVED FOR LATER</p>
          <h2 id="favorites-heading">我的收藏</h2>
          <p v-if="!favoritesReadable" role="status" class="scope-note">
            当前账号没有读取本人收藏的权限。
          </p>
          <template v-else>
            <div class="tab-row" role="tablist" aria-label="收藏类别">
              <button
                type="button"
                role="tab"
                :aria-selected="favoriteKind === 'actions'"
                @click="switchFavoriteKind('actions')"
              >
                动作
              </button>
              <button
                type="button"
                role="tab"
                :aria-selected="favoriteKind === 'courses'"
                @click="switchFavoriteKind('courses')"
              >
                课程
              </button>
            </div>
            <PageState
              :loading="favoritePage().loading.value"
              :error="favoritePage().error.value"
              :empty="favoritePage().records.value.length === 0"
              empty-text="还没有收藏内容，去动作库或课程页看看。"
              @retry="favoritePage().refresh"
              ><ul class="favorite-list">
                <li v-for="item in favoritePage().records.value" :key="favoriteKey(item)">
                  <RouterLink :to="favoriteHref(item)"
                    ><SafeImage :src="favoriteImage(item)" :alt="favoriteTitle(item)" /><span>{{
                      favoriteTitle(item)
                    }}</span
                    ><span aria-hidden="true">查看 →</span></RouterLink
                  >
                  <button
                    v-if="favoriteWritable"
                    type="button"
                    :aria-label="`取消收藏${favoriteTitle(item)}`"
                    :disabled="favoriteRemove.pending.value"
                    @click="removeFavorite(item)"
                  >
                    {{ removingFavoriteKey === favoriteKey(item) ? '正在移除…' : '取消收藏' }}
                  </button>
                </li>
              </ul></PageState
            >
            <AppPagination
              :page="favoritePage().page.value"
              :size="favoritePage().size.value"
              :total="favoritePage().total.value"
              :disabled="favoritePage().loading.value"
              @update:page="favoritePage().setPage"
              @update:size="favoritePage().setSize"
            />
            <p v-if="favoriteRemove.error.value" role="alert" class="error-note">
              {{ favoriteRemove.error.value }}
            </p>
          </template>
        </section>

        <PersonalSchedulePanel v-else-if="activeSection === 'schedule'" />
        <PersonalHistoryPanel v-else />
      </main>
    </div>
  </section>
</template>

<style scoped src="./personalWorkspace.css"></style>

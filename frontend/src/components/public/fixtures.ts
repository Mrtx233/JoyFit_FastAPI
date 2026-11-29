import type { Action, Activity, Course, Slogan, Store } from '../../types/public'
export const makeStore = (id = 1): Store => ({
  storeId: id,
  storeName: `合成门店${id}`,
  storeType: 1,
  provinceId: 1,
  provinceName: '合成省',
  city: '合成市',
  district: null,
  address: '合成街道',
  storePhone: null,
  storeImageUrl: null,
  storeIntroduction: '合成门店介绍',
  businessHours: '08:00—22:00',
  isOperating: 0,
  storeLng: 121.4737,
  storeLat: 31.2304,
})
export const makeAction = (id = 1): Action => ({
  actionId: id,
  actionName: `合成动作${id}`,
  categoryId: 1,
  actionDifficulty: 2,
  actionImageUrl: null,
  actionSteps: '<script>仅文字</script>\n下一步骤',
  attentionPoints: '安全训练',
  applicableEquipment: '哑铃',
  applicableStoreType: 1,
})
export const makeCourse = (id = 1): Course => ({
  courseId: id,
  courseName: `合成课程${id}`,
  categoryId: 1,
  courseDifficulty: 1,
  durationMinutes: 60,
  maxParticipants: 12,
  scheduleInfo: '请联系门店',
  description: '合成课程介绍',
  status: 1,
})
export const makeActivity = (id = 1): Activity => ({
  eventId: id,
  title: `合成活动${id}`,
  eventDate: '2020-01-01',
  location: '合成地点',
  status: '已取消',
  description: '合成活动介绍',
  tags: null,
  prize: null,
  scale: null,
  createdAt: '2020-01-01T00:00:00Z',
  updatedAt: '2020-01-01T00:00:00Z',
})
export const makeSlogan = (id = 1): Slogan => ({
  sloganId: id,
  sloganName: `合成标语${id}`,
  sloganContent: '合成品牌动态',
  sloganImageUrl: null,
  status: 1,
})
export const pageOf = <T>(records: T[], page = 1, total = records.length, size = 10) => ({
  records,
  page,
  size,
  total,
  totalPages: Math.ceil(total / size),
})
export function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}

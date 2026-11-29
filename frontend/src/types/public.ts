export type CatalogKind = 'stores' | 'actions' | 'courses' | 'activities'
export interface Slogan {
  sloganId: number
  sloganName: string
  sloganContent: string
  sloganImageUrl: string | null
  status: number
}
export interface Province {
  provinceId: number
  provinceName: string
  centerLng: number | null
  centerLat: number | null
}
export interface Store {
  storeId: number
  storeName: string
  storeType: number
  provinceId: number
  provinceName: string
  city: string | null
  district: string | null
  address: string | null
  storePhone: string | null
  storeImageUrl: string | null
  storeIntroduction: string | null
  businessHours: string | null
  isOperating: number
  storeLng: number | null
  storeLat: number | null
}
export interface ActionCategory {
  categoryId: number
  categoryName: string
  categoryImageUrl: string | null
}
export interface Action {
  actionId: number
  actionName: string
  categoryId: number
  actionDifficulty: number | null
  actionImageUrl: string | null
  actionSteps: string | null
  attentionPoints: string | null
  applicableEquipment: string | null
  applicableStoreType: number | null
}
export interface CourseCategory {
  categoryId: number
  categoryName: string
  categoryUrl: string | null
  description: string | null
  status: number
}
export interface Course {
  courseId: number
  courseName: string
  categoryId: number
  courseDifficulty: number | null
  durationMinutes: number | null
  maxParticipants: number | null
  scheduleInfo: string | null
  description: string | null
  status: number
}
export interface Activity {
  eventId: number
  title: string
  eventDate: string
  location: string
  status: string
  description: string
  tags: string | null
  prize: string | null
  scale: string | null
  createdAt: string
  updatedAt: string
}
export interface CatalogItems {
  stores: Store
  actions: Action
  courses: Course
  activities: Activity
}

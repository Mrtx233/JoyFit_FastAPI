import { createRouter, createWebHistory } from 'vue-router'
import type { RouterHistory } from 'vue-router'
import SetupView from '../views/SetupView.vue'
import NotFoundView from '../views/NotFoundView.vue'
import SessionView from '../views/SessionView.vue'
import WorkspaceView from '../views/WorkspaceView.vue'
import ForbiddenView from '../views/ForbiddenView.vue'
import AuthView from '../views/AuthView.vue'
import { useSessionStore } from '../stores/session'
import { createAccessGuard } from './guards'
import type { GuardSession } from './guards'

export function createAppRouter(
  history: RouterHistory = createWebHistory(import.meta.env.BASE_URL),
  resolveSession: () => GuardSession = () => useSessionStore(),
) {
  const router = createRouter({
    history,
    routes: [
      {
        path: '/',
        name: 'home',
        component: () => import('../views/public/PublicHomeView.vue'),
        meta: { title: '乐练首页' },
      },
      { path: '/health', name: 'setup', component: SetupView, meta: { title: '服务检查' } },
      {
        path: '/login',
        name: 'login',
        component: AuthView,
        props: { mode: 'login' },
        meta: { title: '登录' },
      },
      {
        path: '/register',
        name: 'register',
        component: AuthView,
        props: { mode: 'register' },
        meta: { title: '注册' },
      },
      {
        path: '/stores',
        name: 'stores',
        component: () => import('../views/public/StoreListView.vue'),
        meta: { title: '门店' },
      },
      {
        path: '/stores/:storeId',
        name: 'store-detail',
        component: () => import('../views/public/StoreDetailView.vue'),
        meta: { title: '门店详情' },
      },
      {
        path: '/actions',
        name: 'actions',
        component: () => import('../views/public/ActionListView.vue'),
        meta: { title: '动作库' },
      },
      {
        path: '/actions/:actionId',
        name: 'action-detail',
        component: () => import('../views/public/ActionDetailView.vue'),
        meta: { title: '动作详情' },
      },
      {
        path: '/courses',
        name: 'courses',
        component: () => import('../views/public/CourseListView.vue'),
        meta: { title: '课程' },
      },
      {
        path: '/courses/:courseId',
        name: 'course-detail',
        component: () => import('../views/public/CourseDetailView.vue'),
        meta: { title: '课程详情' },
      },
      {
        path: '/activities',
        name: 'activities',
        component: () => import('../views/public/ActivityListView.vue'),
        meta: { title: '活动' },
      },
      {
        path: '/activities/:activityId',
        name: 'activity-detail',
        component: () => import('../views/public/ActivityDetailView.vue'),
        meta: { title: '活动详情' },
      },
      {
        path: '/forum',
        name: 'forum',
        component: () => import('../views/forum/ForumListView.vue'),
        meta: { title: '社区' },
      },
      {
        path: '/forum/posts/:postId',
        name: 'post-detail',
        component: () => import('../views/forum/ForumPostView.vue'),
        meta: { title: '帖子详情' },
      },
      { path: '/session', name: 'session', component: SessionView, meta: { title: '当前会话' } },
      {
        path: '/admin',
        name: 'admin',
        component: WorkspaceView,
        meta: { title: '管理员入口', requiresAuth: true, roles: [1] },
      },
      {
        path: '/manager',
        name: 'manager',
        component: () => import('../views/manager/ManagerWorkspaceView.vue'),
        meta: { title: '店长入口', requiresAuth: true, roles: [2] },
      },
      {
        path: '/user',
        name: 'user',
        component: () => import('../views/personal/MemberWorkspaceView.vue'),
        meta: { title: '会员入口', requiresAuth: true, roles: [3] },
      },
      {
        path: '/coach',
        name: 'coach',
        component: () => import('../views/personal/CoachWorkspaceView.vue'),
        meta: { title: '教练入口', requiresAuth: true, roles: [4] },
      },
      {
        path: '/forbidden',
        name: 'forbidden',
        component: ForbiddenView,
        meta: { title: '无权访问' },
      },
      {
        path: '/:pathMatch(.*)*',
        name: 'not-found',
        component: NotFoundView,
        meta: { title: '页面不存在' },
      },
    ],
    scrollBehavior: () => ({ top: 0 }),
  })
  router.beforeEach(createAccessGuard(resolveSession))
  router.afterEach((to) => {
    document.title = `JoyFit · ${to.meta.title ?? '页面不存在'}`
  })
  return router
}

export default createAppRouter()

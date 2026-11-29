import { createRouter, createWebHistory } from 'vue-router'
import type { RouterHistory } from 'vue-router'
import SetupView from '../views/SetupView.vue'
import NotFoundView from '../views/NotFoundView.vue'
import SessionView from '../views/SessionView.vue'
import WorkspaceView from '../views/WorkspaceView.vue'
import ForbiddenView from '../views/ForbiddenView.vue'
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
        alias: '/health',
        name: 'setup',
        component: SetupView,
        meta: { title: '服务检查' },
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
        component: WorkspaceView,
        meta: { title: '店长入口', requiresAuth: true, roles: [2] },
      },
      {
        path: '/user',
        name: 'user',
        component: WorkspaceView,
        meta: { title: '会员入口', requiresAuth: true, roles: [3] },
      },
      {
        path: '/coach',
        name: 'coach',
        component: WorkspaceView,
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

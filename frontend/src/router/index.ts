import { createRouter, createWebHistory } from 'vue-router'
import SetupView from '../views/SetupView.vue'
import NotFoundView from '../views/NotFoundView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'setup', component: SetupView, meta: { title: '工程骨架' } },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundView },
  ],
})

router.afterEach((to) => {
  document.title = `JoyFit · ${typeof to.meta.title === 'string' ? to.meta.title : '页面不存在'}`
})

export default router

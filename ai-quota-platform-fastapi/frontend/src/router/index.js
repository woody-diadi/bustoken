// 引入当前页面所需依赖，保持模块边界清晰。
import { createRouter, createWebHistory } from 'vue-router'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { watch } from 'vue'
// 复用 ../utils/documentTitle 的正式接口，避免在本模块复制其实现
import { updateDocumentTitle } from '../utils/documentTitle'
// 复用 ../layouts/AdminLayout.vue 的正式接口，避免在本模块复制其实现
import AdminLayout from '../layouts/AdminLayout.vue'
// 复用 ../i18n 的正式接口，避免在本模块复制其实现
import i18n from '../i18n'
// 复用 ./navigation 的正式接口，避免在本模块复制其实现
import {
  applicationRoutes,
  canAccessNavigation,
  firstAccessibleNavigation,
  menuPermissionKey
} from './navigation'

// 将统一导航定义转换为 Vue Router 的认证路由，并保留权限元数据供守卫使用。
const authenticatedRoutes = applicationRoutes.map(item => ({
  path: item.path.replace(/^\//, ''),
  name: item.name,
  component: item.component,
  meta: {
    title: item.title,
    // 页面标题和面包屑复用菜单译文，避免英文界面回退到固定中文标题。
    titleKey: item.titleKey || item.label,
    roles: item.roles,
    menuPermission: menuPermissionKey(item)
  }
}))

// 初始化或更新当前状态，供后续渲染和交互使用。
const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/core/Login.vue'),
    meta: { requiresAuth: false, title: '登录', titleKey: 'auth.login' }
  },
  {
    path: '/login/:brand_slug',
    name: 'BrandedLogin',
    component: () => import('../views/core/Login.vue'),
    meta: { requiresAuth: false, title: '登录', titleKey: 'auth.login' }
  },
  {
    path: '/',
    component: AdminLayout,
    redirect: '/dashboard',
    children: authenticatedRoutes
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
]

// 初始化或更新当前状态，供后续渲染和交互使用。
const router = createRouter({ history: createWebHistory(), routes })

// 统一处理未登录跳转、已登录用户访问登录页和菜单权限。
router.beforeEach((to) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const token = localStorage.getItem('token')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let user = {}
  // 统一处理异步操作失败和资源收尾。
  try {
    // 同步 user 的阶段状态，使后续读取反映本次处理结果
    user = JSON.parse(localStorage.getItem('user') || '{}')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 本地用户数据损坏时清理缓存，让后续权限判断按空用户处理。
    localStorage.removeItem('user')
  }

  // 需要认证的页面在缺少 access token 时回到登录页。
  if (to.meta.requiresAuth !== false && !token) return '/login'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const fallback = firstAccessibleNavigation(user)
  // 已登录用户不再停留在登录页，转到其第一个可访问页面。
  if (to.path.startsWith('/login') && token) return fallback?.path || false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const navigation = applicationRoutes.find(item => item.name === to.name)
  // 角色或自定义菜单权限不满足时，回退到可访问页面；没有可用回退则取消导航。
  if (navigation && !canAccessNavigation(navigation, user)) {
    // 结束当前分支并向调用方传递结果或错误。
    return fallback && fallback.path !== to.path ? fallback.path : false
  }
  // 结束当前分支并向调用方传递结果或错误。
  return true
})

/** Refresh the accepted route after navigation or a language preference update. */
function refreshRouteTitle(to) {
  // 菜单和页面共享译文键；没有标题的页面显式清空旧值。
  const title = to.meta.titleKey ? i18n.global.t(to.meta.titleKey) : to.meta.title
  // 通过 updateDocumentTitle 完成 index 此阶段的边界操作
  updateDocumentTitle(title || '')
}

// 只在导航成功后更新，取消或被守卫拒绝的页面不能留下错误标题。
router.afterEach((to, _from, failure) => {
  // 根据 failure 区分处理路径，只推进当前适用的逻辑
  if (!failure) refreshRouteTitle(to)
})
// 服务端语言同步和手动切换都要更新当前页面，不要求用户重新导航。
watch(i18n.global.locale, () => refreshRouteTitle(router.currentRoute.value))

// 执行外部调用或状态同步，并保持失败反馈可见。
export default router

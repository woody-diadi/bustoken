// 引入当前页面所需依赖，保持模块边界清晰。
import { creatableRoleValues } from '../utils/roles.js'
/**
 * ============================================
 * 认证状态管理 (Pinia Store)
 * ============================================
 *
 * 功能说明：
 *   1. 管理用户登录状态（Token、Refresh Token、用户信息）
 *   2. 提供 login() 和 logout() 操作方法
 *   3. 提供 isLoggedIn / username / role 等计算属性
 *   4. 登录状态持久化到 localStorage
 *   5. 提供角色判断和权限检查方法
 *   6. 提供 Token 刷新机制（单飞模式）
 *
 * 角色说明：
 *   - admin: 系统管理员，拥有所有权限
 *   - enterprise_owner: 企业主账号，管理企业总预算/部门/员工
 *   - department_admin: 部门主账号，管理部门额度/员工子Key
 *   - employee: 员工账号，使用子API Key/查看个人用量
 *
 * 为什么使用 Pinia 管理状态？
 * Pinia 是 Vue 3 官方推荐的状态管理方案，相比 Vuex：
 *   1. 完整的 TypeScript 支持
 *   2. 不需要 mutations，直接修改状态
 *   3. 支持 Composition API 风格定义 Store
 *
 * 为什么状态持久化到 localStorage？
 * Pinia 状态在页面刷新时会丢失，因此将 Token 和用户信息同时保存到
 * localStorage。Store 初始化时从 localStorage 恢复，实现登录状态持久化。
 *
 * 使用方式：
 *   import { useAuthStore } from '../stores/auth'
 *   const authStore = useAuthStore()
 *   authStore.login({ username: 'admin', password: 'admin123' })
 *   authStore.logout()
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { defineStore } from 'pinia'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref, computed } from 'vue'
// 复用 ../utils/request 的正式接口，避免在本模块复制其实现
import request from '../utils/request'
// 复用 ./branding 的正式接口，避免在本模块复制其实现
import { useBrandingStore } from './branding'
// 复用 ../utils/language 的正式接口，避免在本模块复制其实现
import { syncLanguageFromServer } from '../utils/language'
// 复用 ../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../utils/errors'
// 复用 ../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { rememberEnterpriseNames } from '../utils/entityDisplay'
// 复用 ../utils/authIdentity 的正式接口，避免在本模块复制其实现
import { decodeJwtPayload } from '../utils/authIdentity'

/**
 * 定义认证 Store。
 * 使用 Composition API 风格（setup store）。
 *
 * @returns {Object} auth store 实例
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const useAuthStore = defineStore('auth', () => {
  // ============================================================
  // State（状态）
  // ============================================================
  // 从 localStorage 恢复 Token，页面刷新后保持登录状态
  const token = ref(localStorage.getItem('token') || '')
  // 从 localStorage 恢复 Refresh Token
  const refreshToken = ref(localStorage.getItem('refreshToken') || '')
  // 从 localStorage 恢复用户信息（带错误处理）
  let parsedUser = null
  // 统一处理异步操作失败和资源收尾。
  try {
    // 同步 parsedUser 的阶段状态，使后续读取反映本次处理结果
    parsedUser = JSON.parse(localStorage.getItem('user') || 'null')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (e) {
    // 通过 console.error 输出此处的诊断或检查结果
    console.error('Failed to parse user from localStorage:', e)
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.removeItem('user')
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const user = ref(parsedUser)
  // 通过 rememberEnterpriseNames 完成 auth 此阶段的边界操作
  rememberEnterpriseNames(parsedUser ? [parsedUser] : [])

  // ============================================================
  // Getters（计算属性）
  // ============================================================
  // 是否已登录：Token 非空即为已登录
  const isLoggedIn = computed(() => !!token.value)
  // 当前用户名
  const username = computed(() => user.value?.username || '')
  // 当前用户角色
  const role = computed(() => user.value?.role || '')
  const enterpriseId = computed(() => user.value?.enterprise_id ?? null)
  const enterpriseName = computed(() => user.value?.enterprise_name || '')

  // 角色判断：七种角色互斥，通过 user.role 判断
  const isAdmin = computed(() => user.value?.role === 'admin')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isEnterpriseOwner = computed(() => user.value?.role === 'enterprise_owner')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isFinanceAdmin = computed(() => user.value?.role === 'finance_admin')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isOperationsAdmin = computed(() => user.value?.role === 'operations_admin')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isDepartmentAdmin = computed(() => user.value?.role === 'department_admin')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isProjectManager = computed(() => user.value?.role === 'project_manager')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isEmployee = computed(() => user.value?.role === 'employee')

  // 与后端 BUILTIN_ROLE_CAPABILITIES 保持一致的内置角色能力表；
  // 页面统一通过 hasCapability 判断，禁止散落角色字符串比较。
  const ROLE_CAPABILITIES = {
    admin: ['*'],
    enterprise_owner: [
      'supply:manage', 'quota:manage', 'cost:manage',
      'key:authorize', 'project:end', 'audit:compliance:read', 'audit:compliance:run',
      'rate_catalog:view', 'rate_catalog:draft', 'rate_catalog:publish'
    ],
    finance_admin: [
      'supply:read', 'quota:manage', 'cost:manage',
      'rate_catalog:view'
    ],
    operations_admin: ['supply:manage', 'cost:draft', 'audit:compliance:read', 'rate_catalog:view'],
    department_admin: ['supply:read', 'key:authorize', 'rate_catalog:view'],
    project_manager: ['project:allocate-own', 'project:adjust-own', 'project:end-own'],
    employee: ['key:claim-own', 'usage:read-own']
  }

  /**
   * 检查当前用户是否拥有指定业务能力（如 "cost:manage"）。
   * owner 范围（企业/部门/项目归属）仍由后端单独强制校验。
   *
   * @param {string} capability - 能力标识
   * @returns {boolean}
   */
  // 定义 hasCapability 的前端行为与交互边界。
  function hasCapability(capability) {
    // Platform wildcard never grants execution of enterprise supply or pricing.
    if (isAdmin.value && ['supply:manage', 'rate_catalog:draft', 'rate_catalog:publish', 'cost:manage', 'cost:draft'].includes(capability)) return false
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const granted = ROLE_CAPABILITIES[user.value?.role] || []
    // 结束当前分支并向调用方传递结果或错误。
    return granted.includes('*') || granted.includes(capability)
  }

  // ============================================================
  // Actions（操作方法）
  // ============================================================

  /**
   * 登录操作。
   * 调用后端 /api/v1/auth/login 接口，验证用户名密码。
   * 成功后保存 Token、Refresh Token 和用户信息到 localStorage。
   *
   * @param {Object} loginData - 登录信息
   * @param {string} loginData.username - 用户名
   * @param {string} loginData.password - 密码
   * @returns {Object} API 响应结果
   */
  // 定义 login 的前端行为与交互边界。
  async function login(loginData) {
    // 统一处理异步操作失败和资源收尾。
    try {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const res = await request.post('/auth/login', loginData)
      // 根据当前状态选择对应的界面或交互分支。
      if (res.code === 200 && !res.data.two_factor_required) {
        // 通过 completeLogin 完成 auth 此阶段的边界操作
        await completeLogin(res.data)
      }
      // 结束当前分支并向调用方传递结果或错误。
      return res
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // 结束当前分支并向调用方传递结果或错误。
      return {
        code: error.response?.status || 500,
        message: getErrorMessage(error, '登录失败，请检查网络连接'),
        data: null
      }
    }
  }

  /** 将登录响应写入内存和 localStorage，并加载登录后的品牌/语言偏好。 */
  async function completeLogin(loginResult) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!loginResult?.token || !loginResult?.user || loginResult.two_factor_required) return
    // 同步 token.value 的阶段状态，使后续读取反映本次处理结果
    request.cancelRefresh?.()
    token.value = loginResult.token
    // 同步 refreshToken.value 的阶段状态，使后续读取反映本次处理结果
    refreshToken.value = loginResult.refresh_token || ''
    // 同步 user.value 的阶段状态，使后续读取反映本次处理结果
    user.value = loginResult.user
    // 通过 rememberEnterpriseNames 完成 auth 此阶段的边界操作
    rememberEnterpriseNames(loginResult.user ? [loginResult.user] : [])
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.setItem('token', loginResult.token)
    // 根据当前状态选择对应的界面或交互分支。
    if (loginResult.refresh_token) {
      // 执行外部调用或状态同步，并保持失败反馈可见。
      localStorage.setItem('refreshToken', loginResult.refresh_token)
    }
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.setItem('user', JSON.stringify(loginResult.user))
    // 通过 useBrandingStore().loadAuthenticatedBrand 完成 auth 此阶段的边界操作
    await useBrandingStore().loadAuthenticatedBrand()
    // 通过 syncLanguageFromServer 完成 auth 此阶段的边界操作
    await syncLanguageFromServer()
  }

  /**
   * Token 刷新（单飞模式）。
   * 同一时间只允许一个 refresh 请求，其余请求排队等待。
   *
   * @returns {Promise<boolean>} 刷新是否成功
   */
  // 定义 refreshAccessToken 的前端行为与交互边界。
  async function refreshAccessToken() {
    const original = localStorage.getItem('refreshToken')
    if (!original) return false
    try {
      await request.refreshSession()
      return true
    } catch {
      if (localStorage.getItem('refreshToken') === original) clearAuthState()
      return false
    }
  }

  /**
   * 清除认证状态（内部方法）
   */
  // 定义 clearAuthState 的前端行为与交互边界。
  function clearAuthState() {
    request.cancelRefresh?.()
    // 同步 token.value 的阶段状态，使后续读取反映本次处理结果
    token.value = ''
    // 同步 refreshToken.value 的阶段状态，使后续读取反映本次处理结果
    refreshToken.value = ''
    // 同步 user.value 的阶段状态，使后续读取反映本次处理结果
    user.value = null
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.removeItem('token')
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.removeItem('refreshToken')
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.removeItem('user')
  }

  /**
   * 登出操作。
   * 调用后端登出接口，然后清除本地状态。
   */
  // 定义 logout 的前端行为与交互边界。
  async function logout() {
    const access = localStorage.getItem('token')
    const family = decodeJwtPayload(access)?.family
    request.cancelRefresh()
    try {
      if (access) await request.post('/auth/logout', undefined, { skipErrorMessage: true })
      return true
    } catch {
      return false
    } finally {
      const current = localStorage.getItem('token')
      if (!current || current === access || (family && decodeJwtPayload(current)?.family === family)) {
        clearAuthState()
        useBrandingStore().resetToAnonymous()
      }
    }
  }

  // A logout in another tab removes the local identity immediately.
  if (typeof window !== 'undefined') window.addEventListener('storage', event => {
    if (event.key === 'token' && !event.newValue && !localStorage.getItem('token')) {
      clearAuthState()
      useBrandingStore().resetToAnonymous()
    }
  })

  /**
   * 检查是否有指定权限。
   * 系统管理员拥有所有权限；其他角色根据 user.custom_permissions 判断。
   *
   * @param {string} permission - 权限名称（如 "provider.read"）
   * @returns {boolean} 是否有权限
   */
  // 定义 hasPermission 的前端行为与交互边界。
  function hasPermission(permission) {
    // 根据当前状态选择对应的界面或交互分支。
    if (isAdmin.value) return true
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const permissions = user.value?.custom_permissions || []
    // 结束当前分支并向调用方传递结果或错误。
    return permissions.includes(permission)
  }

  /**
   * 获取当前用户可创建的用户角色类型列表。
   */
  // 定义 getCreatableRoles 的前端行为与交互边界。
  function getCreatableRoles() {
    // 结束当前分支并向调用方传递结果或错误。
    return creatableRoleValues(role.value)
  }

  // ============================================================
  // 导出给外部使用的属性和方法
  // ============================================================
  return {
    token, refreshToken, user,
    isLoggedIn, username, role, enterpriseId, enterpriseName,
    isAdmin, isEnterpriseOwner, isFinanceAdmin, isOperationsAdmin, isDepartmentAdmin, isProjectManager, isEmployee,
    login, completeLogin, logout, clearAuthState, refreshAccessToken, hasPermission, hasCapability, getCreatableRoles
  }
})

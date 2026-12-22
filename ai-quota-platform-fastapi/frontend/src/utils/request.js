/**
 * ============================================
 * Axios HTTP 请求工具 — 全局 HTTP 客户端
 * ============================================
 *
 * 功能说明：
 *   1. 创建统一的 Axios 实例，配置基础 URL 和超时
 *   2. 请求拦截器：自动注入 JWT Token（Bearer 格式）
 *   3. 响应拦截器：统一错误处理，401 自动跳转登录页
 *   4. 所有组件通过此模块发起 HTTP 请求，无需重复配置认证逻辑
 *
 * 为什么使用 Axios 而不是 fetch？
 * 1. 自动 JSON 序列化/解析
 * 2. 拦截器机制方便统一处理请求/响应
 * 3. 更好的错误处理和超时控制
 * 4. 浏览器兼容性更好
 *
 * 为什么 baseURL 是 '/api/v1' 而不是完整地址？
 * 开发环境下 Vite 代理将 /api/v1 转发到后端服务器（如 localhost:8000），
 * 生产环境中由 Nginx 反向代理处理，前端不需要知道后端具体地址。
 *
 * 使用方式：
 *   import request from '../utils/request'
 *   const res = await request.get('/users')
 *   const res = await request.post('/auth/login', data)
 *
 * 401 会通过 refresh token 单飞刷新并重放原请求；业务级错误统一转为 rejected Promise。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import axios from 'axios'
// Access existing reactive auth state without importing the store back into its HTTP dependency.
import { getActivePinia } from 'pinia'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../router 的正式接口，避免在本模块复制其实现
import router from '../router'
// 复用 ../i18n 的正式接口，避免在本模块复制其实现
import i18n from '../i18n'
// 复用 ./authIdentity 的正式接口，避免在本模块复制其实现
import { sessionMatchesAccessToken } from './authIdentity'
// Download endpoints return error envelopes as Blob when responseType is blob.
import { decodeDownloadError } from './downloadError.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = i18n.global

/**
 * 创建 Axios 实例。
 * baseURL: 所有请求的前缀，Vite 代理会将 /api/v1 转发到后端
 * timeout: 15 秒超时（超过此时间未响应则报错）
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const request = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const refreshClient = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
let refreshPromise = null
let refreshController = null
let loginGeneration = 0

function cancelRefresh() {
  loginGeneration++
  refreshController?.abort()
  refreshController = null
  refreshPromise = null
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const MUTATION_METHODS = new Set(['post', 'put', 'patch', 'delete'])

/** 判断请求是否属于无需登录态处理的认证接口。 */
function isPublicAuthRequest(url = '') {
  // 结束当前分支并向调用方传递结果或错误。
  return url.includes('/auth/login') || url.includes('/auth/sso/') || url.includes('/auth/refresh') || url.includes('/auth/2fa/verify')
}

/** 判断写请求体是否已经提供操作说明。 */
function hasOperationComment(data) {
  // 结束当前分支并向调用方传递结果或错误。
  return data && typeof data === 'object' && !Array.isArray(data)
    && typeof data.comment === 'string' && data.comment.trim().length > 0
}

/** 为缺少说明的写请求生成默认审计文本。 */
function operationComment(method, url) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const normalizedMethod = String(method || 'write').toUpperCase()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const normalizedPath = String(url || '/').split('?')[0]
  // 结束当前分支并向调用方传递结果或错误。
  return `Admin operation: ${normalizedMethod} ${normalizedPath}`
}

/** 清理本地认证凭据，使后续请求回到未登录状态。 */
function clearAuthState() {
  // 执行外部调用或状态同步，并保持失败反馈可见。
  localStorage.removeItem('token')
  // 执行外部调用或状态同步，并保持失败反馈可见。
  localStorage.removeItem('refreshToken')
  // 执行外部调用或状态同步，并保持失败反馈可见。
  localStorage.removeItem('user')
}

/** 单飞刷新访问令牌，并用新的令牌更新本地会话。 */
async function refreshAccessToken() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const refreshToken = localStorage.getItem('refreshToken')
  // 根据当前状态选择对应的界面或交互分支。
  if (!refreshToken) throw new Error('Missing refresh token')

  // 根据当前状态选择对应的界面或交互分支。
  if (!refreshPromise) {
    // 同步 refreshPromise 的阶段状态，使后续读取反映本次处理结果
    const controller = new AbortController()
    refreshController = controller
    refreshPromise = refreshClient.post('/auth/refresh', { refresh_token: refreshToken }, { signal: controller.signal })
      .then(({ data: payload }) => {
        if (controller.signal.aborted || localStorage.getItem('refreshToken') !== refreshToken) {
          throw new Error('Session changed while refreshing')
        }
        // 根据当前状态选择对应的界面或交互分支。
        if (payload?.code !== undefined && payload.code !== 200) throw new Error(payload.message || 'Token refresh failed')
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const tokens = payload?.data || payload
        // 根据当前状态选择对应的界面或交互分支。
        if (!tokens?.token) throw new Error('Token refresh returned no access token')
        // 初始化或更新当前状态，供后续渲染和交互使用。
        let storedUser = null
        // 统一处理异步操作失败和资源收尾。
        try { storedUser = JSON.parse(localStorage.getItem('user') || 'null') } catch { storedUser = null }
        // 根据当前状态选择对应的界面或交互分支。
        if (tokens.user) {
          // 同步 storedUser 的阶段状态，使后续读取反映本次处理结果
          storedUser = tokens.user
          // 执行外部调用或状态同步，并保持失败反馈可见。
          localStorage.setItem('user', JSON.stringify(tokens.user))
        }
        // 根据当前状态选择对应的界面或交互分支。
        if (!sessionMatchesAccessToken(tokens.token, storedUser)) {
          // 通过 clearAuthState 完成 request 此阶段的边界操作
          clearAuthState()
          // 结束当前分支并向调用方传递结果或错误。
          throw new Error('Auth identity mismatch')
        }
        // 执行外部调用或状态同步，并保持失败反馈可见。
        localStorage.setItem('token', tokens.token)
        // 根据当前状态选择对应的界面或交互分支。
        if (tokens.refresh_token) localStorage.setItem('refreshToken', tokens.refresh_token)
        // Pinia exposes setup-store refs through state; later-created stores load the persisted session.
        const auth = getActivePinia()?.state.value.auth
        // 根据 auth 区分处理路径，只推进当前适用的逻辑
        if (auth) {
          // 同步 auth.token 的阶段状态，使后续读取反映本次处理结果
          auth.token = tokens.token
          // Keep rotated refresh tokens and updated identity in sync with already-mounted views.
          if (tokens.refresh_token) auth.refreshToken = tokens.refresh_token
          // 根据 storedUser 区分处理路径，只推进当前适用的逻辑
          if (storedUser) auth.user = storedUser
        }
        // All requests waiting on the single refresh use the same new access token.
        return tokens.token
      })
      .finally(() => {
        if (refreshController === controller) {
          refreshPromise = null
          refreshController = null
        }
      })
  }
  // 结束当前分支并向调用方传递结果或错误。
  return refreshPromise
}

// ============================================================
// 请求拦截器
// 在每次发送请求前执行，用于注入认证信息
// ============================================================
request.interceptors.request.use(
  config => {
    // 从 localStorage 获取 Token，自动注入请求头
    config._loginGeneration ??= loginGeneration
    const token = localStorage.getItem('token')
    // 根据当前状态选择对应的界面或交互分支。
    if (token) {
      // 标准 Bearer Token 格式（JWT 认证）
      config.headers.Authorization = `Bearer ${token}`
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const language = localStorage.getItem('language') || 'zh-CN'
    // 同步 config.headers['Accept-Language'] 的阶段状态，使后续读取反映本次处理结果
    config.headers['Accept-Language'] = language
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const method = String(config.method || '').toLowerCase()
    // 根据当前状态选择对应的界面或交互分支。
    if (MUTATION_METHODS.has(method) && !hasOperationComment(config.data) && !String(config.url || '').includes('/auth/')) {
      // 同步 config.headers['X-Operation-Comment'] 的阶段状态，使后续读取反映本次处理结果
      config.headers['X-Operation-Comment'] = operationComment(method, config.url)
    }
    // 结束当前分支并向调用方传递结果或错误。
    return config
  },
  error => {
    // 请求配置出错（极少发生，如创建请求时参数错误）
    return Promise.reject(error)
  }
)

// ============================================================
// 响应拦截器
// 在每次接收到响应后执行，用于统一处理错误
// ============================================================
request.interceptors.response.use(
  async response => {
    // HTTP 状态码 2xx 时进入此回调
    // 直接返回 data 部分（axios 默认包装了 response.data 等字段）
    if (response.status === 202 && response.config?.responseType === 'blob') {
      const notice = JSON.parse(await response.data.text())
      if (notice?.data?.delivery !== 'email' || !/^[0-9a-f]{32}$/.test(notice.data.job_id)) throw new Error(t('common.requestFailed'))
      ElMessage.success(t('common.exportEmailQueued', { id: notice.data.job_id }))
      return notice.data
    }
    const payload = response.data
    // 后端约定 code 与 HTTP 状态码一致：2xx（200/201 等）均为成功，
    // 仅 4xx/5xx 业务码才按错误处理（HTTP 层错误走下方 error 分支）。
    const businessCode = Number(payload?.code)
    // 根据当前状态选择对应的界面或交互分支。
    if (payload && typeof payload === 'object' && payload.code !== undefined && !(businessCode >= 200 && businessCode < 300)) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const error = new Error(payload.message || t('common.requestFailed'))
      // 同步 error.name 的阶段状态，使后续读取反映本次处理结果
      error.name = 'BusinessError'
      // 同步 error.response 的阶段状态，使后续读取反映本次处理结果
      error.response = { ...response, status: Number(payload.code) || 400, data: payload }
      // 根据当前状态选择对应的界面或交互分支。
      if (!isPublicAuthRequest(response.config?.url) && !response.config?.skipErrorMessage) ElMessage.error(error.message)
      // 结束当前分支并向调用方传递结果或错误。
      return Promise.reject(error)
    }
    // 结束当前分支并向调用方传递结果或错误。
    return payload
  },
  async error => {
    // Page navigation cancels downloads deliberately and should not show a network-error toast.
    if (axios.isCancel(error)) return Promise.reject(error)
    // Decode before authentication handling so Blob 401 errors retain their actual failure reason.
    await decodeDownloadError(error)
    // 根据当前状态选择对应的界面或交互分支。
    if (error.response) {
      // 服务器返回了错误状态码（4xx / 5xx）
      const { status, data, config } = error.response

      // 根据当前状态选择对应的界面或交互分支。
      if (status === 401) {
        if (config._loginGeneration !== loginGeneration) return Promise.reject(error)
        // 401 Unauthorized：Token 缺失、无效或过期；企业被停用时立即退出
        // 判断是否是登录接口（登录接口的 401 由 Login.vue 处理）
        const isLoginRequest = isPublicAuthRequest(config.url)
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const enterpriseDisabled = data?.data?.error_code === 'ENTERPRISE_DISABLED'

        // 根据当前状态选择对应的界面或交互分支。
        if (!isLoginRequest && !enterpriseDisabled && !config._retry && localStorage.getItem('refreshToken')) {
          // 同步 config._retry 的阶段状态，使后续读取反映本次处理结果
          config._retry = true
          // 统一处理异步操作失败和资源收尾。
          try {
            // 初始化或更新当前状态，供后续渲染和交互使用。
            const token = await refreshAccessToken()
            if (config._loginGeneration !== loginGeneration) return Promise.reject(error)
            // 同步 config.headers 的阶段状态，使后续读取反映本次处理结果
            config.headers = config.headers || {}
            // 同步 config.headers.Authorization 的阶段状态，使后续读取反映本次处理结果
            config.headers.Authorization = `Bearer ${token}`
            // 结束当前分支并向调用方传递结果或错误。
            return request(config)
          // 在当前边界接管失败，按下方规则恢复状态或向上层报告
          } catch {
            // 刷新失败时统一退出，避免多个并发 401 重复弹窗。
          }
        }

        // 根据当前状态选择对应的界面或交互分支。
        if (config._loginGeneration !== loginGeneration) return Promise.reject(error)
        if (!isLoginRequest) {
          // 通过 clearAuthState 完成 request 此阶段的边界操作
          clearAuthState()
          // 根据当前状态选择对应的界面或交互分支。
          if (router.currentRoute.value.path !== '/login') router.push('/login')
          // 通过 ElMessage.error 展示该操作的反馈信息
          ElMessage.error(enterpriseDisabled ? t('common.enterpriseDisabled') : t('common.sessionExpired'))
        }
        // 登录接口的 401 不在这里处理，由 Login.vue 的调用方处理
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else if (status === 423 && !config?.skipErrorMessage) {
        // 423 Locked：账号已被锁定（多次登录失败触发）
        ElMessage.error(data?.message || t('common.accountLocked'))
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else if (!config?.skipErrorMessage) {
        // 其他 HTTP 错误（400 参数错误、403 无权限、404 不存在、500 服务端错误等）
        // 优先显示后端返回的错误消息，无则显示通用提示
        ElMessage.error(data?.message || t('common.requestFailed'))
      }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 网络层错误：后端未启动、断网、DNS 解析失败、请求超时等
      if (!error.config?.skipErrorMessage) ElMessage.error(t('common.networkError'))
    }
    // 继续抛出错误，调用方可以用 .catch() 捕获（如 authStore.login）
    return Promise.reject(error)
  }
)

// 执行外部调用或状态同步，并保持失败反馈可见。
request.cancelRefresh = cancelRefresh
request.refreshSession = refreshAccessToken
export default request

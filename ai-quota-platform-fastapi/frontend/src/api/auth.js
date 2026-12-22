/**
 * 认证管理 API 模块
 *
 * 提供修改密码与双因素认证设置、验证和重置的 API 调用方法。
 * 所有方法返回 Promise，支持 async/await 调用。
 */

// 引入当前页面所需依赖，保持模块边界清晰。
import request from '@/utils/request'

/** 匿名发现返回可用入口，登录页统一处理请求错误。 */
export function discoverSsoProviders() {
  return request.get('/auth/sso/providers', { skipErrorMessage: true })
}

// SSO 全流程均为匿名认证入口；真正发起登录仍由后端校验当前组件授权。
export const startSsoLogin = (providerId) => request.get(`/auth/sso/${providerId}/login/start`)
// 一次性票据由后端兑换，浏览器不能传入或覆盖 2FA 策略。
export const exchangeSsoTicket = (ticket) => request.post(`/auth/sso/session/${encodeURIComponent(ticket)}`)

/**
 * 修改当前用户密码
 * @param {Object} data - 密码数据
 * @param {string} data.old_password - 当前密码
 * @param {string} data.new_password - 新密码
 * @returns {Promise} 修改结果
 */
// 执行外部调用或状态同步，并保持失败反馈可见。
export const changePassword = (data) => request.put('/auth/change-password', data)

// 执行外部调用或状态同步，并保持失败反馈可见。
export const getTwoFactorStatus = () => request.get('/auth/2fa/status')
// 执行外部调用或状态同步，并保持失败反馈可见。
export const setupTwoFactor = (password) => request.post('/auth/2fa/setup', { password })
// 执行外部调用或状态同步，并保持失败反馈可见。
export const enableTwoFactor = (code) => request.post('/auth/2fa/enable', { code })
// 执行外部调用或状态同步，并保持失败反馈可见。
export const disableTwoFactor = (data) => request.post('/auth/2fa/disable', data)
// 执行外部调用或状态同步，并保持失败反馈可见。
export const verifyTwoFactor = (data) => request.post('/auth/2fa/verify', data)
// 执行外部调用或状态同步，并保持失败反馈可见。
export const resetUserTwoFactor = (userId, password) => request.post(`/users/${userId}/2fa/reset`, { password })

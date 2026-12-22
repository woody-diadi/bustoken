/**
 * ============================================
 * 访问令牌与本地用户会话一致性校验
 * ============================================
 *
 * 刷新令牌后可能只换 access token、不带完整 user。
 * 需要对比 JWT claims 与 localStorage 用户，避免管理员/企业会话错配后继续发请求。
 *
 * 导出：decodeJwtPayload / sessionMatchesAccessToken
 */
/**
 * Compare a freshly issued access token with the stored user profile.
 *
 * Refresh responses may include a user object. When they do, that profile is
 * treated as the source of truth. Otherwise the current local user is checked
 * against the token claims so a mismatched admin/enterprise session cannot
 * keep issuing requests after a token rotation.
 */
/**
 * 解码 JWT payload（不校验签名，仅读取 claims）。
 * @param {string} token access token
 * @returns {Object|null}
 */
// 定义 decodeJwtPayload 的前端行为与交互边界。
export function decodeJwtPayload(token) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const segment = String(token || '').split('.')[1]
    // 根据当前状态选择对应的界面或交互分支。
    if (!segment) return null
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const normalized = segment.replace(/-/g, '+').replace(/_/g, '/')
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const padded = normalized + '='.repeat((4 - (normalized.length % 4)) % 4)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const raw = globalThis.atob(padded)
    // 结束当前分支并向调用方传递结果或错误。
    return JSON.parse(raw)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 结束当前分支并向调用方传递结果或错误。
    return null
  }
}

/**
 * 判断本地用户是否与当前 access token 属于同一会话。
 * 刷新响应若带 user 则由调用方直接采用；此处只做 token claims 比对。
 * @param {string} accessToken
 * @param {Object} storedUser localStorage 中的用户对象
 * @returns {boolean}
 */
// 定义 sessionMatchesAccessToken 的前端行为与交互边界。
export function sessionMatchesAccessToken(accessToken, storedUser) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!accessToken || !storedUser) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const payload = decodeJwtPayload(accessToken)
  // 根据当前状态选择对应的界面或交互分支。
  if (!payload) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const tokenUserId = payload.user_id
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const storedUserId = storedUser.id ?? storedUser.user_id
  // 根据当前状态选择对应的界面或交互分支。
  if (tokenUserId == null || storedUserId == null) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (String(tokenUserId) !== String(storedUserId)) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (payload.role && storedUser.role && payload.role !== storedUser.role) return false
  // 结束当前分支并向调用方传递结果或错误。
  return true
}

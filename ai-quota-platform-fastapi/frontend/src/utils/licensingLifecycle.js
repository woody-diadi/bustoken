/** 管理员提醒仅解释服务端状态；实际准入和截止时间仍由后端验签决定。 */
// 按 UTC 秒比较真实剩余时间，天数仅用于展示，不引入任何宽限时间。
const DAY_MS = 24 * 60 * 60 * 1000

// 导出接口：定义函数 licensingLifecycleNotice，接收 status, now = Date.now()
export function licensingLifecycleNotice(status, now = Date.now()) {
  // 尚未读取状态不猜测永久授权；无效状态优先于人数和临近到期提醒。
  if (!status) return null
  // 根据 status、license_verification 区分处理路径，只推进当前适用的逻辑
  if (status.license_verification !== 'verified') {
    // 将 type、reasonCode、status、verification_error_code 交还调用方，结束本次处理路径
    return { type: 'error', reasonCode: status.verification_error_code || 'LICENSE_CHECK_UNAVAILABLE' }
  }
  // 根据 status、user_limit_exceeded 区分处理路径，只推进当前适用的逻辑
  if (status.user_limit_exceeded === true) {
    // 将 type、reasonCode 交还调用方，结束本次处理路径
    return { type: 'error', reasonCode: 'LICENSE_USER_LIMIT_EXCEEDED' }
  }
  // 根据 status、expires_at 区分处理路径，只推进当前适用的逻辑
  if (status.expires_at === null) return null
  // 根据 Number、isSafeInteger、status、expires_at、isFinite 区分处理路径，只推进当前适用的逻辑
  if (!Number.isSafeInteger(status.expires_at) || status.expires_at < 0 || !Number.isFinite(now)) {
    // 将 type、reasonCode 交还调用方，结束本次处理路径
    return { type: 'error', reasonCode: 'LICENSE_CHECK_UNAVAILABLE' }
  }

  // 恰好到期立即切换错误；30 天和 7 天边界均包含在对应提醒范围内。
  const remaining = status.expires_at * 1000 - now
  // 根据 remaining 区分处理路径，只推进当前适用的逻辑
  if (remaining <= 0) return { type: 'error', reasonCode: 'LICENSE_EXPIRED' }
  // 根据 remaining、DAY_MS 区分处理路径，只推进当前适用的逻辑
  if (remaining > 30 * DAY_MS) return null
  // 将 type、remaining、DAY_MS、messageKey、days 交还调用方，结束本次处理路径
  return {
    type: remaining <= 7 * DAY_MS ? 'warning' : 'info',
    messageKey: remaining <= 7 * DAY_MS ? 'licensing.lifecycle.urgent' : 'licensing.lifecycle.expiring',
    days: Math.ceil(remaining / DAY_MS)
  }
}

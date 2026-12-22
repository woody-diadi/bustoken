/**
 * 供应商账号列表的额度预览：按可用性模式挑选窗口、计算占用和分组。
 *
 * 上游额度窗口展示 5h / 周 / 月。预付账号只展示余额窗口。
 * 无限制账号不画进度条。占用率为 0~1，进度条按已用比例着色。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { toFiniteNumber } from './display.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const WINDOW_ORDER = Object.freeze(['five_hour', 'weekly', 'monthly'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const MINUTE = 60_000
// 初始化或更新当前状态，供后续渲染和交互使用。
const HOUR = 60 * MINUTE
// 初始化或更新当前状态，供后续渲染和交互使用。
const DAY = 24 * HOUR

/**
 * 按可用性模式选出列表要画的窗口。
 * @param {{ availability_mode?: string, quota_windows?: object[] }} account
 * @returns {object[]}
 */
// 定义 selectPreviewWindows 的前端行为与交互边界。
export function selectPreviewWindows(account) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const windows = Array.isArray(account?.quota_windows) ? account.quota_windows : []
  // 根据当前状态选择对应的界面或交互分支。
  if (account?.availability_mode === 'unlimited') return []
  // 根据当前状态选择对应的界面或交互分支。
  if (account?.availability_mode === 'prepaid_balance') {
    const balance = windows.find((row) => row.window_type === 'balance')
    return balance ? [balance] : []
  }
  // 结束当前分支并向调用方传递结果或错误。
  return WINDOW_ORDER.map((type) => windows.find((row) => row.window_type === type)).filter(Boolean)
}

/**
 * 仅格式化上游明确报告的比例或百分数，不从已用/总量推算。
 * @param {object} [window]
 * @returns {number|null}
 */
// 定义 utilizationPercent 的前端行为与交互边界。
export function utilizationPercent(window) {
  const attributes = window?.attributes
  if (attributes?.data_origin !== 'upstream') return null
  const percent = toFiniteNumber(attributes.reported_percent)
  if (percent !== null) return percent
  const utilization = toFiniteNumber(attributes.reported_utilization)
  return utilization == null ? null : utilization * 100
}

/**
 * 进度条色档：绿 <80%，黄 ≥80%，耗尽或余额 ≥90% 为红。
 * @param {{ percent?: number|null, status?: string, mode?: string }} input
 * @returns {'good'|'warn'|'crit'|'unknown'}
 */
// 定义 meterTone 的前端行为与交互边界。
export function meterTone({ percent = null, status = '', mode = '' } = {}) {
  // 根据当前状态选择对应的界面或交互分支。
  if (status === 'exhausted' || status === 'credential_invalid') return 'crit'
  // 根据当前状态选择对应的界面或交互分支。
  if (percent == null) return 'unknown'
  // 根据当前状态选择对应的界面或交互分支。
  if (percent >= 100) return 'crit'
  // 根据当前状态选择对应的界面或交互分支。
  if (mode === 'prepaid_balance' && percent >= 90) return 'crit'
  // 根据当前状态选择对应的界面或交互分支。
  if (status === 'warning' || percent >= 80) return 'warn'
  // 结束当前分支并向调用方传递结果或错误。
  return 'good'
}

/**
 * 重置倒计时；已过期或缺失时返回空串。
 * @param {*} resetAt
 * @param {number} [now]
 * @returns {string}
 */
// 定义 formatResetCountdown 的前端行为与交互边界。
export function formatResetCountdown(resetAt, now = Date.now()) {
  // 根据当前状态选择对应的界面或交互分支。
  if (resetAt == null || resetAt === '') return ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const target = new Date(resetAt).getTime()
  // 根据当前状态选择对应的界面或交互分支。
  if (!Number.isFinite(target)) return ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const delta = target - now
  // 根据当前状态选择对应的界面或交互分支。
  if (delta <= 0) return ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const days = Math.floor(delta / DAY)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const hours = Math.floor((delta % DAY) / HOUR)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const minutes = Math.floor((delta % HOUR) / MINUTE)
  // 根据当前状态选择对应的界面或交互分支。
  if (days > 0) return hours > 0 ? `${days}d ${hours}h` : `${days}d`
  // 根据当前状态选择对应的界面或交互分支。
  if (hours > 0) return minutes > 0 ? `${hours}h ${minutes}m` : `${hours}h`
  // 结束当前分支并向调用方传递结果或错误。
  return `${Math.max(minutes, 1)}m`
}

/**
 * 当前页账号按供应商首次出现顺序分组。
 * @param {object[]} accounts
 * @param {(id: number) => string} resolveName
 * @returns {{ providerId: number, name: string, mode: string, accounts: object[] }[]}
 */
// 定义 groupAccountsByProvider 的前端行为与交互边界。
export function groupAccountsByProvider(accounts, resolveName) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const groups = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const seen = new Map()
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const account of accounts || []) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const providerId = Number(account.provider_id)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    let group = seen.get(providerId)
    // 根据当前状态选择对应的界面或交互分支。
    if (!group) {
      // 同步 group 的阶段状态，使后续读取反映本次处理结果
      group = { providerId, name: resolveName(providerId), accounts: [] }
      // 通过 seen.set 完成 quotaPreview 此阶段的边界操作
      seen.set(providerId, group)
      // 经 groups.push 累积本轮成员，让后续处理使用完整列表
      groups.push(group)
    }
    // 经 group.accounts.push 累积本轮成员，让后续处理使用完整列表
    group.accounts.push(account)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return groups.map((group) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const modes = [...new Set(group.accounts.map((item) => item.availability_mode).filter(Boolean))]
    // 结束当前分支并向调用方传递结果或错误。
    return { ...group, mode: modes.length === 1 ? modes[0] : '' }
  })
}

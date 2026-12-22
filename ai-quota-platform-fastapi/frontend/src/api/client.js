/**
 * ============================================
 * QUOTA-EQ 前端契约层公共设施
 * ============================================
 *
 * 所有领域 API 模块（governance/supply/rates/costing/accounting/alerts）
 * 共享的统一约定：
 *   1. 响应解包：后端统一 { code, message, data } 包装，这里统一取 data。
 *   2. 分页：请求参数 page/per_page（per_page <= 100），
 *      响应 { items, page, per_page, total, pages }。
 *   3. 错误：HTTP 状态 + data.error_code/details/retryable 的结构化守卫，
 *      页面据此区分 403 权限、404 不存在、409 并发冲突和可重试错误。
 *   4. 幂等：治理写操作必须携带 Idempotency-Key 请求头
 *      （或 body.idempotency_key），这里统一生成和注入。
 *   5. Decimal：金额/QUOTA-EQ/费率以后端序列化字符串传输，
 *      前端不做 binary float 运算。
 *   6. 时间：后端为 UTC ISO（%Y-%m-%dT%H:%M:%S.%fZ），提交前统一转 UTC，
 *      显示由 utils/dateTime.js 转本地时区。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { createIdempotencyKey } from '../utils/idempotency.js'

/**
 * 解包后端统一响应，返回 data 部分。
 * @param {Promise} promise axios 请求 Promise（响应拦截器已返回 payload）
 * @returns {Promise<*>} 业务数据
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const data = (promise) => promise.then((response) => response.data)

// ============================================================
// 分页
// ============================================================

/**
 * 把组件分页状态转换为后端查询参数。
 * @param {{ page?: number, pageSize?: number }} input
 * @returns {{ page: number, per_page: number }}
 */
// 定义 pageParams 的前端行为与交互边界。
export function pageParams({ page = 1, pageSize = 20 } = {}) {
  // 结束当前分支并向调用方传递结果或错误。
  return { page, per_page: pageSize }
}

/**
 * 规范化分页响应，屏蔽 items/per_page 的命名差异。
 * @param {*} payload 接口 data 部分
 * @returns {{ items: Array, page: number, perPage: number, total: number, pages: number }}
 */
// 定义 normalizePage 的前端行为与交互边界。
export function normalizePage(payload) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const source = payload || {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const items = Array.isArray(source) ? source : source.items || []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const perPage = Number(source.per_page ?? items.length) || items.length
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const total = Number(source.total ?? items.length) || 0
  // 结束当前分支并向调用方传递结果或错误。
  return {
    items,
    page: Number(source.page ?? 1) || 1,
    perPage,
    total,
    pages: Number(source.pages ?? (perPage ? Math.ceil(total / perPage) : 0)) || 0
  }
}

// ============================================================
// 统一错误守卫（权限响应）
// ============================================================

/** 提取 HTTP 状态码（业务错误由拦截器映射到 response.status）。 */
export function errorStatus(error) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const status = Number(error?.response?.status)
  // 结束当前分支并向调用方传递结果或错误。
  return Number.isFinite(status) ? status : 0
}

/** 提取后端结构化错误码（data.error_code），无则返回空串。 */
export function errorCode(error) {
  // 结束当前分支并向调用方传递结果或错误。
  return error?.response?.data?.data?.error_code || ''
}

/** 409 并发/状态冲突（如 expected_source_quota_account_id 断言失败）。 */
export function isConflictError(error) {
  // 结束当前分支并向调用方传递结果或错误。
  return errorStatus(error) === 409
}

/** 后端标记可重试（429/503 或 data.retryable）。 */
export function isRetryableError(error) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const status = errorStatus(error)
  // 根据当前状态选择对应的界面或交互分支。
  if (status === 429 || status === 503) return true
  // 结束当前分支并向调用方传递结果或错误。
  return error?.response?.data?.data?.retryable === true
}

// ============================================================
// 幂等
// ============================================================

/**
 * 生成携带 Idempotency-Key 的请求配置。
 * 治理域所有资金写操作都要求该头；未显式传入时自动生成。
 * @param {string} [key] 调用方提供的幂等键（重试同一操作时必须复用）
 * @param {string} [prefix] 自动生成时的前缀
 * @returns {{ headers: { 'Idempotency-Key': string } }}
 */
// 定义 idempotencyConfig 的前端行为与交互边界。
export function idempotencyConfig(key, prefix = 'fe') {
  // 结束当前分支并向调用方传递结果或错误。
  return { headers: { 'Idempotency-Key': key || createIdempotencyKey(prefix) } }
}

// ============================================================
// Decimal（字符串传输，禁止 binary float 运算）
// ============================================================

// 保存 DECIMAL_PATTERN 的阶段状态，供 client 后续判断与输出使用
const DECIMAL_PATTERN = /^-?\d+(\.\d+)?$/

/** Parse a fixed 12-place amount with BigInt; excess fractional places truncate toward zero. */
export function parseScaled(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const text = String(value ?? '').trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (!DECIMAL_PATTERN.test(text)) return null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const negative = text.startsWith('-')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const [integer, fraction = ''] = (negative ? text.slice(1) : text).split('.')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scaled = BigInt(integer) * (10n ** 12n) + BigInt((fraction + '0'.repeat(12)).slice(0, 12))
  // 结束当前分支并向调用方传递结果或错误。
  return negative ? -scaled : scaled
}

/**
 * 把表单输入规范化为 Decimal 字符串。
 * 只接受字符串或整数 number；浮点 number 会被拒绝以避免精度损失。
 * @param {*} value 用户输入
 * @param {string} [field] 字段名（用于错误信息）
 * @returns {string} 规范化后的 Decimal 字符串
 */
// 定义 normalizeDecimalInput 的前端行为与交互边界。
export function normalizeDecimalInput(value, field = 'amount') {
  // 整数 number 可以无损转成字符串，小数 number 必须由调用方以字符串提交。
  if (typeof value === 'number') {
    // 非有限数值不能进入后端 Decimal 字段。
    if (!Number.isFinite(value)) throw new Error(`${field} 必须是有限数值`)
    // 拒绝浮点 number，避免 JavaScript binary float 带来的精度丢失。
    if (!Number.isInteger(value)) {
      // 结束当前分支并向调用方传递结果或错误。
      throw new Error(`${field} 请以字符串形式提交小数，避免浮点精度损失`)
    }
    // 结束当前分支并向调用方传递结果或错误。
    return String(value)
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const text = String(value ?? '').trim()
  // 字符串必须匹配后端接受的十进制格式。
  if (!DECIMAL_PATTERN.test(text)) throw new Error(`${field} 不是合法的十进制数值`)
  // 结束当前分支并向调用方传递结果或错误。
  return text
}

/**
 * 去掉 Decimal 字符串尾部的无效零，仅用于展示；不改变数值语义。
 * @param {*} value 后端返回的 Decimal 字符串（如 "1.230000000000"）
 * @param {number} [maxPlaces] 最多保留的小数位数
 * @returns {string}
 */
// 定义 formatDecimal 的前端行为与交互边界。
export function formatDecimal(value, maxPlaces = 12) {
  // 根据当前状态选择对应的界面或交互分支。
  if (value === null || value === undefined || value === '') return ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const text = String(value).trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (!DECIMAL_PATTERN.test(text)) return text
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const negative = text.startsWith('-')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const unsigned = negative ? text.slice(1) : text
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let [integer, fraction = ''] = unsigned.split('.')
  // 同步 fraction 的阶段状态，使后续读取反映本次处理结果
  fraction = fraction.slice(0, maxPlaces).replace(/0+$/, '')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = fraction ? `${integer}.${fraction}` : integer
  // 结束当前分支并向调用方传递结果或错误。
  return (negative ? '-' : '') + result
}

/**
 * 判断两个 Decimal 字符串是否数值相等（不经过浮点）。
 * @param {*} left
 * @param {*} right
 * @returns {boolean}
 */
// 定义 decimalEquals 的前端行为与交互边界。
export function decimalEquals(left, right) {
  /** 将 Decimal 字符串和数值转换为可比较的标准文本。 */
  const normalize = (value) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const text = formatDecimal(value, 12)
    // 根据当前状态选择对应的界面或交互分支。
    if (!DECIMAL_PATTERN.test(text)) return null
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const negative = text.startsWith('-')
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const unsigned = negative ? text.slice(1) : text
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const [integer, fraction = ''] = unsigned.split('.')
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const normalizedInteger = integer.replace(/^0+(?=\d)/, '')
    // 结束当前分支并向调用方传递结果或错误。
    return `${negative ? '-' : ''}${normalizedInteger}.${fraction}`
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const a = normalize(left)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const b = normalize(right)
  // 结束当前分支并向调用方传递结果或错误。
  return a !== null && a === b
}

// ============================================================
// UTC 时间
// ============================================================

/**
 * 把 Date/时间输入转换为后端期望的 UTC ISO 字符串。
 * @param {Date|string|number} [value] 默认为当前时间
 * @returns {string} 如 2026-08-09T06:00:00.000000Z
 */
// 定义 toUtcIsoString 的前端行为与交互边界。
export function toUtcIsoString(value = new Date()) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const date = value instanceof Date ? value : new Date(value)
  // 无法解析的输入直接报错，避免提交本地化或 Invalid Date 文本。
  if (Number.isNaN(date.getTime())) throw new Error('无法转换为 UTC 时间')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const base = date.toISOString() // YYYY-MM-DDTHH:mm:ss.sssZ
  // 结束当前分支并向调用方传递结果或错误。
  return base.replace(/\.(\d{3})Z$/, (match, millis) => `.${millis}000Z`)
}

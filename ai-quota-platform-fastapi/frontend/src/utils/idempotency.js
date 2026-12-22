/**
 * ============================================
 * 幂等键生成
 * ============================================
 *
 * 治理/资金写操作需要 Idempotency-Key。同一用户操作重试时应复用旧键，
 * 本函数只负责生成新键，不负责缓存。
 *
 * 导出：createIdempotencyKey
 */
/**
 * 生成一次性幂等键：前缀 + 时间戳 + 随机段。
 * @param {string} [prefix='request'] 业务前缀，便于日志区分来源
 * @returns {string}
 */
// 定义 createIdempotencyKey 的前端行为与交互边界。
export function createIdempotencyKey(prefix = 'request') {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const randomPart = globalThis.crypto?.randomUUID?.() || Math.random().toString(16).slice(2)
  // 结束当前分支并向调用方传递结果或错误。
  return `${prefix}:${Date.now()}:${randomPart}`
}

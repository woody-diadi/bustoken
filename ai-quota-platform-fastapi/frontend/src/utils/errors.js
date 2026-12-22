/**
 * ============================================
 * 接口错误文案提取
 * ============================================
 *
 * 从 axios/FastAPI 错误对象中取出可展示的 message/detail。
 * 优先业务 message，其次校验 detail 数组，最后回退 Error.message。
 *
 * 导出：errorMessage
 */
/**
 * 提取用户可读的错误信息。
 * @param {*} error axios 错误或普通 Error
 * @param {string} [fallback=''] 都取不到时的兜底文案
 * @returns {string}
 */
// 定义 errorMessage 的前端行为与交互边界。
export function errorMessage(error, fallback = '') {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = error?.response?.data
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const detail = Array.isArray(data?.detail)
    ? data.detail.map((item) => item?.msg || String(item)).join('；')
    : (typeof data?.detail === 'string' ? data.detail : '')
  // 结束当前分支并向调用方传递结果或错误。
  return data?.message || detail || error?.message || fallback
}

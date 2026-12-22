/**
 * ============================================
 * 通用展示与数值格式化
 * ============================================
 *
 * 表格/详情里反复出现的空值、枚举翻译、数值格式化和 JSON 展示。
 * 翻译 miss 时回退原始值，避免 i18n key 泄漏到界面。
 *
 * 导出：isBlank / translatedValue / toFiniteNumber
 *       formatNumber / formatJson / formatDisplayValue
 */
/**
 * 是否视为空值（null / undefined / 空串）。
 * @param {*} value
 * @returns {boolean}
 */
// 定义 isBlank 的前端行为与交互边界。
export function isBlank(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return value === null || value === undefined || value === ''
}

/**
 * 按 `namespace.value` 翻译枚举；key 不存在时回退原值。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} namespace i18n 命名空间
 * @param {*} value 枚举值
 * @param {string} [emptyValue='-']
 * @returns {string}
 */
// 定义 translatedValue 的前端行为与交互边界。
export function translatedValue(t, namespace, value, emptyValue = '-') {
  // 根据当前状态选择对应的界面或交互分支。
  if (isBlank(value)) return emptyValue
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = `${namespace}.${value}`
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const translated = t(key)
  // 结束当前分支并向调用方传递结果或错误。
  return translated === key ? String(value) : translated
}

/**
 * 转有限数字，无法解析时返回 null。
 * @param {*} value
 * @returns {number|null}
 */
// 定义 toFiniteNumber 的前端行为与交互边界。
export function toFiniteNumber(value) {
  // 根据当前状态选择对应的界面或交互分支。
  if (isBlank(value)) return null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const number = Number(value)
  // 结束当前分支并向调用方传递结果或错误。
  return Number.isFinite(number) ? number : null
}

/** Display a ratio as a percentage with explicit precision and null placeholder. */
export function formatPercent(value, digits = 2, emptyValue = '--') {
  // 结束当前分支并向调用方传递结果或错误。
  return value == null ? emptyValue : `${(Number(value) * 100).toFixed(digits)}%`
}

/**
 * 本地化数字展示。
 * @param {*} value
 * @param {string} [locale='zh-CN']
 * @param {Intl.NumberFormatOptions} [options={}]
 * @param {string} [emptyValue='-']
 * @returns {string}
 */
// 定义 formatNumber 的前端行为与交互边界。
export function formatNumber(value, locale = 'zh-CN', options = {}, emptyValue = '-') {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const number = toFiniteNumber(value)
  // 结束当前分支并向调用方传递结果或错误。
  return number === null ? emptyValue : number.toLocaleString(locale, options)
}

/**
 * 对象转格式化 JSON 文本；字符串原样返回。
 * @param {*} value
 * @param {string} [emptyValue='-']
 * @returns {string}
 */
// 定义 formatJson 的前端行为与交互边界。
export function formatJson(value, emptyValue = '-') {
  // 根据当前状态选择对应的界面或交互分支。
  if (isBlank(value)) return emptyValue
  // 根据当前状态选择对应的界面或交互分支。
  if (typeof value === 'string') return value
  // 统一处理异步操作失败和资源收尾。
  try {
    // 结束当前分支并向调用方传递结果或错误。
    return JSON.stringify(value, null, 2)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 结束当前分支并向调用方传递结果或错误。
    return String(value)
  }
}

/**
 * 把任意值压成单行展示文本（数组/对象展开）。
 * @param {*} value
 * @param {{ arraySeparator?: string, emptyValue?: string, objectSeparator?: string }} [options]
 * @returns {string}
 */
// 定义 formatDisplayValue 的前端行为与交互边界。
export function formatDisplayValue(value, { arraySeparator = '、', emptyValue = '-', objectSeparator = '；' } = {}) {
  // 根据当前状态选择对应的界面或交互分支。
  if (isBlank(value)) return emptyValue
  // 根据当前状态选择对应的界面或交互分支。
  if (Array.isArray(value)) return value.join(arraySeparator) || emptyValue
  // 根据当前状态选择对应的界面或交互分支。
  if (typeof value === 'object') {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const entries = Object.entries(value)
    // 根据当前状态选择对应的界面或交互分支。
    if (!entries.length) return emptyValue
    // 结束当前分支并向调用方传递结果或错误。
    return entries.map(([key, item]) => `${key}: ${typeof item === 'object' ? JSON.stringify(item) : String(item)}`).join(objectSeparator)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return String(value)
}

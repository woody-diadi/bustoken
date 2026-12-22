/**
 * ============================================
 * 日期时间展示与选择器格式化
 * ============================================
 *
 * 后端时间为 UTC ISO；展示时转浏览器本地时区，且固定 YYYY-MM-DD HH:mm:ss，
 * 避免 locale 标点差异。日期时间选择器需要带本地 offset，不能先转 UTC。
 *
 * 导出：formatDateTime / formatPickerDateTime / createTodayDateTimeRange / createDateTimeRangeDefaultTime
 */
/** 非法日期输入回退为尽量可读的原始日期时间文本。 */
function fallbackDateTime(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const normalized = String(value).trim().replace('T', ' ')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const match = normalized.match(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}/)
  // 结束当前分支并向调用方传递结果或错误。
  return match?.[0] || normalized
}

/**
 * Format an API timestamp in the browser's local timezone without locale-specific
 * punctuation, milliseconds, or timezone suffixes.
 */
/**
 * 把接口时间格式化为本地 `YYYY-MM-DD HH:mm:ss`。
 * 非法日期回退为去掉 T 的原始字符串，避免表格出现 Invalid Date。
 * @param {*} value Date 或可被 Date 解析的字符串
 * @param {string} [emptyValue='-']
 * @returns {string}
 */
// 定义 formatDateTime 的前端行为与交互边界。
export function formatDateTime(value, emptyValue = '-') {
  // 根据当前状态选择对应的界面或交互分支。
  if (value === null || value === undefined || value === '') return emptyValue

  // 初始化或更新当前状态，供后续渲染和交互使用。
  const date = value instanceof Date ? value : new Date(value)
  // 根据当前状态选择对应的界面或交互分支。
  if (Number.isNaN(date.getTime())) return fallbackDateTime(value)

  // 结束当前分支并向调用方传递结果或错误。
  return [
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`,
    `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  ].join(' ')
}

/** Locale-style datetime for views that already use the browser's locale format. */
export function formatLocaleDateTime(value, locale, options = {}, emptyValue = '--') {
  // 结束当前分支并向调用方传递结果或错误。
  return value ? new Date(value).toLocaleString(locale, options) : emptyValue
}

/** 将日期时间字段补齐为两位数字。 */
function pad(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return String(value).padStart(2, '0')
}

/**
 * Format a Date for Element Plus date-time pickers while preserving the
 * browser's local offset instead of converting the value to UTC.
 */
/**
 * 生成 Element Plus 日期时间选择器所需的本地 ISO（可带 offset）。
 * @param {*} value
 * @param {boolean} [includeOffset=true] 是否附加本地时区偏移
 * @returns {string}
 */
// 定义 formatPickerDateTime 的前端行为与交互边界。
export function formatPickerDateTime(value, includeOffset = true) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const date = value instanceof Date ? value : new Date(value)
  // 根据当前状态选择对应的界面或交互分支。
  if (Number.isNaN(date.getTime())) return ''

  // 初始化或更新当前状态，供后续渲染和交互使用。
  const base = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  // 根据当前状态选择对应的界面或交互分支。
  if (!includeOffset) return base

  // 初始化或更新当前状态，供后续渲染和交互使用。
  const offsetMinutes = -date.getTimezoneOffset()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const sign = offsetMinutes >= 0 ? '+' : '-'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const absoluteOffset = Math.abs(offsetMinutes)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const offset = `${sign}${pad(Math.floor(absoluteOffset / 60))}:${pad(absoluteOffset % 60)}`
  // 结束当前分支并向调用方传递结果或错误。
  return `${base}${offset}`
}

/** Return today's local start and end timestamps for query range defaults. */
/**
 * 生成本地自然日范围；半开区间显式使用次日零点，其他调用方保留原截止时刻。
 * @param {{ includeOffset?: boolean, endExclusive?: boolean }} [options]
 * @returns {[string, string]}
 */
// 由接口的截止语义显式选择边界，避免影响仍使用包含截止时刻的查询。
export function createTodayDateTimeRange({ includeOffset = true, endExclusive = false } = {}) {
  // 以本地日历日归零，页面显示与请求参数使用同一组时间。
  const start = new Date()
  // 通过 start.setHours 完成 dateTime 此阶段的边界操作
  start.setHours(0, 0, 0, 0)
  // 经 Date 准备 end，供后续状态判断或输出复用
  const end = new Date(start)
  // 按日历推进一天，兼容跨月、跨年及夏令时导致的非 24 小时自然日。
  if (endExclusive) end.setDate(end.getDate() + 1)
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else end.setHours(23, 59, 59, 0)
  // 分别计算两端时区偏移，夏令时切换日的两个零点可能具有不同偏移。
  return [formatPickerDateTime(start, includeOffset), formatPickerDateTime(end, includeOffset)]
}

/** Include every microsecond of the last selected second at the picker's UTC offset. */
export function inclusiveDateTimeParams(range) {
  if (!Array.isArray(range) || range.length !== 2 || !range[0] || !range[1]) return {}
  return {
    start_date: range[0],
    end_date: range[1].replace(/(T\d{2}:\d{2}:\d{2})(Z|[+-]\d{2}:\d{2})$/, '$1.999999$2')
  }
}

/** Default times used when a user picks dates in a datetimerange picker. */
/**
 * datetimerange 选日期时的默认时刻；半开区间两端均为零点，不改动用户选中的日期。
 * @param {{ endExclusive?: boolean }} [options]
 * @returns {[Date, Date]}
 */
// 仅提供时间选择默认值，精确截止时间始终以控件实际显示和提交的值为准。
export function createDateTimeRangeDefaultTime({ endExclusive = false } = {}) {
  // 包含截止时刻的旧调用方保留原默认值，半开查询使用所选日期的零点。
  return [
    new Date(2000, 0, 1, 0, 0, 0),
    endExclusive ? new Date(2000, 0, 1, 0, 0, 0) : new Date(2000, 0, 1, 23, 59, 59)
  ]
}

/**
 * 展示统计桶：业务日期保留归属，小时桶按浏览器本地时间展示并保留偏移以区分重复小时。
 * @param {string} value 企业自然日期或带时区的小时起点
 * @returns {string}
 */
export function formatTimeBucket(value) {
  // 日期代表企业账务归属，不应作为 UTC 零点转成本地的前一天。
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value
  // 夏令时回拨时同名小时具有不同偏移，图表标签仍能区分两个实际时间点。
  return formatPickerDateTime(value).replace('T', ' ') || value
}

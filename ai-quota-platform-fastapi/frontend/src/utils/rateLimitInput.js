/** 保留原始输入供提交校验；空值不能悄悄变为不限，负数不能变为正数。 */
export const validRateLimitInput = (value, maximum) => {
  // 只接受显式非负十进制整数，排除空白、指数、小数、符号和不安全数值。
  const text = String(value ?? '').trim()
  // 将 test、text、Number、isSafeInteger、maximum 交还调用方，结束本次处理路径
  return /^\d+$/.test(text) && Number.isSafeInteger(Number(text)) && Number(text) <= maximum
}

/** Shared numeric input grammar and submission checks; never repair an invalid number by deleting text. */

/** Keep component precision within JavaScript's supported fixed-point formatting range. */
export function numericPrecision(value) {
  // Precision is field metadata; malformed metadata retains the existing integer default.
  const precision = Number(value)
  // 将 Number、isFinite、precision、Math、min 交还调用方，结束本次处理路径
  return Number.isFinite(precision) ? Math.min(100, Math.max(0, Math.trunc(precision))) : 0
}

/** Compare decimal values exactly, including the exponent used by Number.toString(). */
function decimalSignature(text) {
  // Removing insignificant zeros permits +5, .5 and 1.20 without permitting precision loss.
  const [mantissa, power = '0'] = text.toLowerCase().split('e')
  // 经 mantissa.replace(/^[+-]/, '').split 准备 [integer, fraction = '']，供后续状态判断或输出复用
  const [integer, fraction = ''] = mantissa.replace(/^[+-]/, '').split('.')
  // 经 (integer + fraction).replace 准备 digits，供后续状态判断或输出复用
  const digits = (integer + fraction).replace(/^0+/, '')
  // 根据 digits 区分处理路径，只推进当前适用的逻辑
  if (!digits) return '0'
  // 经 digits.replace 准备 significant，供后续状态判断或输出复用
  const significant = digits.replace(/0+$/, '')
  // 将 text、startsWith、significant、Number、power 交还调用方，结束本次处理路径
  return `${text.startsWith('-') ? '-' : ''}${significant}e${Number(power) - fraction.length + digits.length - significant.length}`
}

/** Return a localized error descriptor, or null for a valid number/allowed empty value. */
export function numericInputError(value, { min, max, precision = 0, required = false } = {}) {
  // Empty is distinct from invalid text; callers explicitly choose whether clearing is allowed.
  const error = (name, params = {}) => ({ key: `common.numericInput.${name}`, params })
  // 根据 value、undefined、trim 区分处理路径，只推进当前适用的逻辑
  if (value === null || value === undefined || (typeof value === 'string' && !value.trim())) {
    // 将 required、error 交还调用方，结束本次处理路径
    return required ? error('required') : null
  }
  // Only complete ordinary decimal text is accepted; booleans/containers/exponents are never coerced.
  if (!['number', 'string'].includes(typeof value)) return error('format')
  // 经 String(value).trim 准备 text，供后续状态判断或输出复用
  const text = String(value).trim()
  // 根据 value、test、text 区分处理路径，只推进当前适用的逻辑
  if (typeof value === 'string' && !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(text)) return error('format')
  // 经 Number 准备 number，供后续状态判断或输出复用
  const number = Number(value)
  // 根据 Number、isFinite、number、Math、abs 区分处理路径，只推进当前适用的逻辑
  if (!Number.isFinite(number) || Math.abs(number) > Number.MAX_SAFE_INTEGER) return error('safeNumber')
  // A valid-looking long decimal must not silently round or underflow during conversion to Number.
  if (decimalSignature(text) !== decimalSignature(String(number))) return error('safeNumber')
  // 经 numericPrecision 准备 places，供后续状态判断或输出复用
  const places = numericPrecision(precision)
  // 保存 fractionLength 的阶段状态，供 numericInput 后续判断与输出使用
  const fractionLength = typeof value === 'string' ? (text.split('.')[1] || '').length
    : Math.max(0, -Number(decimalSignature(text).split('e')[1] || 0))
  // 根据 places、Number、isInteger、number、value 区分处理路径，只推进当前适用的逻辑
  if (places === 0 && (!Number.isInteger(number) || (typeof value === 'string' && text.includes('.')))) return error('integer')
  // 根据 fractionLength、places 区分处理路径，只推进当前适用的逻辑
  if (fractionLength > places) return error('precision', { precision: places })
  // Bounds are checked after syntax, so -5 stays -5 and out-of-range values are not clamped.
  if (min !== undefined && min !== null && min !== '' && number < Number(min)) return error('minimum', { min })
  // 根据 max、undefined、number、Number 区分处理路径，只推进当前适用的逻辑
  if (max !== undefined && max !== null && max !== '' && number > Number(max)) return error('maximum', { max })
  // 将 此分支约定的值 交还调用方，结束本次处理路径
  return null
}

/** Check the current model before serialization, even if a field is hidden or has not blurred. */
export function validateNumericFields(fields, t, notify) {
  // Stop before any request or default-value conversion, and identify the field when a label is available.
  for (const { value, label, ...constraints } of fields) {
    // 经 numericInputError 准备 error，供后续状态判断或输出复用
    const error = numericInputError(value, constraints)
    // 根据 error 区分处理路径，只推进当前适用的逻辑
    if (!error) continue
    // 经 t 准备 message，供后续状态判断或输出复用
    const message = t(error.key, error.params)
    // 通过 notify 完成 numericInput 此阶段的边界操作
    notify(label ? t('common.numericInput.fieldError', { field: label, message }) : message)
    // 将 此分支约定的值 交还调用方，结束本次处理路径
    return false
  }
  // 将 此分支约定的值 交还调用方，结束本次处理路径
  return true
}

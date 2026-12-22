/** Bind required rules to the current translator; pages retain reactive rule construction. */
export function createRequiredRules(t) {
  // 结束当前分支并向调用方传递结果或错误。
  return {
    requiredInputRule: label => ({
      validator: (_rule, value, callback) => String(value ?? '').trim()
        ? callback()
        : callback(new Error(t('common.pleaseInput', { field: label }))),
      trigger: ['blur', 'change']
    }),
    requiredSelectRule: label => ({
      required: true,
      message: t('common.pleaseSelect', { field: label }),
      trigger: 'change'
    })
  }
}

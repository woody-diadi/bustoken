/** Budget drafts share the backend's interval, exact ratio and scope rules before submission. */

/** Date pickers produce Date objects; empty or corrupted values cannot default to the Unix epoch. */
function budgetDate(value, c) {
  // Match MySQL's UTC datetime range and reject implicit conversion of null, numbers and containers.
  if (!(value instanceof Date) || !Number.isFinite(value.getTime()) ||
      value.getUTCFullYear() < 1000 || value.getUTCFullYear() > 9999) {
    // 将此路径的失败交给调用方处理，避免按成功状态继续推进
    throw new Error(c('messages.budgetDatetimeInvalid'))
  }
  // 将 value、toISOString 交还调用方，结束本次处理路径
  return value.toISOString()
}

/** Parse decimal text without binary floating point or silent rewriting of malformed values. */
function budgetDecimal(value, message, c) {
  // Inputs are text fields: coercing an array or boolean would hide an invalid form state.
  if (typeof value !== 'string' || !/^\d+(?:\.\d+)?$/.test(value.trim())) throw new Error(c(message))
  // 将 value、trim 交还调用方，结束本次处理路径
  return value.trim()
}

/** Validate the warning threshold without rounding a tiny positive ratio to zero. */
function warningRatio(value, c) {
  // 经 budgetDecimal 准备 text，供后续状态判断或输出复用
  const text = budgetDecimal(value, 'messages.budgetRatioInvalid', c)
  // Strip insignificant zeros only for comparison, preserving the submitted text and exact value.
  const [whole, fraction = ''] = text.split('.')
  // 保存 integer 的阶段状态，供 financialBudgetInput 后续判断与输出使用
  const integer = whole.replace(/^0+/, '') || '0'
  // 经 fraction.replace 准备 significantFraction，供后续状态判断或输出复用
  const significantFraction = fraction.replace(/0+$/, '')
  // 根据 integer、significantFraction 区分处理路径，只推进当前适用的逻辑
  if (!((integer === '0' && significantFraction) || (integer === '1' && !significantFraction))) {
    // 将此路径的失败交给调用方处理，避免按成功状态继续推进
    throw new Error(c('messages.budgetRatioInvalid'))
  }
  // 根据 significantFraction、length 区分处理路径，只推进当前适用的逻辑
  if (significantFraction.length > 6) throw new Error(c('messages.budgetRatioPrecision'))
  // 将 text 交还调用方，结束本次处理路径
  return text
}

/** Build one validated snapshot so the request cannot contain mismatched hidden scope IDs. */
export function financialBudgetPayload(form, c) {
  // Empty dates must be rejected before ISO conversion; instants compare independently of local timezone.
  const periodStart = budgetDate(form.period_start, c)
  // 经 budgetDate 准备 periodEnd，供后续状态判断或输出复用
  const periodEnd = budgetDate(form.period_end, c)
  // 根据 periodEnd、periodStart 区分处理路径，只推进当前适用的逻辑
  if (periodEnd <= periodStart) throw new Error(c('messages.budgetIntervalInvalid'))
  // 经 warningRatio 准备 ratio，供后续状态判断或输出复用
  const ratio = form.followTemplate ? undefined : warningRatio(form.warning_ratio, c)
  // 经 budgetDecimal 准备 amount，供后续状态判断或输出复用
  const amount = budgetDecimal(form.planned_amount, 'messages.budgetAmountInvalid', c)
  // IDs originate from lookup options and must remain positive safe integers; never coerce text or booleans.
  const validId = value => Number.isSafeInteger(value) && value > 0
  // 保存 { scope_type: scope, department_id: department, projec… 的阶段状态，供 financialBudgetInput 后续判断与输出使用
  const { scope_type: scope, department_id: department, project_id: project } = form
  // 根据 scope、validId、department 区分处理路径，只推进当前适用的逻辑
  if (scope === 'department' && !validId(department)) throw new Error(c('messages.budgetDepartmentRequired'))
  // 根据 scope、validId、project 区分处理路径，只推进当前适用的逻辑
  if (scope === 'project' && !validId(project)) throw new Error(c('messages.budgetProjectRequired'))
  // 保存 validScope 的阶段状态，供 financialBudgetInput 后续判断与输出使用
  const validScope = (scope === 'enterprise' && department == null && project == null) ||
    (scope === 'department' && project == null) || (scope === 'project' && department == null)
  // 根据 validScope 区分处理路径，只推进当前适用的逻辑
  if (!validScope) throw new Error(c('messages.budgetScopeInvalid'))
  // The returned body contains only the chosen scope and already validated scalar values.
  return { scope_type: scope, department_id: department ?? null, project_id: project ?? null,
    period_start: periodStart, period_end: periodEnd, planned_amount: amount, ...(ratio === undefined ? {} : { warning_ratio: ratio }) }
}

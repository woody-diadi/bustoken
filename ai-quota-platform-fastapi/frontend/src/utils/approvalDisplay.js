/**
 * ============================================
 * 审批状态与业务类型展示映射
 * ============================================
 *
 * 将审批单的 status / business_type 转为 Element Plus 标签类型和 i18n 文案。
 * 未知枚举回退为原始值或 "-"，避免表格因缺映射而空白。
 *
 * 导出：approvalStatusType / approvalStatusLabel / approvalBusinessTypeLabel
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const APPROVAL_STATUS = {
  pending: { labelKey: 'approvals.statuses.pending', tagType: 'warning' },
  approved: { labelKey: 'approvals.statuses.approved', tagType: 'success' },
  rejected: { labelKey: 'approvals.statuses.rejected', tagType: 'danger' },
  cancelled: { labelKey: 'approvals.statuses.cancelled', tagType: 'info' }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const APPROVAL_BUSINESS_TYPES = {
  quota_change: 'approvals.quotaChange',
  cost_version_publish: 'approvals.costVersionPublish',
  employee_quota: 'approvals.employeeQuota',
  department_funding: 'approvals.departmentFunding',
  project_funding: 'approvals.projectFunding'
}

/**
 * 审批状态对应的 el-tag type。
 * @param {string} status 审批状态（pending/approved/rejected/cancelled）
 * @returns {string} Element Plus tag type，未知状态回退 info
 */
// 定义 approvalStatusType 的前端行为与交互边界。
export function approvalStatusType(status) {
  // 结束当前分支并向调用方传递结果或错误。
  return APPROVAL_STATUS[status]?.tagType || 'info'
}

/**
 * 审批状态的国际化文案。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} status 审批状态
 * @returns {string}
 */
// 定义 approvalStatusLabel 的前端行为与交互边界。
export function approvalStatusLabel(t, status) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = APPROVAL_STATUS[status]?.labelKey
  // 结束当前分支并向调用方传递结果或错误。
  return key ? t(key) : (status || '-')
}

/**
 * 审批业务类型的国际化文案。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} type 业务类型（quota_change/budget_adjust）
 * @returns {string}
 */
// 定义 approvalBusinessTypeLabel 的前端行为与交互边界。
export function approvalBusinessTypeLabel(t, type) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = APPROVAL_BUSINESS_TYPES[type]
  // 结束当前分支并向调用方传递结果或错误。
  return key ? t(key) : (type || '-')
}

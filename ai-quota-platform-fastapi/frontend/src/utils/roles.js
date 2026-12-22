/**
 * ============================================
 * 角色选项、标签与可分配范围
 * ============================================
 *
 * 统一角色枚举的 i18n key 与 el-tag 颜色。
 * assignableRoleValues 按当前登录身份限制“可创建/可分配”的角色，
 * 避免企业主把 admin 赋给员工。
 *
 * 导出：ROLE_OPTIONS / roleTagType / roleLabel / assignableRoleValues
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const ROLE_OPTIONS = [
  { value: 'admin', labelKey: 'roles.admin', tagType: 'danger' },
  { value: 'enterprise_owner', labelKey: 'roles.enterpriseOwner', tagType: 'warning' },
  { value: 'finance_admin', labelKey: 'roles.financeAdmin', tagType: 'primary' },
  { value: 'operations_admin', labelKey: 'roles.operationsAdmin', tagType: 'primary' },
  { value: 'department_admin', labelKey: 'roles.departmentAdmin', tagType: 'success' },
  { value: 'project_manager', labelKey: 'roles.projectManager', tagType: 'warning' },
  { value: 'employee', labelKey: 'roles.employee', tagType: 'info' }
]

// 初始化或更新当前状态，供后续渲染和交互使用。
const ROLE_MAP = Object.fromEntries(ROLE_OPTIONS.map((option) => [option.value, option]))

/**
 * 角色对应的 el-tag type。
 * @param {string} role
 * @returns {string}
 */
// 定义 roleTagType 的前端行为与交互边界。
export function roleTagType(role) {
  // 结束当前分支并向调用方传递结果或错误。
  return ROLE_MAP[role]?.tagType || 'info'
}

/**
 * 角色国际化文案。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} role
 * @returns {string}
 */
// 定义 roleLabel 的前端行为与交互边界。
export function roleLabel(t, role) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const labelKey = ROLE_MAP[role]?.labelKey
  // 结束当前分支并向调用方传递结果或错误。
  return labelKey ? t(labelKey) : (role || '-')
}

/**
 * 当前操作者可分配的角色列表。
 * 与服务端创建矩阵一致；管理现有用户的权限独立维护。
 * @param {{ isAdmin?: boolean, isEnterpriseOwner?: boolean }} auth
 * @returns {string[]}
 */
// 定义 assignableRoleValues 的前端行为与交互边界。
export function assignableRoleValues(auth) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const role = auth?.isAdmin ? 'admin' : auth?.isEnterpriseOwner ? 'enterprise_owner'
    : auth?.isDepartmentAdmin ? 'department_admin' : auth?.role
  // 结束当前分支并向调用方传递结果或错误。
  return creatableRoleValues(role)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const CREATABLE_ROLES = Object.freeze({
  admin: ['enterprise_owner'],
  enterprise_owner: ['finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee'],
  department_admin: ['employee']
})

/** Return a copy so a form cannot mutate the permission matrix for other users. */
export function creatableRoleValues(role) {
  // 结束当前分支并向调用方传递结果或错误。
  return [...(Object.hasOwn(CREATABLE_ROLES, role) ? CREATABLE_ROLES[role] : [])]
}

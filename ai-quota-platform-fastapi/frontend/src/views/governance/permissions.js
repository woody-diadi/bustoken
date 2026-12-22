/**
 * ============================================
 * 治理页角色能力矩阵
 * ============================================
 *
 * 按角色判断额度治理 / 组织管理 / 项目创建等按钮是否可见。
 * 项目管理员只能管理自己作为 project_manager 的项目。
 *
 * 导出：governanceRolePolicy / canManageProjectForRole
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const FULL_QUOTA_ROLES = new Set(['admin', 'enterprise_owner', 'finance_admin'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const KEY_AUTHORIZATION_ROLES = new Set(['admin', 'enterprise_owner', 'department_admin'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const ORGANIZATION_MANAGEMENT_ROLES = new Set(['admin', 'enterprise_owner'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const PROJECT_CREATION_ROLES = new Set(['admin', 'enterprise_owner', 'finance_admin'])

/**
 * 根据角色返回治理页能力开关。
 * @param {string} role
 * @returns {{ employeeMode: boolean, canManageQuota: boolean, canAuthorizeKeys: boolean, canManageOrganization: boolean, canCreateProject: boolean, canCreateSuccessor: boolean }}
 */
// 定义 governanceRolePolicy 的前端行为与交互边界。
export function governanceRolePolicy(role) {
  // 结束当前分支并向调用方传递结果或错误。
  return {
    employeeMode: role === 'employee',
    canManageQuota: FULL_QUOTA_ROLES.has(role),
    canAuthorizeKeys: KEY_AUTHORIZATION_ROLES.has(role),
    canManageOrganization: ORGANIZATION_MANAGEMENT_ROLES.has(role),
    canCreateProject: PROJECT_CREATION_ROLES.has(role),
    canCreateSuccessor: PROJECT_CREATION_ROLES.has(role)
  }
}

/**
 * 是否可管理指定项目：全额度角色或该项目的 project_manager。
 * @param {{ role: string, userId: number|string, project: Object }} input
 * @returns {boolean}
 */
// 定义 canManageProjectForRole 的前端行为与交互边界。
export function canManageProjectForRole({ role, userId, project }) {
  // 根据当前状态选择对应的界面或交互分支。
  if (FULL_QUOTA_ROLES.has(role)) return true
  // 结束当前分支并向调用方传递结果或错误。
  return role === 'project_manager'
    && project?.project_manager_id != null
    && String(project.project_manager_id) === String(userId)
}

/** 检查前端角色矩阵、页面入口和权限边界。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 ../src/views/governance/permissions.js 的正式接口，避免在本模块复制其实现
import { canManageProjectForRole, governanceRolePolicy } from '../src/views/governance/permissions.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')

// 初始化或更新当前状态，供后续渲染和交互使用。
const fullQuotaRoles = ['admin', 'enterprise_owner', 'finance_admin']
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of fullQuotaRoles) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const policy = governanceRolePolicy(role)
  // 核对 policy、canManageQuota 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
  assert.equal(policy.canManageQuota, true, `${role} must manage governance quota`)
  // 核对 canManageProjectForRole、role、userId、project、project_manager_id 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
  assert.equal(canManageProjectForRole({ role, userId: 7, project: { project_manager_id: 99 } }), true)
}

// 核对 filter、role、governanceRolePolicy、canAuthorizeKeys 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.deepEqual(
  ['admin', 'enterprise_owner', 'department_admin'].filter((role) => governanceRolePolicy(role).canAuthorizeKeys),
  ['admin', 'enterprise_owner', 'department_admin']
)

// 初始化或更新当前状态，供后续渲染和交互使用。
const operations = governanceRolePolicy('operations_admin')
// 核对 operations、canManageQuota 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(operations.canManageQuota, false)
// 核对 operations、canAuthorizeKeys 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(operations.canAuthorizeKeys, false)
// 核对 operations、canCreateProject 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(operations.canCreateProject, false)

// 初始化或更新当前状态，供后续渲染和交互使用。
const department = governanceRolePolicy('department_admin')
// 核对 department、canManageQuota 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(department.canManageQuota, false)
// 核对 department、canManageOrganization 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(department.canManageOrganization, false)
// 核对 department、canCreateProject 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(department.canCreateProject, false)
// 核对 department、canCreateSuccessor 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(department.canCreateSuccessor, false)

// 核对 canManageProjectForRole、role、userId、project、project_manager_id 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(
  canManageProjectForRole({ role: 'project_manager', userId: 7, project: { project_manager_id: 7 } }),
  true
)
// 核对 canManageProjectForRole、role、userId、project、project_manager_id 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(
  canManageProjectForRole({ role: 'project_manager', userId: 7, project: { project_manager_id: 8 } }),
  false
)

// 初始化或更新当前状态，供后续渲染和交互使用。
const employee = governanceRolePolicy('employee')
// 核对 employee、employeeMode 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(employee.employeeMode, true)
// 核对 employee、canManageQuota 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(employee.canManageQuota, false)
// 核对 employee、canAuthorizeKeys 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(employee.canAuthorizeKeys, false)
// 核对 canManageProjectForRole、role、userId、project、project_manager_id 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.equal(canManageProjectForRole({ role: 'employee', userId: 7, project: { project_manager_id: 7 } }), false)

// 初始化或更新当前状态，供后续渲染和交互使用。
const quotaSource = readFileSync(
  resolve(frontendRoot, 'src/views/governance/QuotaGovernance.vue'),
  'utf-8'
)
// 遍历当前集合，逐项更新页面状态或输出。
for (const parameter of [
  'department_id', 'project_id', 'owner_user_id', 'access_key_id',
  'has_cycle_policy', 'low_balance'
]) {
  // 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
  assert.match(quotaSource, new RegExp(parameter), `quota page must submit ${parameter}`)
}
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /policyPagination/)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /waitingPagination/)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /v-if="canAuthorizeKeys"[^>]+name="keys"/)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.doesNotMatch(
  quotaSource,
  /v-model="issuanceForm\.ownerUserId"[\s\S]{0,240}:load-options="employeeLookup"/
)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /accessKeyOwnerCandidates/)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /ownerUnavailable/)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /isOwnIssuance\(row\).*row\.status === 'pending'/)
// 核对 quotaSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(quotaSource, /if \(isEmployee\.value\) await loadEmployeeData\(\)/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const governanceApiSource = readFileSync(
  resolve(frontendRoot, 'src/api/governance.js'),
  'utf-8'
)
// 核对 governanceApiSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(governanceApiSource, /access-key-owner-candidates/)
// 核对 governanceApiSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(governanceApiSource, /access-key-issuances\/\$\{issuanceId\}\/claim/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const organizationSource = readFileSync(
  resolve(frontendRoot, 'src/views/governance/OrganizationManagement.vue'),
  'utf-8'
)
// 遍历当前集合，逐项更新页面状态或输出。
for (const pagination of [
  'enterprisePagination', 'departmentPagination', 'projectPagination', 'allocationPagination'
]) {
  // 核对 organizationSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
  assert.match(organizationSource, new RegExp(pagination), `organization page must use ${pagination}`)
}
// 核对 organizationSource 满足 check-fe02-role-matrix 的回归契约，失败即停止验收
assert.match(organizationSource, /keyword: queryKeyword\.value\.trim\(\)/)

// 通过 console.log 输出此处的诊断或检查结果
console.log('FE-02 role matrix smoke passed for all seven built-in roles.')

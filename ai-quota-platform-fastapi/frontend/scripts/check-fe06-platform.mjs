#!/usr/bin/env node
/** 检查平台页面、路由、认证、locale 和角色矩阵契约。 */
/**
 * FE-06 smoke: platform pages, shared controls, role navigation and parity.
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { existsSync, readFileSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// Retired database resources must disappear from both configuration and record navigation.
import { groups, schemas } from '../src/views/platform/domainManagementSchemas.js'
// 复用 ../src/views/platform/recordQuerySchemas.js 的正式接口，避免在本模块复制其实现
import { recordResources } from '../src/views/platform/recordQuerySchemas.js'
// 复用 ../src/router/navigation.js 的正式接口，避免在本模块复制其实现
import {
  applicationRoutes,
  canAccessNavigation,
  firstAccessibleNavigation,
  menuPermissionKey
} from '../src/router/navigation.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 初始化或更新当前状态，供后续渲染和交互使用。
const applicationRoot = resolve(frontendRoot, '..')
/** 读取平台 smoke 检查所需的前端源码文件。 */
const read = (path) => readFileSync(resolve(frontendRoot, path), 'utf-8')

// Retained platform pages remain usable while the two unused resource entries are removed.
assert(!groups.flatMap(group => group.resources).some(resource => resource.value === 'system-configs'))
// 通过 assert 完成 check-fe06-platform 此阶段的边界操作
assert(!Object.hasOwn(schemas, 'system-configs'))
// 通过 assert 完成 check-fe06-platform 此阶段的边界操作
assert(!recordResources.some(resource => resource.value === 'agent-identities'))
// 通过 assert 完成 check-fe06-platform 此阶段的边界操作
assert(recordResources.some(resource => resource.value === 'employee-oauth-identities'))

// 初始化或更新当前状态，供后续渲染和交互使用。
const baseline = [
  ['/dashboard', 'AccountingOverview', 'replace'],
  ['/usage', 'UsageExplorer', 'replace'],
  ['/operation-history', 'OperationHistory', 'retain'],
  ['/audit-logs', 'AuditLogs', 'retain'],
  ['/records', 'RecordQuery', 'retain'],
  ['/my-keys', 'MyAccessKeys', 'replace'],
  ['/supply', 'SupplyManagement', 'replace'],
  ['/quota-governance', 'QuotaGovernance', 'replace'],
  ['/organization', 'OrganizationManagement', 'replace'],
  ['/reconciliation', 'ReconciliationAlerts', 'replace'],
  ['/alert-settings', 'AlertManagement', 'retain'],
  ['/approvals', 'ApprovalManagement', 'retain'],
  ['/users', 'UserManagement', 'retain'],
  ['/user-rate-limits', 'UserRateLimitManagement', 'retain'],
  ['/roles', 'Roles', 'retain'],
  ['/ip-whitelist', 'IpWhitelist', 'retain'],
  ['/system-management', 'DomainManagement', 'retain']
]

// 初始化或更新当前状态，供后续渲染和交互使用。
const byPath = new Map(applicationRoutes.map(item => [item.path, item]))
// 初始化或更新当前状态，供后续渲染和交互使用。
const parity = JSON.parse(readFileSync(resolve(applicationRoot, 'test/fixtures/quota_eq/surface_contract.json'), 'utf-8')).navigation_parity
// 遍历当前集合，逐项更新页面状态或输出。
for (const [path, name, decision] of baseline) {
  // 核对 byPath、get、path、name 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.equal(byPath.get(path)?.name, name, `${path} must retain its baseline component`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const row = parity.find(item => item.path === path)
  // 核对 row 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(row, `${path} must have parity evidence`)
  // 核对 row 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.equal(row.action, decision, `${path} must remain ${decision}`)
  // 核对 row 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.notEqual(row.action, 'delete', `${path} must not be deleted`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const platformPages = new Map([
  ['/operation-history', 'src/views/platform/OperationHistory.vue'],
  ['/audit-logs', 'src/views/platform/AuditLogs.vue'],
  ['/records', 'src/views/platform/RecordQuery.vue'],
  ['/alert-settings', 'src/views/alerting/AlertManagement.vue'],
  ['/approvals', 'src/views/platform/ApprovalManagement.vue'],
  ['/users', 'src/views/platform/UserManagement.vue'],
  ['/user-rate-limits', 'src/views/platform/UserRateLimitManagement.vue'],
  ['/roles', 'src/views/platform/Roles.vue'],
  ['/ip-whitelist', 'src/views/platform/IpWhitelist.vue'],
  ['/system-management', 'src/views/platform/DomainManagement.vue']
])
// 遍历当前集合，逐项更新页面状态或输出。
for (const [path, component] of platformPages) {
  // 核对 existsSync、resolve、frontendRoot、component 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(existsSync(resolve(frontendRoot, component)), `${path} component must exist`)
  // 核对 read、component、includes 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(read(component).includes('<template>'), `${path} component must render a page`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const operationHistory = read('src/views/platform/OperationHistory.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['/operation-history', '/diff', 'LazyRemoteSelect', 'FilterActions', 'AppPagination']) {
  // 核对 operationHistory、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(operationHistory.includes(token), `OperationHistory must retain ${token}`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const auditLogs = read('src/views/platform/AuditLogs.vue')
// Blob configuration now lives in the shared authenticated transport.
assert.ok(read('src/utils/download.js').includes("responseType: 'blob'"))
// 核对 auditLogs、includes 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.ok(auditLogs.includes('useDownload'))
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  '/audit/logs', '/audit-logs/export', 'downloadBlob', 'LazyRemoteSelect',
  'FilterActions', 'AppPagination', 'filterResourceType', 'filterPrivileged', 'filterEnterprise'
]) assert.ok(auditLogs.includes(token), `AuditLogs must retain ${token}`)
// 核对 auditLogs 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.doesNotMatch(auditLogs, /window\.open\(`\/api\/v1\/audit-logs\/export/,
  'audit export must use the authenticated HTTP client')

// 初始化或更新当前状态，供后续渲染和交互使用。
const recordQuery = read('src/views/platform/RecordQuery.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['recordResources', 'management.list', 'LazyRemoteSelect', 'FilterActions', 'AppPagination']) {
  // 核对 recordQuery、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(recordQuery.includes(token), `RecordQuery must retain ${token}`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const alertManagement = read('src/views/alerting/AlertManagement.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['enterpriseAlerts.scenarios', 'enterpriseAlerts.policies',
  'recipientCandidates', 'notification-channels', 'email_configured', 'evaluation_status']) {
  // 核对 alertManagement、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(alertManagement.includes(token), `AlertManagement must support ${token}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const domainSchemas = read('src/views/platform/domainManagementSchemas.js')
// 核对 domainSchemas 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.doesNotMatch(domainSchemas, /alert-rules/, 'removed generic alert rules must not remain')
// 核对 domainSchemas 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.doesNotMatch(domainSchemas, /['"]quota_pool['"]/, 'deleted quota_pool scope must not remain')
// 核对 domainSchemas 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.doesNotMatch(domainSchemas, /option\(['"]费用['"],\s*['"]cost['"]\)/,
  'ambiguous cost metric must be replaced by separated QUOTA-EQ and actual-cost metrics')

// 初始化或更新当前状态，供后续渲染和交互使用。
const approval = read('src/views/platform/ApprovalManagement.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  '/approval/templates', '/approval/requests', '/approval/tasks/pending',
  '/approval/workflows/status', 'LazyRemoteSelect', 'FilterActions', 'canManage'
]) assert.ok(approval.includes(token), `ApprovalManagement must retain ${token}`)

// 初始化或更新当前状态，供后续渲染和交互使用。
const users = read('src/views/platform/UserManagement.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['/users', 'UserDialog', 'LazyRemoteSelect', 'FilterActions', 'AppPagination']) {
  // 核对 users、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(users.includes(token), `UserManagement must retain ${token}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const limits = read('src/views/platform/UserRateLimitManagement.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['/limits', '/users/limits/batch', 'LazyRemoteSelect', 'FilterActions', 'AppPagination']) {
  // 核对 limits、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(limits.includes(token), `UserRateLimitManagement must retain ${token}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const roles = read('src/views/platform/Roles.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['/roles/permissions', 'menuPermissionGroups', 'menuPermissionKey', 'RoleDialog', 'AppPagination']) {
  // 核对 roles、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(roles.includes(token), `Roles must retain ${token}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const whitelist = read('src/views/platform/IpWhitelist.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['/ip-whitelist', 'LazyRemoteSelect', 'FilterActions', 'AppPagination']) {
  // 核对 whitelist、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(whitelist.includes(token), `IpWhitelist must retain ${token}`)
}
// 核对 whitelist 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.match(whitelist, /enterprises\.value\s*=\s*.*enterpriseName/s,
  'IpWhitelist create form must seed the selected enterprise name instead of rendering its ID')
// 初始化或更新当前状态，供后续渲染和交互使用。
const domain = read('src/views/platform/DomainManagement.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['management.list', 'management.create', 'management.update', 'management.remove', 'LazyRemoteSelect']) {
  // 核对 domain、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(domain.includes(token), `DomainManagement must retain ${token}`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const rolePlatformPaths = {
  admin: [...platformPages.keys()],
  enterprise_owner: [...platformPages.keys()],
  department_admin: ['/operation-history', '/audit-logs', '/approvals', '/users', '/user-rate-limits', '/roles'],
  project_manager: ['/operation-history', '/audit-logs', '/approvals'],
  finance_admin: ['/approvals'],
  operations_admin: ['/approvals'],
  employee: ['/approvals']
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const [role, expected] of Object.entries(rolePlatformPaths)) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const user = { role, custom_role_id: null, custom_permissions: [] }
  // 核对 firstAccessibleNavigation、user、path 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.equal(firstAccessibleNavigation(user)?.path, '/dashboard', `${role} first page must be /dashboard`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const actual = [...platformPages.keys()].filter(path => canAccessNavigation(byPath.get(path), user))
  // 核对 actual 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.deepEqual(actual, expected, `${role} platform menu/403 matrix drifted`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const path of ['/users', '/user-rate-limits', '/roles']) {
  // 核对 canAccessNavigation、byPath、get、path、role 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.equal(canAccessNavigation(byPath.get(path), { role: 'project_manager' }), false,
    `${path} must not be exposed when its APIs reject project_manager`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const restrictedOwner = {
  role: 'enterprise_owner',
  custom_role_id: 99,
  custom_permissions: [menuPermissionKey('ApprovalManagement')]
}
// 核对 canAccessNavigation、byPath、get、restrictedOwner 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.equal(canAccessNavigation(byPath.get('/dashboard'), restrictedOwner), false)
// 核对 firstAccessibleNavigation、restrictedOwner、path 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.equal(firstAccessibleNavigation(restrictedOwner)?.path, '/approvals',
  '403 fallback must choose the first custom-role page')
// 核对 firstAccessibleNavigation、role、custom_role_id、custom_permissions、path 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.equal(firstAccessibleNavigation({ role: 'employee', custom_role_id: 99, custom_permissions: [] })?.path, '/my-keys',
  'employee self-service must survive a restrictive custom role')
// 核对 canAccessNavigation、byPath、get、role、custom_role_id 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.equal(canAccessNavigation(byPath.get('/dashboard'), {
  role: 'admin', custom_role_id: 99, custom_permissions: []
}), true, 'admin must not be restricted by a custom role')

// 初始化或更新当前状态，供后续渲染和交互使用。
const router = read('src/router/index.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const request = read('src/utils/request.js')
// 继续核对真实导航回退与请求拦截器的权限处理边界。
assert.match(router, /firstAccessibleNavigation\(user\)/)
// 核对 request 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.match(request, /if \(status === 401\)[\s\S]+else if \(status === 423/,
  '403 must not clear authentication or trigger the 401 refresh path')

// 初始化或更新当前状态，供后续渲染和交互使用。
const login = read('src/views/core/Login.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = read('src/stores/auth.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const changePassword = read('src/components/ChangePasswordDialog.vue')
// 遍历当前集合，逐项更新页面状态或输出。
assert.ok(request.includes('/auth/refresh') && authStore.includes('request.refreshSession()'))
for (const token of ['/auth/login', '/auth/logout']) {
  // 核对 authStore、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(authStore.includes(token), `authentication must retain ${token}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['discoverSsoProviders', 'startSsoLogin', 'exchangeSsoTicket', 'firstAccessibleNavigation']) {
  // 登录页通过 API 模块调用匿名认证入口，不再直接组装请求路径。
  assert.ok(login.includes(token), `Login must retain ${token}`)
}
// API 提取不能意外删除任何 SSO 协议入口。
const authApi = read('src/api/auth.js')
// 逐项处理 ，限定本轮处理的输入范围
for (const path of ['/auth/sso/providers', '/login/start', '/auth/sso/session/']) assert.ok(authApi.includes(path))
// 核对 changePassword 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.match(changePassword, /changePassword[\s\S]+authStore\.logout\(\)[\s\S]+router\.push\('\/login'\)/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const languageSwitcher = read('src/components/LanguageSwitcher.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const languageSync = read('src/utils/language.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const useI18n = read('src/composables/useI18n.js')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ["'zh-CN'", "'en'", 'switchLanguage']) assert.ok(languageSwitcher.includes(token))
// 核对 languageSync 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.match(languageSync, /request\.get\('\/user\/language'/)
// 核对 useI18n 满足 check-fe06-platform 的回归契约，失败即停止验收
assert.match(useI18n, /request\.put\('\/user\/language'/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const pagination = read('src/components/common/AppPagination.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['v-model:current-page', 'v-model:page-size', 'size-change', 'current-change', "emit('change')"]) {
  // 核对 pagination、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(pagination.includes(token), `AppPagination must retain ${token}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const remoteSelect = read('src/components/LazyRemoteSelect.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['selectedOptions', 'keyword: keyword.value', 'page: page.value', 'pageSize: props.pageSize',
  'handlePopupScroll', 'mergeOptions(props.selectedOptions)']) {
  // 核对 remoteSelect、includes、token 满足 check-fe06-platform 的回归契约，失败即停止验收
  assert.ok(remoteSelect.includes(token), `LazyRemoteSelect must retain ${token}`)
}

// 通过 console.log 输出此处的诊断或检查结果
console.log('FE-06 platform smoke passed: 17 baseline routes, 10 platform pages, auth/i18n/shared controls and seven-role 403 matrix.')

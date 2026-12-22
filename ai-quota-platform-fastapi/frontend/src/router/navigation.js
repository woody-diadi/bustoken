/**
 * Single source of truth for authenticated application navigation.
 *
 * Vue Router, the sidebar, and role management all consume this definition.
 * Adding a page here therefore registers its route, menu entry, and menu
 * permission without updating a separate role-permission list.
 */

// 执行当前页面逻辑，保持状态变化可追踪。
export const managerRoles = ['admin', 'enterprise_owner', 'department_admin', 'project_manager']
// 执行当前页面逻辑，保持状态变化可追踪。
export const administratorRoles = ['admin', 'enterprise_owner']
// User/role management APIs explicitly reject project_manager. Keep these
// routes aligned with the backend authorization matrix so menus never lead to
// a guaranteed 403 page.
export const userManagerRoles = ['admin', 'enterprise_owner', 'department_admin']
// 执行当前页面逻辑，保持状态变化可追踪。
export const governanceRoles = [...managerRoles, 'finance_admin']
// 执行当前页面逻辑，保持状态变化可追踪。
export const supplyReadRoles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']
// 执行当前页面逻辑，保持状态变化可追踪。
export const routingRoles = ['admin', 'enterprise_owner', 'finance_admin']
// 执行当前页面逻辑，保持状态变化可追踪。
export const employeeRoles = ['employee']
// QUOTA-EQ 价目表：查看走 rate_catalog:view（企业主/财务/运营/部门管理均可看），
// 起草与发布仍限企业主（admin 代管所选企业）。
export const catalogReadRoles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']
// 成本管理：admin/enterprise_owner/finance_admin 可写，operations_admin 仅录入 draft（14.6/15.9）
export const costManagerRoles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin']
// 对账只允许后端成本读取角色，部门主和项目经理不显示入口且不能直达路由。
export const reconciliationRoles = [...costManagerRoles]
// 执行当前页面逻辑，保持状态变化可追踪。
export const slaReadRoles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']

// 执行当前页面逻辑，保持状态变化可追踪。
export const navigationGroups = [
  {
    key: 'operations',
    label: 'menu.groups.operations',
    items: [
      { path: '/dashboard', name: 'AccountingOverview', label: 'menu.resourceOverview', title: '资源总览', icon: 'DataAnalysis', component: () => import('../views/accounting/AccountingOverview.vue') },
      { path: '/usage', name: 'UsageExplorer', label: 'menu.usageDetails', title: '用量明细', icon: 'Cpu', component: () => import('../views/analytics/UsageExplorer.vue') },
      { path: '/sla-operations', name: 'SlaOperations', label: 'menu.slaOperations', title: 'SLA 运维', icon: 'TrendCharts', roles: slaReadRoles, component: () => import('../views/analytics/SlaOperations.vue') },
      { path: '/content-safety', name: 'ContentSafetyOperations', label: 'menu.contentSafety', title: '内容安全', icon: 'Lock', roles: administratorRoles, component: () => import('../views/platform/ContentSafetyOperations.vue') },
      { path: '/request-audit', name: 'RequestAudit', label: 'menu.requestAudit', title: '请求审计', icon: 'List', roles: administratorRoles, component: () => import('../views/platform/RequestAudit.vue') },
      { path: '/operation-history', name: 'OperationHistory', label: 'menu.operationHistory', title: '操作历史', icon: 'List', roles: managerRoles, component: () => import('../views/platform/OperationHistory.vue') },
      { path: '/audit-logs', name: 'AuditLogs', label: 'menu.auditLogs', title: '审计日志', icon: 'List', roles: managerRoles, component: () => import('../views/platform/AuditLogs.vue') },
      { path: '/records', name: 'RecordQuery', label: 'menu.runtimeRecords', title: '运行记录', icon: 'List', roles: administratorRoles, component: () => import('../views/platform/RecordQuery.vue') }
    ]
  },
  {
    key: 'supply',
    label: 'menu.groups.supply',
    items: [
      { path: '/my-keys', name: 'MyAccessKeys', label: 'menu.myAccessKeys', title: '我的 Key', icon: 'Key', roles: employeeRoles, alwaysAccessible: true, component: () => import('../views/governance/QuotaGovernance.vue') },
      { path: '/model-provider-center', name: 'ModelProviderCenter', label: 'menu.modelProviderCenter', titleKey: 'workspace.center', icon: 'Cpu', roles: supplyReadRoles, component: () => import('../views/supply/ModelProviderCenter.vue') },
      { path: '/provider-configuration', name: 'ProviderWorkspace', label: 'menu.providerWorkspace', titleKey: 'workspace.title', icon: 'Connection', hidden: true, permissionParent: 'ModelProviderCenter', roles: supplyReadRoles, component: () => import('../views/supply/ProviderWorkspace.vue') },
      // 错误映射仅企业主可配置；平台管理员也不通过此入口代管。
      { path: '/provider-error-mappings', name: 'ProviderErrorMappings', label: 'menu.providerErrorMappings', titleKey: 'errorMapping.title', icon: 'Switch', roles: ['enterprise_owner'], component: () => import('../views/supply/ProviderErrorMappings.vue') },
      { path: '/supply', name: 'SupplyManagement', label: 'menu.supplyAccounts', title: '供给与账号池', icon: 'Connection', roles: supplyReadRoles, component: () => import('../views/supply/SupplyManagement.vue') },
      { path: '/supply/account-health', name: 'AccountHealthSettings', label: 'menu.accountHealth', titleKey: 'accountHealth.title', hidden: true, permissionParent: 'SupplyManagement', roles: supplyReadRoles, component: () => import('../views/supply/AccountHealthSettings.vue') },
      { path: '/subscription-products', name: 'SubscriptionProducts', label: 'menu.subscriptionProducts', titleKey: 'menu.subscriptionProducts', icon: 'Tickets', roles: supplyReadRoles, component: () => import('../views/supply/SubscriptionProducts.vue') },
      { path: '/routing', name: 'RoutingManagement', label: 'menu.routing', title: '智能路由', icon: 'Guide', roles: routingRoles, component: () => import('../views/supply/RoutingManagement.vue') },
      { path: '/quota-governance', name: 'QuotaGovernance', label: 'menu.quotaGovernance', title: '额度治理', icon: 'Coin', roles: governanceRoles, component: () => import('../views/governance/QuotaGovernance.vue') },
      { path: '/organization', name: 'OrganizationManagement', label: 'menu.organizationProjects', title: '组织与项目', icon: 'OfficeBuilding', roles: governanceRoles, component: () => import('../views/governance/OrganizationManagement.vue') }
    ]
  },
  {
    key: 'finance',
    label: 'menu.groups.finance',
    items: [
      { path: '/quota-eq-catalogs', name: 'QuotaEqCatalogManagement', label: 'menu.quotaEqCatalogs', titleKey: 'menu.quotaEqCatalogs', icon: 'List', roles: catalogReadRoles, component: () => import('../views/catalog/QuotaEqCatalogManagement.vue') },
      { path: '/cost-management', name: 'CostManagement', label: 'menu.costManagement', title: '成本管理', icon: 'Coin', roles: costManagerRoles, component: () => import('../views/costing/CostManagement.vue') },
      { path: '/quota-eq-valuation', name: 'QuotaEqValuation', label: 'menu.quotaEqValuation', titleKey: 'menu.quotaEqValuation', icon: 'Money', roles: ['admin'], component: () => import('../views/platform/QuotaEqValuation.vue') }
    ]
  },
  {
    key: 'alerts',
    label: 'menu.groups.alerts',
    items: [
      { path: '/reconciliation', name: 'ReconciliationAlerts', label: 'menu.alertReconciliation', title: '对账管理', icon: 'DocumentChecked', roles: reconciliationRoles, component: () => import('../views/alerting/ReconciliationAlerts.vue') },
      { path: '/alert-settings', name: 'AlertManagement', label: 'menu.alertSettings', title: '企业预警', icon: 'Bell', roles: administratorRoles, component: () => import('../views/alerting/AlertManagement.vue') },
      { path: '/approvals', name: 'ApprovalManagement', label: 'menu.approvals', title: '审批工作流', icon: 'Key', component: () => import('../views/platform/ApprovalManagement.vue') }
    ]
  },
  {
    key: 'platform',
    label: 'menu.groups.platform',
    items: [
      // 部署人数与许可恢复只向平台管理员开放，不受商业组件或超额状态限制。
      { path: '/licensing', name: 'LicensingManagement', label: 'menu.licensing', titleKey: 'licensing.title', icon: 'Key', roles: ['admin'], alwaysAccessible: true, component: () => import('../views/platform/LicensingManagement.vue') },
      { path: '/users', name: 'UserManagement', label: 'menu.users', title: '用户管理', icon: 'User', roles: userManagerRoles, component: () => import('../views/platform/UserManagement.vue') },
      { path: '/user-rate-limits', name: 'UserRateLimitManagement', label: 'menu.userRateLimits', title: '用户限流配置', icon: 'Odometer', roles: userManagerRoles, component: () => import('../views/platform/UserRateLimitManagement.vue') },
      { path: '/roles', name: 'Roles', label: 'menu.roleManagement', title: '角色管理', icon: 'Key', roles: userManagerRoles, component: () => import('../views/platform/Roles.vue') },
      { path: '/ip-whitelist', name: 'IpWhitelist', label: 'menu.ipWhitelist', title: 'IP 白名单', icon: 'Connection', roles: administratorRoles, component: () => import('../views/platform/IpWhitelist.vue') },
      { path: '/operation-reasons', name: 'OperationReasonManagement', label: 'menu.operationReasons', title: '操作原因字典', icon: 'Tickets', roles: administratorRoles, component: () => import('../views/platform/OperationReasonManagement.vue') },
      { path: '/enterprise-settings', name: 'EnterpriseSettings', label: 'menu.enterpriseSettings', titleKey: 'enterpriseSettings.title', icon: 'Setting', roles: administratorRoles, component: () => import('../views/platform/EnterpriseSettings.vue') },
      { path: '/system-management', name: 'DomainManagement', label: 'menu.systemConfig', title: '系统配置', icon: 'Tools', roles: administratorRoles, component: () => import('../views/platform/DomainManagement.vue') }
    ]
  }
]

// 执行当前页面逻辑，保持状态变化可追踪。
export const applicationRoutes = navigationGroups.flatMap(group => group.items)

// Presentation groups preserve every route name and permission key. Each group
// chooses its first permitted member, including a custom role with only one menu.
export const navigationClusters = [
  { key: 'diagnostics', label: 'simplification.diagnostics', names: ['SlaOperations', 'ContentSafetyOperations', 'RequestAudit', 'OperationHistory', 'AuditLogs', 'RecordQuery'] },
  { key: 'supplyHub', label: 'simplification.supplyHub', names: ['ModelProviderCenter', 'SupplyManagement', 'QuotaEqCatalogManagement', 'SubscriptionProducts'] },
  { key: 'people', label: 'simplification.people', names: ['UserManagement', 'UserRateLimitManagement'] }
]

// 导出接口：定义函数 navigationCluster，接收 name
export function navigationCluster(name) {
  // 将 navigationClusters、find、cluster、names、includes 交还调用方，结束本次处理路径
  return navigationClusters.find(cluster => cluster.names.includes(name === 'ProviderWorkspace' ? 'ModelProviderCenter' : name))
}

// 导出接口：定义函数 visibleNavigationGroups，接收 user
export function visibleNavigationGroups(user) {
  // 经 Set 准备 seen，供后续状态判断或输出复用
  const seen = new Set()
  // 将 navigationGroups、map、group、items、flatMap 交还调用方，结束本次处理路径
  return navigationGroups.map(group => ({ ...group, items: group.items.flatMap(item => {
    // 根据 item、hidden、canAccessNavigation、user 区分处理路径，只推进当前适用的逻辑
    if (item.hidden || !canAccessNavigation(item, user)) return []
    // 经 navigationCluster 准备 cluster，供后续状态判断或输出复用
    const cluster = navigationCluster(item.name)
    // 根据 cluster 区分处理路径，只推进当前适用的逻辑
    if (!cluster) return [item]
    // 根据 seen、has、cluster、key 区分处理路径，只推进当前适用的逻辑
    if (seen.has(cluster.key)) return []
    // 通过 seen.add 完成 navigation 此阶段的边界操作
    seen.add(cluster.key)
    // 将 item、label、cluster、key 交还调用方，结束本次处理路径
    return [{ ...item, label: cluster.label, cluster: cluster.key }]
  }) })).filter(group => group.items.length)
}

/** 将路由/菜单名称规范化为权限键中的稳定片段。 */
export function toPermissionSegment(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return value
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .replace(/[^A-Za-z0-9_]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .toLowerCase()
}

/** 根据路由对象或名称生成对应的菜单权限键。 */
export function menuPermissionKey(itemOrName) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const name = typeof itemOrName === 'string' ? itemOrName : (itemOrName.permissionParent || itemOrName.name)
  // 结束当前分支并向调用方传递结果或错误。
  return `menu.${toPermissionSegment(name)}`
}

/** 判断用户是否满足路由角色和自定义菜单权限要求。 */
export function canAccessNavigation(item, user) {
  // 根据当前状态选择对应的界面或交互分支。
  if (item.roles && !item.roles.includes(user?.role)) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (item.alwaysAccessible || (user?.role === 'employee' && item.name === 'ApprovalManagement')) return true
  // 根据当前状态选择对应的界面或交互分支。
  if (!user?.custom_role_id || user?.role === 'admin') return true
  // 结束当前分支并向调用方传递结果或错误。
  return (user.custom_permissions || []).includes(menuPermissionKey(item))
}

/**
 * Return the first route the authenticated user may open.
 *
 * Login, the router guard and 403 fallbacks must use the same decision so a
 * restricted custom role never flashes or lands on an inaccessible page.
 */
// 定义 firstAccessibleNavigation 的前端行为与交互边界。
export function firstAccessibleNavigation(user) {
  // 结束当前分支并向调用方传递结果或错误。
  return applicationRoutes.find(item => !item.hidden && canAccessNavigation(item, user)) || null
}

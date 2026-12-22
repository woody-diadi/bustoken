/** 检查会计页面的 typed facts、导出、脱敏和对账生命周期契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 执行真实导航鉴权，避免源码字符串检查继续保留已撤销的部门/项目对账入口。
import { applicationRoutes, canAccessNavigation, costManagerRoles, reconciliationRoles } from '../src/router/navigation.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectRoot = resolve(frontendRoot, '..')
/** 读取会计 smoke 检查所需的前端源码文件。 */
const read = (path) => readFileSync(resolve(frontendRoot, path), 'utf-8')

// 初始化或更新当前状态，供后续渲染和交互使用。
const overview = read('src/views/accounting/AccountingOverview.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const usage = read('src/views/analytics/UsageExplorer.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const reconciliation = read('src/views/alerting/ReconciliationAlerts.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountingApi = read('src/api/accounting.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const costingApi = read('src/api/costing.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const navigation = read('src/router/navigation.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const lineChart = read('src/components/dashboard/LineChart.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const openapi = JSON.parse(readFileSync(resolve(projectRoot, 'docs/openapi/quota_eq_backend_openapi.json'), 'utf-8'))

/** 沿 OpenAPI $ref 解析出实际 schema 节点。 */
const resolveSchema = (schema) => {
  // 遍历当前集合，逐项更新页面状态或输出。
  while (schema?.$ref) schema = openapi.components.schemas[schema.$ref.split('/').at(-1)]
  // 结束当前分支并向调用方传递结果或错误。
  return schema
}
/** 从指定 GET 路由响应中取得 data 节点的 schema。 */
const dataSchema = (path) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const response = openapi.paths[path].get.responses['200'].content['application/json'].schema
  // 结束当前分支并向调用方传递结果或错误。
  return resolveSchema(resolveSchema(response).properties.data)
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'governance_usage',
  'quota_utilization',
  'actual_cost?.by_base_currency',
  'recognized_base_cost',
  'statement_confirmed_base_cost',
  'pending_subscription_allocation_count',
  'subscription_idle_base_cost',
  'zero_quota_eq_unallocated_base_cost',
  'late_allocation_variance_base_cost',
  'reconciliation_adjustment_base_cost',
  "['requests', 'tokens', 'quota_eq'",
  'dashboardPreference'
]) assert.ok((overview + accountingApi).includes(token), `overview must retain ${token}`)

// 核对 overview 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.doesNotMatch(overview, /quota_eq_amount\s*[+]|[+]\s*.*(?:recognized|statement_confirmed)_base_cost/,
  'QUOTA-EQ and base-currency cost must never be added')
// 核对 overview 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.match(overview, /v-if="canViewActualCost"/)
// 核对 overview 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.match(overview, /actualCostGroups/)
// 核对 lineChart 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.match(lineChart, /v-if="!hasData"/)

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'usageExport',
  'request_id',
  'usage_quality',
  'AppPagination',
  'gatewayRequest',
  'requestDetail.value.request',
  'requestDetail.attempts',
  'requestDetail.usage_facts',
  'raw_usage_snapshot',
  'normalized_quantity_snapshot',
  // 账务详情只展示统一治理计费证据，不再依赖已删除的旧目录价格字段。
  'governance_pricing_snapshot',
  'cost_allocation_status',
  'reconciliation_status'
]) assert.ok((usage + accountingApi).includes(token), `usage explorer must retain ${token}`)
// 核对 usage 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.doesNotMatch(usage, /supply_type|budget_policy|rate_version_id|upstream_amount/,
  'removed accounting semantics must not return to UsageExplorer')
// 核对 usage 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.match(usage, /canViewActualCost\.value \? \[/)

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'reconciliationBatches',
  'reconciliationMatches',
  'applyCostAdjustments',
  'difference_type',
  'usage_cost_entry_id',
  'matched_tokens',
  'base_currency_difference',
  "hasCapability('cost:manage')",
  'AppPagination'
]) assert.ok((reconciliation + costingApi).includes(token), `reconciliation must cover ${token}`)
// 核对 reconciliation 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.doesNotMatch(reconciliation, /accounting\.(?:alerts|reconciliation)/,
  'reconciliation must use its owning domain client')

// 对账角色与后端成本读取角色完全一致，有权角色继续保留入口。
const reconciliationRoute = applicationRoutes.find(route => route.path === '/reconciliation')
// 核对 reconciliationRoute 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.ok(reconciliationRoute, 'reconciliation route must remain registered')
// 核对 reconciliationRoles 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.deepEqual(reconciliationRoles, costManagerRoles)
// 逐项处理 ，限定本轮处理的输入范围
for (const role of ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin']) {
  // 核对 costManagerRoles、includes、role 满足 check-fe05-accounting 的回归契约，失败即停止验收
  assert.ok(costManagerRoles.includes(role), `${role} must retain cost navigation`)
  // 核对 canAccessNavigation、reconciliationRoute、role 满足 check-fe05-accounting 的回归契约，失败即停止验收
  assert.equal(canAccessNavigation(reconciliationRoute, { role }), true, `${role} must retain reconciliation navigation`)
}
// 部门主、项目经理与员工均无后端对账读取权限，菜单和直达路由必须一起拒绝。
for (const role of ['department_admin', 'project_manager', 'employee']) {
  // 核对 canAccessNavigation、reconciliationRoute、role 满足 check-fe05-accounting 的回归契约，失败即停止验收
  assert.equal(canAccessNavigation(reconciliationRoute, { role }), false, `${role} must not access reconciliation navigation`)
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const overviewSchema = dataSchema('/api/v1/analytics/overview')
// 核对 every、field、overviewSchema、properties 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.ok(['actual_cost', 'actual_cost_redacted', 'governance_usage', 'quota_utilization']
  .every((field) => overviewSchema.properties[field]), 'overview response must be typed and separated')
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendSchema = dataSchema('/api/v1/analytics/trend')
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendItem = resolveSchema(trendSchema.properties.items.items)
// 核对 every、field、trendItem、properties 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.ok(['quota_eq_amount', 'actual_cost_by_base_currency'].every((field) => trendItem.properties[field]))
// 初始化或更新当前状态，供后续渲染和交互使用。
const usagePage = dataSchema('/api/v1/usage')
// 初始化或更新当前状态，供后续渲染和交互使用。
const usageItem = resolveSchema(usagePage.properties.items.items)
// 遍历当前集合，逐项更新页面状态或输出。
for (const field of ['raw_usage_snapshot', 'normalized_quantity_snapshot', 'cost_allocation_status']) {
  // 核对 usageItem、properties、field 满足 check-fe05-accounting 的回归契约，失败即停止验收
  assert.ok(usageItem.properties[field], `typed usage response missing ${field}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const matchPage = dataSchema('/api/v1/reconciliation/batches/{batch_id}/matches')
// 初始化或更新当前状态，供后续渲染和交互使用。
const matchItem = resolveSchema(matchPage.properties.items.items)
// 遍历当前集合，逐项更新页面状态或输出。
for (const field of ['difference_type', 'usage_cost_entry_id', 'matched_tokens', 'base_currency_difference']) {
  // 核对 matchItem、properties、field 满足 check-fe05-accounting 的回归契约，失败即停止验收
  assert.ok(matchItem.properties[field], `typed reconciliation response missing ${field}`)
}
// 核对 openapi、paths、get、responses、content 满足 check-fe05-accounting 的回归契约，失败即停止验收
assert.equal(openapi.paths['/api/v1/usage/export'].get.responses['200'].content['text/csv'].schema.type, 'string')

// 通过 console.log 输出此处的诊断或检查结果
console.log('FE-05 accounting smoke passed: separated units, typed facts, redaction, export, empty charts and reconciliation lifecycle.')

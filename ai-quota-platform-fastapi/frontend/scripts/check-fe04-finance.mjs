/** 检查财务页面、目录/成本 API、OpenAPI schema 和异步交互契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, nextTick, reactive, ref, watch } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { withoutComponentComments } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectRoot = resolve(frontendRoot, '..')
/** 读取财务页面 smoke 检查所需的前端源码文件。 */
const read = (path) => readFileSync(resolve(frontendRoot, path), 'utf-8')

// 初始化或更新当前状态，供后续渲染和交互使用。
const catalog = read('src/views/catalog/QuotaEqCatalogManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
// 计费门禁改为检查统一工作区，旧目录面板已移除。
const enterpriseCatalogPanel = read('src/components/catalog/PaygBillingWorkspace.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const cost = read('src/views/costing/CostManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const reconciliation = read('src/views/alerting/ReconciliationAlerts.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const ratesApi = read('src/api/rates.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const costingApi = read('src/api/costing.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const lookupsApi = read('src/api/lookups.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const navigation = read('src/router/navigation.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const router = read('src/router/index.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const adminLayout = read('src/layouts/AdminLayout.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zhRuntime = JSON.parse(read('src/locales/zh-CN/runtime.json'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const enRuntime = JSON.parse(read('src/locales/en/runtime.json'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const catalogSurface = catalog + enterpriseCatalogPanel + ratesApi + JSON.stringify(zhRuntime.quotaEqCatalog)
// 初始化或更新当前状态，供后续渲染和交互使用。
const costSurface = cost + costingApi + JSON.stringify(zhRuntime.costManagement)
// 初始化或更新当前状态，供后续渲染和交互使用。
const openapi = JSON.parse(readFileSync(resolve(projectRoot, 'docs/openapi/quota_eq_backend_openapi.json'), 'utf-8'))
/** 将嵌套 locale 对象展平为可比较的点号路径集合。 */
const localeKeyPaths = (value, prefix = '') => Object.entries(value || {}).flatMap(([key, child]) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const path = prefix ? `${prefix}.${key}` : key
  // 结束当前分支并向调用方传递结果或错误。
  return child && typeof child === 'object' && !Array.isArray(child)
    ? [path, ...localeKeyPaths(child, path)]
    : [path]
})

// 核对 catalog、enterpriseCatalogPanel、cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(catalog + enterpriseCatalogPanel + cost, /quotaEqCatalog\.placeholder|costManagement\.placeholder|将在 FE-04/, 'FE-04 placeholders must be removed')
// 核对 costingApi、cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(costingApi + cost, /request\.(?:get|post)\([^\n]*subscription-cost-segments/, 'D-03 forbids subscription cost segment API calls')
// 核对 catalog、enterpriseCatalogPanel、cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(catalog + enterpriseCatalogPanel + cost, /parseFloat|Number\([^)]*(amount|rate|cost|ratio)/, 'financial Decimal values must not use binary float')
// 核对 catalog、enterpriseCatalogPanel、cost、map、source 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch([catalog, enterpriseCatalogPanel, cost].map((source, index) => withoutComponentComments(source, `finance-${index}.vue`)).join(''), /[\u4e00-\u9fff]/,
  'FE-04 page copy must come from locale resources instead of hard-coded Chinese')
// 核对 localeKeyPaths、zhRuntime、quotaEqCatalog、sort 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.deepEqual(localeKeyPaths(zhRuntime.quotaEqCatalog).sort(), localeKeyPaths(enRuntime.quotaEqCatalog).sort(),
  'catalog locale key paths must stay aligned')
// 核对 localeKeyPaths、zhRuntime、costManagement、sort 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.deepEqual(localeKeyPaths(zhRuntime.costManagement).sort(), localeKeyPaths(enRuntime.costManagement).sort(),
  'cost locale key paths must stay aligned')
// 核对 localeKeyPaths、zhRuntime、reconciliationRuntime、sort 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.deepEqual(localeKeyPaths(zhRuntime.reconciliationRuntime).sort(), localeKeyPaths(enRuntime.reconciliationRuntime).sort(),
  'reconciliation locale key paths must stay aligned')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['type="datetimerange"', 'createDateTimeRangeDefaultTime', 'start_at', 'end_at']) {
  // 核对 reconciliation、includes、token 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.ok(reconciliation.includes(token), `reconciliation time filter must reuse ${token}`)
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'modelCollections', 'createModelCollection', 'updateModelCollection', 'source_binding_ids', 'route_targets',
  // 原价导入属于财务配置契约，公共模型/画像入口仍须保留。
  'rateCatalogs', 'catalogRates', 'importCatalogPrices'
]) assert.match(catalogSurface, new RegExp(token), `catalog surface must cover ${token}`)

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'costVersions',
  'allCostVersions',
  'costVersionRateLines',
  'fxRateVersions',
  'subscriptionBillingCycles',
  'subscriptionCostPeriods',
  'closeSubscriptionBillingCycle',
  'retrySubscriptionBillingCycle',
  'approveFinancialBudgetPeriod',
  'closeFinancialBudgetPeriod',
  'usageCostEntries',
  'providerStatementItems',
  'reconciliationBatches',
  'controlTotalMatches',
  'decimalAdd'
]) assert.match(costSurface, new RegExp(token), `cost surface must cover ${token}`)

// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(cost, /name="credits"/, 'the retired CREDITS tab must stay absent')
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'creditProducts',
  'creditLots',
  'creditConsumption',
  'creditAllocations',
  'creditsPerQuotaEq',
  'FIFO'
]) assert.doesNotMatch(costSurface, new RegExp(token), `S5 must remove ${token}`)

// 核对 cost、match 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(cost.match(/function controlTotalMatches[^\n]+/)?.[0] || '', /row\.status\s*!==/,
  'non-closed cycles must not be reported as balanced')
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /function controlTotalTagType\([^)]*\)[^\n]+row\.status\s*!==\s*'closed'[^\n]+warning/,
  'in-progress control totals must use a neutral warning state')
// 账号成本版本默认按当前企业查询全部账号，选择账号时才附加可选筛选条件。
assert.match(cost, /<el-table-column prop="provider_account_id"[^>]+columns\.account/,
  'cost versions must identify the provider account in the all-account result')
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /costing\.allCostVersions\(params\)/,
  'cost versions must use the enterprise-wide list endpoint')
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /account_id: selectedAccountId\.value/,
  'selected account must remain an optional cost version filter')
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /Promise\.all\(\[loadOverview\(\),[\s\S]*loadLedger\(\)\]\); await loadCostVersions\(\)/,
  'enterprise initialization must load all account cost versions by default')
// 遍历当前集合，逐项更新页面状态或输出。
for (const page of ['costRates']) {
  // 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.match(cost, new RegExp(`pages\\.${page}\\.page`), `${page} must be server paginated`)
}
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(cost, /page:\s*1,\s*per_page:\s*(?:100|200)/,
  'cost management must not truncate large lists to a fixed first page')
// 核对 lookupsApi 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(lookupsApi, /per_page:\s*1000/,
  'management lookups must use server pagination instead of one-shot loading')
// 遍历当前集合，逐项更新页面状态或输出。
for (const binding of [
  // 手工原价使用远程规范模型选择，禁止以裸数据库 ID 输入替代。
  'priceForm.modelId',
  'selectedAccountId',
  'budgetForm.department_id',
  'budgetForm.project_id'
]) {
  // 核对 catalogSurface、cost 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.match(catalogSurface + cost, new RegExp(`LazyRemoteSelect[^>]+v-model="${binding.replaceAll('.', '\\.')}`),
    `${binding} must use LazyRemoteSelect`)
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  /auth\.hasCapability\('rate_catalog:draft'\)/,
  /auth\.hasCapability\('rate_catalog:publish'\)/,
  /auth\.isAdmin/,
  /LazyRemoteSelect/
]) assert.match(catalog, token, `enterprise catalog parent must include ${token}`)
// 核对 catalogSurface 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(catalogSurface, new RegExp(['central', 'pricing'].join('_')), 'legacy central pricing authorization must be removed')
// 核对 catalogSurface 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(catalogSurface, /global catalog/i, 'catalog UI must not claim a global catalog')
// 核对 catalog 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(catalog, /v-if="!metadataOnly\s*&&\s*Number\.isInteger\(enterpriseId\)\s*&&\s*enterpriseId\s*>\s*0"/,
  'admin must not mount the catalog panel until a positive enterprise is selected')
// 核对 navigation 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(navigation, /name:\s*'QuotaEqCatalogManagement'[\s\S]*titleKey:\s*'menu\.quotaEqCatalogs'/,
  'catalog route title must use the localized enterprise menu key')
// 核对 router 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(router, /to\.meta\.titleKey\s*\?\s*i18n\.global\.t\(to\.meta\.titleKey\)/,
  'document title must resolve localized navigation metadata')
// 核对 adminLayout 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(adminLayout, /route\.meta\.titleKey\s*\?\s*t\(route\.meta\.titleKey\)/,
  'layout title must resolve localized navigation metadata')
// 核对 catalog、match 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(catalog.match(/async function loadPlatformMetadata[^\n]+/)?.[0] || '', /rateCatalogs|catalogRates/,
  'enterprise selection must be the only path that mounts catalog API callers')
// 核对 enterpriseCatalogPanel 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(enterpriseCatalogPanel, /flush:\s*'sync'/,
  'catalog tenant reset must run in the enterprise change call stack')
// Original-price editor replaces the removed conversion and scalar-time-price forms.
for (const token of ['contextEpoch', 'onBeforeUnmount', 'importCatalogPrices', 'PricingRuleEditor', 'ruleDirty']) {
  // 核对 enterpriseCatalogPanel、includes、token 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.ok(enterpriseCatalogPanel.includes(token), `billing workspace must retain ${token}`)
}
// 核对 read 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(read('src/components/catalog/PricingRuleEditor.vue'), /PaygScheduleEditor/, 'shared rule editor must retain calendar editing')
/** 定位指定名称的目录 API 包装器并核对其作用域参数。 */
function catalogMethod(name) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const start = ratesApi.indexOf(`  ${name}:`)
  // 核对 start 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.notEqual(start, -1, `catalog API wrapper is missing ${name}`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const remainder = ratesApi.slice(start + 1)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const next = remainder.search(/\n  (?:(?:[A-Za-z]\w*):|\/\*\*)/)
  // 结束当前分支并向调用方传递结果或错误。
  return ratesApi.slice(start, next === -1 ? ratesApi.length : start + 1 + next)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const [name, token] of [
  ['rateCatalogs', /params:\s*\{\s*\.\.\.params,\s*enterprise_id:\s*enterpriseId\s*\}/],
  ['createRateCatalog', /\.\.\.body,\s*enterprise_id:\s*enterpriseId/],
  // 导入请求必须显式携带当前企业，调用方传入体不能覆盖租户上下文。
  ['importCatalogPrices', /\.\.\.body,\s*enterprise_id:\s*enterpriseId/],
  ['catalogRates', /params:\s*\{\s*\.\.\.params,\s*enterprise_id:\s*enterpriseId\s*\}/],
  ['publishRateCatalog', /params:\s*\{\s*enterprise_id:\s*enterpriseId\s*\}/],
  ['retireRateCatalog', /params:\s*\{\s*enterprise_id:\s*enterpriseId\s*\}/]
]) assert.match(catalogMethod(name), token, `catalog API wrapper must scope ${name}`)

// 核对 catalog 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(catalog, /const canRead\s*=\s*computed\(\(\)\s*=>\s*auth\.hasCapability\('rate_catalog:view'\)\)/)
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /\['admin',\s*'enterprise_owner',\s*'finance_admin',\s*'operations_admin'\]/)
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of ['department_admin', 'project_manager', 'employee']) {
  // 核对 cost、match 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.doesNotMatch(cost.match(/const canRead[^\n]+/)?.[0] || '', new RegExp(role), `${role} must not enter cost management`)
}
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /const canPublish\s*=\s*computed\(\(\)\s*=>\s*auth\.hasCapability\('cost:manage'\)\)/)
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.match(cost, /const isDraftOnly\s*=\s*computed/)
// 核对 cost 满足 check-fe04-finance 的回归契约，失败即停止验收
assert.doesNotMatch(cost, /name="credits"/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const catalogRoles = navigation.match(/catalogReadRoles\s*=\s*\[([^\]]+)\]/)?.[1] || ''
// 初始化或更新当前状态，供后续渲染和交互使用。
const costRoles = navigation.match(/costManagerRoles\s*=\s*\[([^\]]+)\]/)?.[1] || ''
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of ['department_admin', 'project_manager', 'employee']) {
  // 核对 costRoles 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.doesNotMatch(costRoles, new RegExp(role))
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']) {
  // 核对 catalogRoles 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.match(catalogRoles, new RegExp(`'${role}'`), `${role} must be able to view catalogs`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of ['project_manager', 'employee']) {
  // 核对 catalogRoles 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.doesNotMatch(catalogRoles, new RegExp(role))
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const requiredOperations = [
  ['get', '/api/v1/cost-versions'],
  ['get', '/api/v1/model-collections/{collection_id}'],
  ['get', '/api/v1/quota-eq-rate-catalogs/{catalog_id}/rates'],
  ['get', '/api/v1/provider-accounts/{account_id}/cost-versions/{version_id}/rate-lines'],
  ['post', '/api/v1/financial-budget-periods/{budget_id}/approve'],
  ['post', '/api/v1/financial-budget-periods/{budget_id}/close']
]
// 遍历当前集合，逐项更新页面状态或输出。
for (const [method, path] of requiredOperations) assert.ok(openapi.paths[path]?.[method], `${method.toUpperCase()} ${path} missing`)

// 遍历当前集合，逐项更新页面状态或输出。
for (const path of [
  '/api/v1/model-collections',
  // 冻结 OpenAPI 必须包含实际原价导入路由，防止前后端接口脱节。
  '/api/v1/quota-eq-rate-catalogs/import',
  '/api/v1/provider-accounts/{account_id}/cost-versions',
  '/api/v1/enterprise-fx-rate-versions',
  '/api/v1/financial-budget-periods'
]) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const schema = openapi.paths[path].post.requestBody.content['application/json'].schema
  // 核对 schema、$ref 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.ok(schema.$ref, `${path} must reference an explicit request schema`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const name = schema.$ref.split('/').at(-1)
  // 核对 Object、keys、openapi、components、schemas 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.ok(Object.keys(openapi.components.schemas[name].properties || {}).length, `${name} must declare fields`)
  // 核对 openapi、components、schemas、name、additionalProperties 满足 check-fe04-finance 的回归契约，失败即停止验收
  assert.equal(openapi.components.schemas[name].additionalProperties, false, `${name} must forbid guessed fields`)
}

// 通过 console.log 输出此处的诊断或检查结果
console.log('FE-04 finance smoke passed: contracts, role matrix, original-price entry and independent cost controls.')

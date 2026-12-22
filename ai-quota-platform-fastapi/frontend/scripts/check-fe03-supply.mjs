/** 检查供应管理页面及其 API、locale 和权限契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 保留生产额度预览仍调用的窗口、占用率和分组检查。
import {
  groupAccountsByProvider,
  meterTone,
  selectPreviewWindows,
  utilizationPercent
} from '../src/utils/quotaPreview.js'
import { reportedQuotaFields, reportedText } from '../src/utils/quotaFields.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
/** 读取供应侧 smoke 检查所需的前端源码文件。 */
const read = (path) => readFileSync(resolve(frontendRoot, path), 'utf-8')

// 初始化或更新当前状态，供后续渲染和交互使用。
const page = read('src/views/supply/SupplyManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const quotaMeters = read('src/components/supply/AccountQuotaMeters.vue')
// Validate separated enterprise management and raw quota details.
const manager = read('src/components/supply/QuotaSourceManager.vue')
// 经 read 准备 editor，供后续回归核对使用
const editor = read('src/components/supply/QuotaSourceEditor.vue')
// 经 read 准备 drawer，供后续回归核对使用
const drawer = read('src/components/supply/AccountQuotaDrawer.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = read('src/api/supply.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const navigation = read('src/router/navigation.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = read('src/stores/auth.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerSave = page.slice(page.indexOf('async function saveProvider'), page.indexOf('async function toggleProvider'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountSave = page.slice(page.indexOf('async function saveAccount'), page.indexOf('async function toggleAccount'))

// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(page, /\bsupply_type\b/, 'FE-03 must use availability_mode only')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(page, /accountQuota|accounting\./, 'FE-03 must not use deleted aggregate endpoints')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /<el-select v-model="providerForm\.provider_type"[^>]*>/, 'provider type must be a select')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(page, /<el-input v-model="providerForm\.provider_type"/, 'provider type must not be free text')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /:loading="savingProvider" :disabled="savingProvider"/, 'provider save must prevent duplicate submissions')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /if \(savingProvider\.value\) return/, 'provider save must guard in-flight requests')
// 核对 providerSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(providerSave, /try \{/, 'provider save must handle request failures')
// 核对 providerSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(providerSave, /catch \{/, 'provider save must absorb handled request errors')
// 核对 providerSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(providerSave, /finally \{[\s\S]*savingProvider\.value = false/, 'provider save must release its in-flight guard')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /<el-select v-model="costForm\.settlement_currency"[^>]*allow-create/, 'settlement currency must be a searchable select')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(page, /<el-input v-model="costForm\.settlement_currency"/, 'settlement currency must not be a plain input')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /:selected-options="accountProviderSelectedOptions"/, 'edit account must backfill provider options')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /apiKeyKeepHint/, 'edit account must explain how to keep the existing API key')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /ref="accountFormRef"[^>]*:rules="accountRules"/, 'provider account form must enable field validation')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /prop="api_key"/, 'provider account API key must expose an inline validation target')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /api_key: accountForm\.auth_scheme === 'api_key' && !accountForm\.id/, 'API key must be required only when creating an API-key account')
// 核对 accountSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(accountSave, /accountFormRef\.value\.validate\(\)/, 'provider account save must validate before sending a request')
// 核对 accountSave、indexOf 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.ok(accountSave.indexOf('accountFormRef.value.validate()') < accountSave.indexOf('supply.createProviderAccount'), 'validation must run before provider account creation')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /loadAccountCostForm/, 'edit account must load the current cost profile')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /costFormChanged/, 'edit account must detect cost profile changes')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /supersede_active/, 'edit account must publish a superseding cost version')
// 核对 accountSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(accountSave, /cost_profile/, 'account save must include cost changes in the account transaction')
// 核对 accountSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(accountSave, /quota_source_id/, 'account save must include quota-source binding in the account transaction')
// 核对 accountSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(accountSave, /pool_ids/, 'account save must include pool memberships in the account transaction')
// 核对 accountSave 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(accountSave, /createCostVersion|publishCostVersion|bindQuotaSource|replaceAccountPoolMemberships/, 'account save must not chain separately committed mutations')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(page, /v-if="!accountForm\.id && accountForm\.auth_scheme === 'api_key'"/, 'API key fields must remain visible when editing')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(page, /v-if="!accountForm\.id && accountForm\.scope === 'enterprise'"/, 'cost profile must remain visible when editing')
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /v-for="value in REMOTE_PROVIDER_TYPES"/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /v-for="currency in SETTLEMENT_CURRENCIES"/)

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'quotaWindows',
  'windowGuardrailPolicies',
  'safety_ratio',
  'native_balance_floor',
  'reset_at',
  'resolveProviderUsageCapPolicy',
  'providerUsageCapProjections',
  'providerUsageCapReservations',
  'system_zero_cost_approved_by_user_id',
  'pool_ids',
  'accountPoolMemberships',
  'handleAccountProviderChange',
  'AccountQuotaMeters',
  'groupAccountsByProvider',
  'accountGroups'
]) {
  // 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.match(page, new RegExp(token), `SupplyManagement.vue must cover ${token}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['possibleResetCount', 'current_cycle_reset_count', 'rawResetCount == null']) {
  // 核对 quotaMeters 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.doesNotMatch(quotaMeters, new RegExp(token), `Quota rows must omit local reset guesses: ${token}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'quotaWindowEpochs',
  'capacityEstimates',
  'createManualCapacityEstimate',
  'confidence_score',
  'divergence_value',
  'k_relative_deviation',
  'consecutive_valid_exhaustion_months'
]) {
  // 核对 page、api 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.doesNotMatch(page + api, new RegExp(token), `S5 must remove ${token}`)
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'provider-usage-cap-policy-resolution',
  'provider-usage-cap-projections',
  'provider-usage-cap-reservations'
]) {
  // 核对 api 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.match(api, new RegExp(token), `supply API client must expose ${token}`)
}
// 核对 api 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(api, /provider-accounts\/\$\{accountId\}\/pool-memberships/)

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'deleteProvider',
  'deleteProviderAccount',
  'updateAccountPool',
  'deleteAccountPool',
  'quotaSourcePresets',
  'updateQuotaSource',
  'testQuotaSource',
  'deleteQuotaSource',
  'bindQuotaSource',
  'updatePoolMembership',
  'deletePoolMembership'
]) {
  // 核对 api 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.match(api, new RegExp(token), `supply API client must expose ${token}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['toggleProvider', 'toggleAccount', 'togglePool', 'deleteMembership']) {
  // 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.match(page, new RegExp(token), `SupplyManagement.vue must implement ${token}`)
}
// Quota windows open on demand; templates have no mutation path of their own.
assert.match(page, /collapsedProviders/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /AccountQuotaDrawer/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /@inspect=/)
// 核对 manager 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(manager, /deleteQuotaSource/)
// 核对 manager 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(manager, /row.scope === 'enterprise'/)
// 核对 manager 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(manager, /templateDefinition/)
// 核对 editor 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(editor, /previewQuotaSource/)
// 核对 editor 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(editor, /JSON.parse\(JSON.stringify\(preset\)\)/)
// 核对 editor 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(editor, /v-if="!item\?\.id"/)
// 核对 drawer 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(drawer, /accountUsage/)
// 核对 quotaMeters 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(quotaMeters, /window\.usage|requestCount|formatWindowUsageAmount/)

// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /RATIO_ONE\s*=\s*10n\s*\*\*\s*BigInt/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /parseRatio\(ratioTotal\(lines\)\)\s*===\s*RATIO_ONE/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /capFormRatioValid\s*=\s*computed\(\(\)\s*=>\s*ratioIsOne\(capForm\.lines\)\)/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /:disabled="!capFormRatioValid \|\| !capForm\.scope_id" :loading="capSaving"/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const roleLine = navigation.match(/supplyReadRoles\s*=\s*\[([^\]]+)\]/)?.[1] || ''
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']) {
  // 核对 roleLine 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.match(roleLine, new RegExp(`['"]${role}['"]`), `${role} must be able to read supply`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of ['project_manager', 'employee']) {
  // 核对 roleLine 满足 check-fe03-supply 的回归契约，失败即停止验收
  assert.doesNotMatch(roleLine, new RegExp(`['"]${role}['"]`), `${role} must not enter supply`)
}
// 核对 auth 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(auth, /department_admin:\s*\[[^\]]*['"]supply:read['"]/)
// 核对 auth、match 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.doesNotMatch(auth.match(/department_admin:\s*\[[^\]]*\]/)?.[0] || '', /supply:manage/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /v-if="canConfigureSupply"/)
// 核对 page 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.match(page, /auth\.hasCapability\(['"]supply:manage['"]\)/)

// 核对 selectPreviewWindows、availability_mode、quota_windows、window_type、utiliz… 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.deepEqual(
  selectPreviewWindows({
    availability_mode: 'quota_windows',
    quota_windows: [
      { window_type: 'monthly', utilization: '0.4' },
      { window_type: 'five_hour', utilization: '0.6' },
      { window_type: 'weekly', utilization: '0.8' }
    ]
  }).map((row) => row.window_type),
  ['five_hour', 'weekly', 'monthly']
)
// 核对 selectPreviewWindows、availability_mode、quota_windows、window_type、utiliz… 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.deepEqual(
  selectPreviewWindows({
    availability_mode: 'prepaid_balance',
    quota_windows: [
      { window_type: 'weekly', utilization: '0.1' },
      { window_type: 'balance', remaining_value: '10', unit: 'USD' }
    ]
  }).map((row) => row.window_type),
  ['balance']
)
// 核对 selectPreviewWindows、availability_mode、quota_windows、window_type 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.deepEqual(selectPreviewWindows({ availability_mode: 'unlimited', quota_windows: [{ window_type: 'monthly' }] }), [])
// 核对 utilizationPercent、utilization 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(utilizationPercent({ attributes: { data_origin: 'upstream', reported_utilization: '0.62' } }), 62)
assert.equal(utilizationPercent({ utilization: '0.62' }), null)
assert.deepEqual(reportedQuotaFields({ remaining_value: '12' }), [])
const reportedBalance = { attributes: {
  data_origin: 'upstream', reported_remaining_value: 0, label_remaining_value: 'Balance', display_unit_remaining_value: 'CNY'
} }
assert.deepEqual(reportedQuotaFields(reportedBalance), [
  { field: 'remaining_value', label: 'Balance', value: 0, unit: 'CNY' }
])
assert.equal(reportedText(0), '0')
assert.equal(reportedText(false), 'false')
// 核对 meterTone、percent 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(meterTone({ percent: 62 }), 'good')
// 核对 meterTone、percent 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(meterTone({ percent: 88 }), 'warn')
// 核对 meterTone、percent、mode 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(meterTone({ percent: 91, mode: 'prepaid_balance' }), 'crit')
// 核对 meterTone、percent、status 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(meterTone({ percent: 54, status: 'exhausted' }), 'crit')
// 没有余额窗口时不展示月度额度。金额为零与未知必须区分。
assert.deepEqual(selectPreviewWindows({ availability_mode: 'prepaid_balance', quota_windows: [{ window_type: 'monthly' }] }), [])
assert.equal(selectPreviewWindows({ availability_mode: 'prepaid_balance', quota_windows: [
  { window_type: 'monthly', remaining_value: '99' }, { window_type: 'balance', remaining_value: '0' }
] })[0].remaining_value, '0')
// Percent is explicit, including zero and sub-one percentages; no used/limit fallback.
assert.equal(utilizationPercent({ used_value: '30', limit_value: '100' }), null)
// 核对 utilizationPercent、attributes、data_origin、reported_percent 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(utilizationPercent({ attributes: { data_origin: 'upstream', reported_percent: '0.5' } }), 0.5)
// 核对 utilizationPercent、attributes、data_origin、reported_percent 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.equal(utilizationPercent({ attributes: { data_origin: 'upstream', reported_percent: 0 } }), 0)
// 核对 groupAccountsByProvider、id、provider_id、availability_mode、map 满足 check-fe03-supply 的回归契约，失败即停止验收
assert.deepEqual(
  groupAccountsByProvider(
    [
      { id: 1, provider_id: 8, availability_mode: 'quota_windows' },
      { id: 2, provider_id: 3, availability_mode: 'prepaid_balance' },
      { id: 3, provider_id: 8, availability_mode: 'quota_windows' }
    ],
    (id) => `P${id}`
  ).map((group) => [group.providerId, group.name, group.accounts.length, group.mode]),
  [[8, 'P8', 2, 'quota_windows'], [3, 'P3', 1, 'prepaid_balance']]
)

// 通过 import 完成 check-fe03-supply 此阶段的边界操作
await import('./check-supply-account-pool-scope.mjs')
// 通过 import 完成 check-fe03-supply 此阶段的边界操作
await import('./check-subscription-product-validation.mjs')
// 通过 console.log 输出此处的诊断或检查结果
console.log('FE-03 supply smoke passed: contract, three-layer quota, exact ratios and role matrix.')

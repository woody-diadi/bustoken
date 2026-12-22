/** Executable workspace regressions: edits, draft reload, price precision and receipt replay. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync, readdirSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { validateComponent } from './helpers/vue.mjs'
// 使用真实工作区载荷工具验证倍率精度和作用域恢复，不复制产品实现。
import { clone, currentRule, initialForm, restoreForm, workspacePayload } from '../src/utils/providerWorkspace.js'
// 复用 ../src/router/navigation.js 的正式接口，避免在本模块复制其实现
import { applicationRoutes, canAccessNavigation, menuPermissionKey } from '../src/router/navigation.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const state = {
  provider: { id: 1, enterprise_id: 1, name: 'Example' },
  accounts: [{ id: 10, account_label: 'Source', credential_id: 'must-not-copy' }, { id: 11, account_label: 'Target' }],
  collections: [{ id: 100, code: 'sample', display_name: 'Sample', status: 'active' }],
  models: [{ id: 20, model_name: 'remote/sample', is_active: true }],
  bindings: [{ provider_account_id: 10, provider_model_id: 20, is_active: true, remote_model_id: 'actual/sample' }],
  // 最小供应商规则只含精确倍率和日历，不再提供旧模型单价夹具。
  rules: [{ id: 30, status: 'published', pricing_mode: 'payg', scope_type: 'provider_default', provider_account_id: null, effective_from: '2020-01-01T00:00:00', effective_to: null, upstream_billing_multiplier: '0.123456789012', payg_schedule: { timezone: 'UTC', models: [] } }],
  collection_sources: [], rates: [], modifiers: [], drafts: [], operations: []
}
// 核对 currentRule、state、id 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(currentRule(state, 10).id, 30)
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = initialForm(state, 10)
// 核对 form、include_pricing 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(form.include_pricing, false)
// 初始化表单不得将十二位小数倍率转成浮点或丢失精度。
assert.equal(form.pricing.upstream_billing_multiplier, '0.123456789012')
// 核对 workspacePayload、form 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal('credential_id' in workspacePayload(form), false)
// 经 form.models.push 累积本轮成员，让后续处理使用完整列表
form.models.push({ selected: false, model_name: 'unmapped' })
// 核对 workspacePayload、form、models、length 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspacePayload(form).models.length, 1)
// Supplier drafts contain only M and calendar; original prices have one enterprise catalog.
form.include_pricing = true
// 核对 workspacePayload、form、pricing、upstream_billing_multiplier 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspacePayload(form).pricing.upstream_billing_multiplier, '0.123456789012')
// 核对 workspacePayload、form、pricing 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal('rates' in workspacePayload(form).pricing, false)
// 核对 workspacePayload、restoreForm、state、form 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.deepEqual(workspacePayload(restoreForm(state, workspacePayload(form))), workspacePayload(form))

// 初始化或更新当前状态，供后续渲染和交互使用。
const calls = [], drafts = [], session = new Map()
// 同步 globalThis.sessionStorage 的阶段状态，使后续读取反映本次处理结果
globalThis.sessionStorage = { getItem: key => session.get(key), setItem: (key, value) => session.set(key, value) }
// 初始化或更新当前状态，供后续渲染和交互使用。
let appliedCount = 0, timedOut = false, savedReceipt = null
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = {
  // 定义方法 read，由调用方按声明参数触发
  async read() { return { ...clone(state), drafts: clone(drafts), operations: savedReceipt ? [clone(savedReceipt)] : [] } },
  // 定义方法 save，由调用方按声明参数触发
  async save(provider, body) {
    // 经 calls.push 累积本轮成员，让后续处理使用完整列表
    calls.push(['save', clone(body)])
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const row = { id: body.draft_id || 'draft-a', version: (body.expected_version || 0) + 1, status: 'draft', payload: clone(body.payload) }
    // 通过 drafts.splice 完成 check-provider-workspace 此阶段的边界操作
    drafts.splice(0, drafts.length, row)
    // 结束当前分支并向调用方传递结果或错误。
    return clone(row)
  },
  // 定义方法 preview，由调用方按声明参数触发
  async preview(provider, id, body) { calls.push(['preview', body]); return { state_digest: 'a'.repeat(64), accounts: [], shared_models: [] } },
  // 定义方法 apply，由调用方按声明参数触发
  async apply(provider, id, body) {
    // 经 calls.push 累积本轮成员，让后续处理使用完整列表
    calls.push(['apply', clone(body)])
    // 根据当前状态选择对应的界面或交互分支。
    if (!savedReceipt) {
      // 推进 appliedCount 的累计状态，将本轮处理计入后续判断
      appliedCount++
      // 同步 savedReceipt 的阶段状态，使后续读取反映本次处理结果
      savedReceipt = { id: body.operation_id, draft_id: id, draft_version: body.expected_version, status: 'completed', result: { accounts: [], shared_models: [] } }
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (!timedOut) { timedOut = true; throw new Error('Simulated timeout after commit') }
    // 结束当前分支并向调用方传递结果或错误。
    return clone(savedReceipt)
  }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const source = readFileSync(new URL('../src/composables/useProviderWorkspace.js', import.meta.url), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const executable = source.replace(/^import .*$/gm, '').replace('export function', 'function') + '\nreturn useProviderWorkspace'
// 初始化或更新当前状态，供后续渲染和交互使用。
const setup = new Function('computed', 'ref', 'ElMessage', 'ElMessageBox', 'providerWorkspace', 'initialForm', 'restoreForm', 'workspacePayload', 'errorMessage', executable)(
  Vue.computed, Vue.ref, { success() {} }, { async confirm() {} }, api, initialForm, restoreForm, workspacePayload, error => error.message
)
// 初始化或更新当前状态，供后续渲染和交互使用。
const workspace = setup(key => key)
// 通过 workspace.load 完成 check-provider-workspace 此阶段的边界操作
await workspace.load(1, 1, 10)
// 通过 workspace.makePreview 完成 check-provider-workspace 此阶段的边界操作
await workspace.makePreview()
// 核对 workspace、canApply、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspace.canApply.value, true)
// 同步 workspace.form.value.models[0].display_name 的阶段状态，使后续读取反映本次处理结果
workspace.form.value.models[0].display_name = 'New display name'
// 核对 workspace、canApply、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspace.canApply.value, false, 'Unsaved edits invalidate preview')
// 通过 workspace.makePreview 完成 check-provider-workspace 此阶段的边界操作
await workspace.makePreview()
// 核对 workspace、draft、value、version 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspace.draft.value.version, 2)
// 通过 workspace.apply 完成 check-provider-workspace 此阶段的边界操作
await workspace.apply()
// 核对 workspace、error、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.match(workspace.error.value, /timeout/)
// 核对 workspace、canApply、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspace.canApply.value, true, 'A lost response can retry the reviewed revision')
// 通过 workspace.apply 完成 check-provider-workspace 此阶段的边界操作
await workspace.apply()
// 核对 appliedCount 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(appliedCount, 1, 'A repeated request reuses its receipt')
// 初始化或更新当前状态，供后续渲染和交互使用。
const attempts = calls.filter(([kind]) => kind === 'apply')
// 核对 attempts、operation_id 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(attempts[0][1].operation_id, attempts[1][1].operation_id)
// 核对 attempts、operation_id 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.match(attempts[0][1].operation_id, /^[a-f0-9-]{36}$/)
// 核对 workspace、receipt、value、status 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(workspace.receipt.value.status, 'completed')

// Independent price publication revokes the old preview before any reload finishes.
const staleWorkspace = setup(key => key)
// 通过 staleWorkspace.load 完成 check-provider-workspace 此阶段的边界操作
await staleWorkspace.load(1, 1, 10)
// 同步 staleWorkspace.form.value.models[0].display_name 的阶段状态，使后续读取反映本次处理结果
staleWorkspace.form.value.models[0].display_name = 'keep-my-model-edit'
// 同步 staleWorkspace.form.value.include_pricing 的阶段状态，使后续读取反映本次处理结果
staleWorkspace.form.value.include_pricing = true
// 通过 staleWorkspace.makePreview 完成 check-provider-workspace 此阶段的边界操作
await staleWorkspace.makePreview()
// 通过 staleWorkspace.externalPricingPublished 完成 check-provider-workspace 此阶段的边界操作
await staleWorkspace.externalPricingPublished()
// 核对 staleWorkspace、pricingChanged、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.pricingChanged.value, true)
// 核对 staleWorkspace、canApply、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.canApply.value, false)
// 核对 staleWorkspace、preview、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.preview.value, null)
// 通过 staleWorkspace.makePreview 完成 check-provider-workspace 此阶段的边界操作
await staleWorkspace.makePreview()
// 核对 staleWorkspace、preview、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.preview.value, null, 'A separate publication requires an explicit reconciliation choice')
// 通过 staleWorkspace.resolvePricingChange 完成 check-provider-workspace 此阶段的边界操作
await staleWorkspace.resolvePricingChange(true)
// 核对 staleWorkspace、form、value、include_pricing 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.form.value.include_pricing, false)
// 核对 staleWorkspace、form、value、models、display_name 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.form.value.models[0].display_name, 'keep-my-model-edit')
// 通过 staleWorkspace.makePreview 完成 check-provider-workspace 此阶段的边界操作
await staleWorkspace.makePreview()
// 核对 staleWorkspace、canApply、value 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(staleWorkspace.canApply.value, true)
// Supplier drafts carry a complete copy of the current tier policy.
state.rules[0].tier_pricing = { fast_multiplier: '2.123456789012' }
// 核对 initialForm、state、pricing、tier_pricing 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.deepEqual(initialForm(state, 10, 'provider_default').pricing.tier_pricing, state.rules[0].tier_pricing)
const supplierForm = initialForm(state, 10, 'provider_default')
supplierForm.include_pricing = true
const restored = restoreForm(state, workspacePayload(supplierForm))
assert.deepEqual(restored.pricing.tier_pricing, state.rules[0].tier_pricing)
assert.notEqual(restored.pricing.tier_pricing, supplierForm.pricing.tier_pricing)
// 核对 initialForm、state、pricing、tier_pricing 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(initialForm(state, 10, 'account_contract').pricing.tier_pricing, null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const child = applicationRoutes.find(row => row.name === 'ProviderWorkspace')
// 核对 menuPermissionKey、child 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(menuPermissionKey(child), 'menu.model_provider_center')
// 核对 canAccessNavigation、child、role 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(canAccessNavigation(child, { role: 'employee' }), false)
// 核对 canAccessNavigation、child、role、custom_role_id、custom_permissions 满足 check-provider-workspace 的回归契约，失败即停止验收
assert.equal(canAccessNavigation(child, { role: 'enterprise_owner', custom_role_id: 1, custom_permissions: ['menu.model_provider_center'] }), true)
// 遍历当前集合，逐项更新页面状态或输出。
for (const name of readdirSync(new URL('../src/components/supply/workspace/', import.meta.url)).filter(name => name.endsWith('.vue'))) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const source = readFileSync(new URL('../src/components/supply/workspace/' + name, import.meta.url), 'utf8')
  // 通过 validateComponent 完成 check-provider-workspace 此阶段的边界操作
  validateComponent(source, name)
  // 核对 source、split、length 满足 check-provider-workspace 的回归契约，失败即停止验收
  assert.ok(source.split('\n').length <= 300)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const name of ['ProviderWorkspace.vue', 'ModelProviderCenter.vue']) validateComponent(readFileSync(new URL('../src/views/supply/' + name, import.meta.url), 'utf8'), name)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Provider workspace: draft restore, selection, decimal precision, preview invalidation, idempotent replay, permissions and SFCs passed')

// 通过 import 完成 check-provider-workspace 此阶段的边界操作
await import('./check-provider-workspace-phase2.mjs')

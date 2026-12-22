/** Execute phase-two discovery and readiness with real Vue state. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, nextTick, reactive } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup } from './helpers/vue.mjs'
// 复用 ../src/utils/providerWorkspace.js 的正式接口，避免在本模块复制其实现
import { clone, currentRule, initialForm, workspacePayload } from '../src/utils/providerWorkspace.js'

// Same-named capabilities remain account facts; workspace writes cannot assign collections.
const capabilityState = { accounts: [{ id: 1 }, { id: 2 }], models: [{ id: 8, model_name: 'same', is_active: true }], bindings: [{ provider_account_id: 1, provider_model_id: 8, is_active: true }], rules: [] }
// 经 initialForm 准备 first，供后续回归核对使用；经 initialForm 准备 second，供后续回归核对使用
const first = initialForm(capabilityState, 1), second = initialForm(capabilityState, 2)
// 核对 first、models、selected 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(first.models[0].selected, true)
// 核对 second、models、selected 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(second.models[0].selected, false, 'Discovery on account one never confirms account two')
// 核对 workspacePayload、first、models 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal('collection_id' in workspacePayload(first).models[0], false, 'Capability confirmation does not implicitly group sources')
// 遍历当前集合，逐项更新页面状态或输出。
for (const offset of ['+08:00', '-05:00', 'Z']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const priceState = { rules: [{ id: 1, status: 'published', pricing_mode: 'payg', scope_type: 'provider_default', provider_account_id: null, effective_from: '2026-01-01T00:00:00' + offset, effective_to: '2027-01-01T00:00:00' + offset }] }
  // 核对 currentRule、priceState、Date、parse、id 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
  assert.equal(currentRule(priceState, 10, 'account_contract', Date.parse('2026-06-01T00:00:00Z')).id, 1)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const data = {
  provider: { id: 1, enterprise_id: 7, provider_type: 'openai_api' }, state_digest: 'a',
  accounts: [{ id: 10, account_label: 'Source' }, { id: 11, account_label: 'Target' }]
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = { source_account_id: 10, all_accounts: true, target_account_ids: [], models: [{ model_name: 'sample', selected: true }] }
// 初始化或更新当前状态，供后续渲染和交互使用。
const external = { useI18n: () => ({ t: key => key }), errorMessage: error => error.message }
// 初始化或更新当前状态，供后续渲染和交互使用。
const source = name => readFileSync(new URL('../src/components/supply/workspace/' + name, import.meta.url), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const calls = [], events = []
// 初始化或更新当前状态，供后续渲染和交互使用。
const discovery = compileSetup(source('WorkspaceDiscovery.vue'), 'WorkspaceDiscovery.vue', {
  ...external, onBeforeUnmount() {}, useAuthStore: () => ({ user: { role: 'enterprise_owner' }, hasCapability: () => true }),
  management: { syncProviderModels: async body => { calls.push(clone(body)); return { count: 2 } } },
  supply: {
    syncLocalInferenceAccount: async (accountId, params) => { calls.push({ accountId, ...params }); return { id: accountId, status: 'queued' } },
    localInferenceSync: async id => ({ id, status: 'completed' })
  }
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const scope = effectScope()
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = reactive({ state: clone(data), form: clone(form), disabled: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const view = scope.run(() => discovery.setup(props, { expose() {}, emit: (...args) => events.push(args) }))
// 同步 view.range.value 的阶段状态，使后续读取反映本次处理结果
view.range.value = 'targets'
// 通过 view.discover 完成 check-provider-workspace-phase2 此阶段的边界操作
await view.discover()
// 核对 calls、map、row、account_id 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.deepEqual(calls.map(row => row.account_id), [10, 11])
// 核对 calls、every、row、enterprise_id、provider_id 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.ok(calls.every(row => row.enterprise_id === 7 && row.provider_id === 1))
// 核对 view、results、value、every、row 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(view.results.value.every(row => row.ok), true)
// 核对 events、filter、row、map 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.deepEqual(events.filter(row => row[0] === 'busy').map(row => row[1]), [true, false])
// 同步 props.state.provider.provider_type 的阶段状态，使后续读取反映本次处理结果
props.state.provider.provider_type = 'ollama'
// 初始化或更新当前状态，供后续渲染和交互使用。
const originalTimeout = globalThis.setTimeout
// 统一处理异步操作失败和资源收尾。
try {
  // 同步 globalThis.setTimeout 的阶段状态，使后续读取反映本次处理结果
  globalThis.setTimeout = callback => { callback(); return 0 }
  // 通过 view.discover 完成 check-provider-workspace-phase2 此阶段的边界操作
  await view.discover()
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { globalThis.setTimeout = originalTimeout }
// 核对 view、results、value、every、row 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(view.results.value.every(row => row.ok && !row.pending), true, 'Local jobs must finish before discovery succeeds')
// 核对 calls、slice、map、row、accountId 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.deepEqual(calls.slice(-2).map(row => row.accountId), [10, 11])
// 通过 scope.stop 完成 check-provider-workspace-phase2 此阶段的边界操作
scope.stop()

// 初始化或更新当前状态，供后续渲染和交互使用。
let resolveCheck
// 初始化或更新当前状态，供后续渲染和交互使用。
const requests = []
// 初始化或更新当前状态，供后续渲染和交互使用。
const readiness = compileSetup(source('WorkspaceReadiness.vue'), 'WorkspaceReadiness.vue', {
  ...external, useRouter: () => ({ push() {} }), createLookupLoader: () => async () => ({ items: [] }), LazyRemoteSelect: {},
  providerWorkspace: { readiness: async (id, body) => { requests.push({ id, body }); return await new Promise(resolve => { resolveCheck = resolve }) } }
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const checkScope = effectScope()
// 初始化或更新当前状态，供后续渲染和交互使用。
const checkProps = reactive({ state: clone(data), form: clone(form), disabled: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const checkView = checkScope.run(() => readiness.setup(checkProps, { expose() {} }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const pending = checkView.check()
// 通过 nextTick 完成 check-provider-workspace-phase2 此阶段的边界操作
await nextTick()
// 同步 checkProps.form.source_account_id 的阶段状态，使后续读取反映本次处理结果
checkProps.form.source_account_id = 11
// 通过 nextTick 完成 check-provider-workspace-phase2 此阶段的边界操作
await nextTick()
// 通过 resolveCheck 完成 check-provider-workspace-phase2 此阶段的边界操作
resolveCheck({ checks: [{ model_name: 'stale-source', configuration_ready: true }] })
// 在 check-provider-workspace-phase2 此阶段完成表达式求值，保留其声明的副作用
await pending
// 核对 checkView、result、value 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(checkView.result.value, null, 'Changing source discards an in-flight readiness response')
// 核对 requests、body、account_id 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(requests[0].body.account_id, 10)
// 核对 requests、body、model_names 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.deepEqual(requests[0].body.model_names, ['sample'])
// 核对 checkView、busy、value 满足 check-provider-workspace-phase2 的回归契约，失败即停止验收
assert.equal(checkView.busy.value, false)
// 通过 checkScope.stop 完成 check-provider-workspace-phase2 此阶段的边界操作
checkScope.stop()
// 通过 console.log 输出此处的诊断或检查结果
console.log('Phase-two workspace checks passed: account capability isolation, timezones, per-account discovery, completed local tasks and stale readiness responses.')

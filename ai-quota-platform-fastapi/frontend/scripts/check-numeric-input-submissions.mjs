/** F10: drive real NumericInput edits through all five pages' actual submission functions. */
// Production handlers and query lifecycles remain intact; only HTTP transport and unrelated UI are replaced.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync, readdirSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, reactive, ref, nextTick } from 'vue'
// 复用 ../src/utils/numericInput.js 的正式接口，避免在本模块复制其实现
import * as numeric from '../src/utils/numericInput.js'
// 复用 ../src/utils/requestLifecycle.js 的正式接口，避免在本模块复制其实现
import { createRequestLifecycle } from '../src/utils/requestLifecycle.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// Messages are captured instead of opening a toast; API calls keep their actual argument values.
const t = (key, params = {}) => key + ':' + JSON.stringify(params)
// 固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 warnings 的成员与顺序，使后续处理有明确输入范围
const calls = [], warnings = []
// 固定 ElMessage 的成员与顺序，使后续处理有明确输入范围
const ElMessage = { warning: message => warnings.push(message), error: message => warnings.push(message), success() {} }
// 经 Proxy 准备 api，供后续回归核对使用
const api = new Proxy({}, { get: (_, method) => async (...args) => {
  // 经 calls.push 累积本轮成员，让后续处理使用完整列表
  calls.push({ method, args: JSON.parse(JSON.stringify(args)) })
  // 将 id、items、summary 交还调用方，结束本次处理路径
  return { id: 9, items: [], summary: {} }
} })
// 经 compileSetup 准备 input，供后续回归核对使用
const input = compileSetup(readFileSync('src/components/common/NumericInput.vue', 'utf8'), 'NumericInput.vue', {
  ...numeric, useI18n: () => ({ t })
})
// 保存 checked 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
let checked = 0

/** Extract complete production function bodies, validating the full SFC before exercising the chosen action. */
function actions(page, names, bindings) {
  // 经 readFileSync 准备 source，供后续回归核对使用
  const source = readFileSync('src/views/' + page + '.vue', 'utf8')
  // 通过 validateComponent 完成 check-numeric-input-submissions 此阶段的边界操作
  validateComponent(source, page)
  // 保存 script 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
  const script = parse(source).descriptor.scriptSetup.content
  // 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 nodes，供后续回归核对使用
  const nodes = babelParse(script, { sourceType: 'module' }).program.body
    .filter(node => node.type === 'FunctionDeclaration' && names.includes(node.id.name))
  // 核对 nodes、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(nodes.length, names.length, page)
  // 固定 deps 的成员与顺序，使后续处理有明确输入范围
  const deps = {
    ...numeric, t, ElMessage,
    // 数值约束用例提供明确授权，商业拒绝由独立入口矩阵覆盖。
    contentSafetyAllowed: ref(true), licenseGate: { ensure: async () => true, reason: action => action },
    ...bindings,
  }
  // 经 nodes.map(node => script.slice(node.start, node.end)).… 准备 code，供后续回归核对使用
  const code = nodes.map(node => script.slice(node.start, node.end)).join('\n')
  // 将 Function、Object、keys、deps、code 交还调用方，结束本次处理路径
  return new Function(...Object.keys(deps), code + '\nreturn {' + names.join(',') + '}')(...Object.values(deps))
}

/** Obtain real static picker constraints from its template, so input/submission rule drift causes a failure. */
function constraints(page, model) {
  // 经 readFileSync 准备 source，供后续回归核对使用
  const source = readFileSync('src/views/' + page + '.vue', 'utf8')
  // 经 source.match(/<NumericInput\b[^>]+>/g).find 准备 tag，供后续回归核对使用
  const tag = source.match(/<NumericInput\b[^>]+>/g).find(item => item.includes('v-model="' + model + '"'))
  // 核对 tag 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.ok(tag, model)
  // 固定 options 的成员与顺序，使后续处理有明确输入范围
  const options = { required: /\brequired\b/.test(tag) }
  // 逐项处理 tag、matchAll，限定本轮处理的输入范围
  for (const match of tag.matchAll(/:(min|max|precision)="([^"]+)"/g)) {
    // 同步 options[match[1]] 的阶段状态，使后续读取反映本次处理结果
    options[match[1]] = Number(match[2])
    // 核对 Number、isFinite、options、match 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
    assert.ok(Number.isFinite(options[match[1]]))
  }
  // 将 options 交还调用方，结束本次处理路径
  return options
}

/** Connect the real input's v-model to a parent form, including synchronous click-before-blur behavior. */
function editField(model, key, options) {
  // 将 props 纳入响应式状态，使界面跟随其变化更新
  const props = reactive({ modelValue: model[key], precision: 0, ...options })
  // 经 effectScope 准备 scope，供后续回归核对使用
  const scope = effectScope()
  // 经 scope.run 准备 state，供后续回归核对使用
  const state = scope.run(() => input.setup(props, { expose() {}, emit(name, value) {
    // 根据 name 区分处理路径，只推进当前适用的逻辑
    if (name === 'update:modelValue') { props.modelValue = value; model[key] = value }
  } }))
  // 通过 state.handleFocus 完成 check-numeric-input-submissions 此阶段的边界操作
  state.handleFocus({})
  // 将 state、close、scope、stop 交还调用方，结束本次处理路径
  return { state, close: () => scope.stop() }
}

/** Every invalid edit must stop the actual request; correcting it must send exactly the corrected number. */
async function verifyField({ model, key, options, submit, value, payload }) {
  // The first invalid input is submitted while still focused, then retried after blur and a Vue update.
  const invalid = ['abc123', '1e3', '1..2', String((options.min ?? 0) - 1), options.precision ? '0.123' : '1.9']
  // Every field's actual template maximum must also be enforced by its page's submission guard.
  if (options.max !== undefined) invalid.push(String(options.max + 1))
  // 逐项处理 invalid，限定本轮处理的输入范围
  for (const raw of invalid) {
    // 经 editField 准备 field，供后续回归核对使用
    const field = editField(model, key, options)
    // 通过 field.state.handleInput 完成 check-numeric-input-submissions 此阶段的边界操作
    field.state.handleInput(raw)
    // 保存 before 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
    const before = calls.length
    // 通过 submit 完成 check-numeric-input-submissions 此阶段的边界操作
    await submit()
    // 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
    assert.equal(calls.length, before, key + ' submitted invalid focused input ' + raw)
    // 通过 field.state.handleBlur 完成 check-numeric-input-submissions 此阶段的边界操作
    field.state.handleBlur({})
    // 通过 nextTick 完成 check-numeric-input-submissions 此阶段的边界操作
    await nextTick()
    // 通过 submit 完成 check-numeric-input-submissions 此阶段的边界操作
    await submit()
    // 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
    assert.equal(calls.length, before, key + ' submitted invalid blurred input ' + raw)
    // 核对 model、key 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
    assert.equal(model[key], raw)
    // 通过 field.state.handleInput 完成 check-numeric-input-submissions 此阶段的边界操作
    field.state.handleInput(String(value))
    // 通过 submit 完成 check-numeric-input-submissions 此阶段的边界操作
    await submit()
    // 核对 calls、length、before 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
    assert.ok(calls.length > before, key + ' blocked a corrected value')
    // 核对 payload、calls、slice、before 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
    assert.equal(payload(calls.slice(before)), value)
    // 通过 field.close 完成 check-numeric-input-submissions 此阶段的边界操作
    field.close()
    // 同步 checked 的阶段状态，使后续读取反映本次处理结果
    checked += 3
  }
  // Clearing is only legal when the field is optional; it cannot become zero through serialization.
  const field = editField(model, key, options)
  // 通过 field.state.handleInput 完成 check-numeric-input-submissions 此阶段的边界操作
  field.state.handleInput('')
  // 保存 before 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
  const before = calls.length
  // 通过 submit 完成 check-numeric-input-submissions 此阶段的边界操作
  await submit()
  // 核对 calls、length、before 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(calls.length > before, !options.required)
  // 核对 model、key 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(model[key], null)
  // 通过 field.close 完成 check-numeric-input-submissions 此阶段的边界操作
  field.close()
  // 同步 model[key] 的阶段状态，使后续读取反映本次处理结果
  model[key] = value
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Supply saves cover three independent dialogs, including Number(version_no) and the account's extra validation.
const providerForm = reactive({ id: 1, request_timeout_ms: 30000, supported_client_types: [] })
// 将 accountForm 纳入响应式状态，使界面跟随其变化更新
const accountForm = reactive({ id: 2, max_concurrency: 1, priority: 0, pool_ids: [], availability_mode: 'unlimited' })
// 将 capForm 纳入响应式状态，使界面跟随其变化更新
const capForm = reactive({ version_no: 1, lines: [], scope_type: 'enterprise', scope_id: 1 })
// 经 actions 准备 supply，供后续回归核对使用
const supply = actions('supply/SupplyManagement', ['saveProvider', 'saveAccount', 'saveCapPolicy'], {
  supply: api, providerForm, accountForm, capForm, enterpriseId: ref(1), scopeBody: body => body,
  savingProvider: ref(false), savingAccount: ref(false), providerDialog: ref(true), accountDialog: ref(true), capPolicyDialog: ref(true),
  accountFormRef: ref({ validate: async () => true }), accountFormIsGo: ref(true), accountUsesSubscriptionProduct: ref(false),
  accountProductChanged: ref(false), capFormRatioValid: ref(true), capSaving: ref(false),
  // 定义方法 loadProviders，由调用方按声明参数触发
  loadProviders() {}, loadAccounts() {}, loadPools() {}, loadQuotaSources() {}, loadCapPolicies() {}, openConfiguration() {},
  getErrorMessage: error => { throw error },
})
// 逐项处理 providerForm、supply、saveProvider、accountForm、saveAccount，限定本轮处理的输入范围
for (const [model, name, key, submit, value, method] of [
  [providerForm, 'providerForm', 'request_timeout_ms', supply.saveProvider, 100, 'updateProvider'],
  [accountForm, 'accountForm', 'max_concurrency', supply.saveAccount, 1, 'updateProviderAccount'],
  [accountForm, 'accountForm', 'priority', supply.saveAccount, 0, 'updateProviderAccount'],
  [capForm, 'capForm', 'version_no', supply.saveCapPolicy, 1, 'createProviderUsageCapPolicy'],
]) await verifyField({ model, key, submit, value, options: constraints('supply/SupplyManagement', name + '.' + key),
  payload: sent => sent.find(call => call.method === method).args.at(-1)[key] })

// A complete workspace is validated even if its policy panel or provider row is currently hidden.
const policy = reactive({ max_content_chars: 10000, llm_timeout_ms: 30000, llm_temperature: 0, llm_max_tokens: 512 })
// 将 providerConfig 纳入响应式状态，使界面跟随其变化更新
const providerConfig = reactive({ timeout_ms: 30000 })
// 固定 workspace 的成员与顺序，使后续处理有明确输入范围
const workspace = { policy, providers: [{ public_config: providerConfig }] }
// 将 eventFilters 纳入响应式状态，使界面跟随其变化更新
const eventFilters = reactive({ rule_id: null })
// 经 actions 准备 content，供后续回归核对使用
const content = actions('platform/ContentSafetyOperations', ['saveDraft', 'loadEvents', 'searchEvents'], {
  auth: { isAdmin: false }, workspace, workspaceReady: ref(true), state: { draft_revision: 1 }, contentSafety: api, saving: ref(false),
  scopedBody: body => body, runScoped: (_channel, run) => run(), scope: ref({ enterprise_id: 1 }),
  eventFilters, events: { page: 1, per_page: 20 }, eventsLoading: ref(false), loadWorkspace() {},
})
// 逐项处理 ，限定本轮处理的输入范围
for (const [key, value] of [['max_content_chars', 1], ['llm_timeout_ms', 120000], ['llm_temperature', 0], ['llm_max_tokens', 2147483647]]) {
  // 通过 verifyField 完成 check-numeric-input-submissions 此阶段的边界操作
  await verifyField({ model: policy, key, value, submit: content.saveDraft,
    options: constraints('platform/ContentSafetyOperations', 'workspace.policy.' + key),
    payload: sent => sent[0].args[0].workspace.policy[key] })
}
// 通过 verifyField 完成 check-numeric-input-submissions 此阶段的边界操作
await verifyField({ model: providerConfig, key: 'timeout_ms', value: 100, submit: content.saveDraft,
  options: constraints('platform/ContentSafetyOperations', 'row.public_config.timeout_ms'),
  payload: sent => sent[0].args[0].workspace.providers[0].public_config.timeout_ms })
// 通过 verifyField 完成 check-numeric-input-submissions 此阶段的边界操作
await verifyField({ model: eventFilters, key: 'rule_id', value: 1, submit: content.searchEvents,
  options: constraints('platform/ContentSafetyOperations', 'eventFilters.rule_id'), payload: sent => sent[0].args[0].rule_id })

// Storage must reject bad text before comparing hot/warm retention; successful writes preserve exact days.
const form = reactive({ usage_log_retention_days: 30, usage_log_warm_retention_days: 180,
  audit_log_hot_retention_days: 90, audit_log_warm_retention_days: 365 })
// 经 actions 准备 storage，供后续回归核对使用
const storage = actions('platform/StorageSettingsPanel', ['save'], {
  form, saving: ref(false), selectedEnterpriseId: ref(1), management: api, applySettings() {}, loadStatus() {},
})
// 逐项处理 ，限定本轮处理的输入范围
for (const [key, value] of [['usage_log_retention_days', 7], ['audit_log_hot_retention_days', 7], ['audit_log_warm_retention_days', 3650]]) {
  // 通过 verifyField 完成 check-numeric-input-submissions 此阶段的边界操作
  await verifyField({ model: form, key, value, submit: storage.save,
    options: constraints('platform/StorageSettingsPanel', 'form.' + key), payload: sent => sent[0].args[1][key] })
}

// Dynamic resource forms use their actual field metadata for both visible and collapsed advanced numbers.
const formData = ref({ count: 3, mode: 'enabled' }), editorMode = ref('form'), jsonPayload = ref('')
// 固定 field 的成员与顺序，使后续处理有明确输入范围
const field = { path: 'count', label: 'Count', type: 'number', min: 0, max: 100, precision: 0, required: true }
// 经 actions 准备 domain，供后续回归核对使用
const domain = actions('platform/DomainManagement', [
  'clone', 'getPath', 'removePath', 'getValue', 'matchesWhen', 'isRequired', 'precisionFromStep',
  'isEmpty', 'validateNumericForm', 'validateForm', 'buildBody', 'save',
], {
  formData, editorMode, jsonPayload, currentSchema: ref({ fields: [field] }), visibleFields: ref([]),
  READ_ONLY_FIELDS: new Set(['id']), editingId: ref(1), activeResource: ref('test-resource'),
  resourceLicenseAction: ref(null), editingResourceSnapshot: ref(null),
  saving: ref(false), dialogVisible: ref(true), management: api, load() {},
})
// 通过 verifyField 完成 check-numeric-input-submissions 此阶段的边界操作
await verifyField({ model: formData.value, key: 'count', options: field, submit: domain.save, value: 0,
  payload: sent => sent[0].args[2].count })
// 同步 editorMode.value 的阶段状态，使后续读取反映本次处理结果
editorMode.value = 'json'
// 逐项处理 ，限定本轮处理的输入范围
for (const value of ['1e3', 'abc', -1, 101, 1.5, null]) {
  // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
  jsonPayload.value = JSON.stringify({ count: value })
  // 保存 before 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
  const before = calls.length
  // 通过 domain.save 完成 check-numeric-input-submissions 此阶段的边界操作
  await domain.save()
  // 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(calls.length, before)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}
// 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
jsonPayload.value = '{"count":0}'
// 通过 domain.save 完成 check-numeric-input-submissions 此阶段的边界操作
await domain.save()
// 核对 calls、at、args、count 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.at(-1).args[2].count, 0)
// 推进 checked 的累计状态，将本轮处理计入后续判断
checked++

// An unlicensed user can only deactivate an existing SSO config; no other edit may ride with it.
const originalSso = {
  id: 7, provider_type: 'oidc', code: 'company', name: 'Company SSO', client_id: 'client-1',
  scopes: 'openid profile', redirect_uri: 'https://example.test/callback', priority: 0, enabled: true,
}
// 将 ssoForm 纳入响应式状态，使界面跟随其变化更新
const ssoForm = ref({ ...originalSso, enabled: false })
// 固定 ssoGate 的成员与顺序，使后续处理有明确输入范围
const ssoGate = { ensure: async () => false, allowed: () => false, reason: action => 'denied:' + action }
// 经 actions 准备 unlicensedSso，供后续回归核对使用
const unlicensedSso = actions('platform/DomainManagement', [
  'clone', 'getPath', 'removePath', 'getValue', 'matchesWhen', 'isRequired', 'precisionFromStep',
  'isEmpty', 'validateNumericForm', 'validateForm', 'buildBody', 'save',
], {
  formData: ssoForm, editorMode: ref('form'), jsonPayload: ref('{}'),
  currentSchema: ref({ fields: [{ path: 'enabled', type: 'switch' }, { path: 'name' }] }), visibleFields: ref([]),
  READ_ONLY_FIELDS: new Set(['id']), editingId: ref(7), activeResource: ref('sso-configs'),
  resourceLicenseAction: ref('integrations.sso'), editingResourceSnapshot: ref(originalSso),
  saving: ref(false), dialogVisible: ref(true), licenseGate: ssoGate, management: api, load() {},
})
// 保存 beforeDisable 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
const beforeDisable = calls.length
// 通过 unlicensedSso.save 完成 check-numeric-input-submissions 此阶段的边界操作
await unlicensedSso.save()
// 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.length, beforeDisable + 1)
// 核对 calls、at、method 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.at(-1).method, 'update')
// 核对 calls、at、args、enabled 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.at(-1).args[2].enabled, false)
// 同步 ssoForm.value.name 的阶段状态，使后续读取反映本次处理结果
ssoForm.value.name = 'Changed SSO'
// 保存 beforeChangedSave 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
const beforeChangedSave = calls.length
// 通过 unlicensedSso.save 完成 check-numeric-input-submissions 此阶段的边界操作
await unlicensedSso.save()
// 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.length, beforeChangedSave)
// 核对 warnings、includes 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.ok(warnings.includes('denied:integrations.sso'))
// 同步 checked 的阶段状态，使后续读取反映本次处理结果
checked += 2

// Query filters share the same component contract, and invalid filters must cancel an in-flight old-tenant result.
const props = reactive({ enterpriseId: 1 }), filters = reactive({ provider_account_id: null, provider_model_id: null })
// 将 result 纳入响应式状态，使界面跟随其变化更新；将 loading 纳入响应式状态，使界面跟随其变化更新
const result = ref({ items: [] }), loading = ref(false)
// 经 actions 准备 review，供后续回归核对使用
const review = actions('platform/ContentSafetyReviewUsage', ['load', 'search'], {
  props, filters, result, loading, lifecycle: createRequestLifecycle(), contentSafety: api, page: ref(1), perPage: ref(20), range: ref([]),
})
// 逐项处理 ，限定本轮处理的输入范围
for (const key of ['provider_account_id', 'provider_model_id']) {
  // 通过 verifyField 完成 check-numeric-input-submissions 此阶段的边界操作
  await verifyField({ model: filters, key, value: 1, submit: review.load,
    options: constraints('platform/ContentSafetyReviewUsage', 'filters.' + key), payload: sent => sent[0].args[0][key] })
}
// 核对 warnings、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.ok(warnings.length > 0)
// A validation wait must not authorize the different value typed before the request is built.
let releaseValidation
// 将 accountFormRef 纳入响应式状态，使界面跟随其变化更新
const accountFormRef = ref({ validate: () => new Promise(resolve => { releaseValidation = resolve }) })
// 经 actions 准备 waiting，供后续回归核对使用
const waiting = actions('supply/SupplyManagement', ['saveAccount'], { accountForm, accountFormRef })
// 同步 accountForm.max_concurrency 的阶段状态，使后续读取反映本次处理结果
accountForm.max_concurrency = 1
// 经 waiting.saveAccount 准备 pendingSave，供后续回归核对使用
const pendingSave = waiting.saveAccount()
// 同步 accountForm.max_concurrency 的阶段状态，使后续读取反映本次处理结果
accountForm.max_concurrency = '1e3'
// 保存 beforeRace 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
const beforeRace = calls.length
// 通过 releaseValidation 完成 check-numeric-input-submissions 此阶段的边界操作
releaseValidation(true)
// 在 check-numeric-input-submissions 此阶段完成表达式求值，保留其声明的副作用
await pendingSave
// 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.length, beforeRace)
// 同步 accountForm.max_concurrency 的阶段状态，使后续读取反映本次处理结果
accountForm.max_concurrency = 1
// 推进 checked 的累计状态，将本轮处理计入后续判断
checked++

// An existing provider may inherit the policy timeout by omission; explicit null is not a usable timeout.
providerConfig.timeout_ms = undefined
// 保存 beforeMissing 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
const beforeMissing = calls.length
// 通过 content.saveDraft 完成 check-numeric-input-submissions 此阶段的边界操作
await content.saveDraft()
// 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.length, beforeMissing + 1)
// 核对 Object、hasOwn、calls、at、args 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.ok(!Object.hasOwn(calls.at(-1).args[0].workspace.providers[0].public_config, 'timeout_ms'))
// 同步 providerConfig.timeout_ms 的阶段状态，使后续读取反映本次处理结果
providerConfig.timeout_ms = null
// 通过 content.saveDraft 完成 check-numeric-input-submissions 此阶段的边界操作
await content.saveDraft()
// 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(calls.length, beforeMissing + 1)
// 同步 providerConfig.timeout_ms 的阶段状态，使后续读取反映本次处理结果
providerConfig.timeout_ms = 100
// 同步 checked 的阶段状态，使后续读取反映本次处理结果
checked += 2

// Reject late results even when the new tenant's invalid filter prevents a replacement HTTP request.
let releaseQuery
// 固定 pendingApi 的成员与顺序，使后续处理有明确输入范围
const pendingApi = { reviewUsage: () => new Promise(resolve => { releaseQuery = resolve }) }
// 经 actions 准备 stale，供后续回归核对使用
const stale = actions('platform/ContentSafetyReviewUsage', ['load'], {
  props, filters, result, loading, lifecycle: createRequestLifecycle(), contentSafety: pendingApi,
  page: ref(1), perPage: ref(20), range: ref([]),
})
// 同步 filters.provider_account_id 的阶段状态，使后续读取反映本次处理结果
filters.provider_account_id = 1
// 同步 filters.provider_model_id 的阶段状态，使后续读取反映本次处理结果
filters.provider_model_id = null
// 经 stale.load 准备 oldRead，供后续回归核对使用
const oldRead = stale.load()
// 通过 Promise.resolve 完成 check-numeric-input-submissions 此阶段的边界操作
await Promise.resolve()
// 同步 props.enterpriseId 的阶段状态，使后续读取反映本次处理结果
props.enterpriseId = 2
// 同步 filters.provider_account_id 的阶段状态，使后续读取反映本次处理结果
filters.provider_account_id = 'abc123'
// 通过 stale.load 完成 check-numeric-input-submissions 此阶段的边界操作
await stale.load()
// 通过 releaseQuery 完成 check-numeric-input-submissions 此阶段的边界操作
releaseQuery({ items: ['old-tenant'], summary: {} })
// 在 check-numeric-input-submissions 此阶段完成表达式求值，保留其声明的副作用
await oldRead
// 核对 result、value、items 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.deepEqual(result.value.items, [])
// 核对 loading、value 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.equal(loading.value, false)
// 推进 checked 的累计状态，将本轮处理计入后续判断
checked++

// Draft delivery and JSON saves use the same numeric metadata, including conditionally omitted fields.
const delivery = actions('platform/DomainManagement', [
  'clone', 'getPath', 'removePath', 'getValue', 'matchesWhen', 'isRequired', 'precisionFromStep',
  'isEmpty', 'validateNumericForm', 'validateForm', 'buildBody', 'runDraftDeliveryTest',
], {
  formData, editorMode, jsonPayload, currentSchema: ref({ fields: [field] }), visibleFields: ref([]),
  READ_ONLY_FIELDS: new Set(['id']), editingId: ref(null), activeResource: ref('test-resource'),
  draftTesting: ref(false), testingId: ref(null), deliveryTests: api, showDeliveryResult() {},
})
// 逐项处理 ，限定本轮处理的输入范围
for (const mode of ['form', 'json']) {
  // 同步 editorMode.value 的阶段状态，使后续读取反映本次处理结果
  editorMode.value = mode
  // 同步 formData.value.count 的阶段状态，使后续读取反映本次处理结果
  formData.value.count = 'abc'
  // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
  jsonPayload.value = '{"count":"1e3"}'
  // 保存 before 的阶段状态，供 check-numeric-input-submissions 后续判断与输出使用
  const before = calls.length
  // 通过 delivery.runDraftDeliveryTest 完成 check-numeric-input-submissions 此阶段的边界操作
  await delivery.runDraftDeliveryTest()
  // 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(calls.length, before)
  // 同步 formData.value.count 的阶段状态，使后续读取反映本次处理结果
  formData.value.count = 0
  // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
  jsonPayload.value = '{"count":0}'
  // 通过 delivery.runDraftDeliveryTest 完成 check-numeric-input-submissions 此阶段的边界操作
  await delivery.runDraftDeliveryTest()
  // 核对 calls、length 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(calls.length, before + 1)
  // 核对 calls、at、args、count 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
  assert.equal(calls.at(-1).args[0].count, 0)
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 2
}
// 同步 field.when 的阶段状态，使后续读取反映本次处理结果
field.when = { field: 'mode', values: ['enabled'] }
// 同步 formData.value.mode 的阶段状态，使后续读取反映本次处理结果
formData.value.mode = 'disabled'
// 同步 formData.value.count 的阶段状态，使后续读取反映本次处理结果
formData.value.count = 'abc'
// 同步 editorMode.value 的阶段状态，使后续读取反映本次处理结果
editorMode.value = 'form'
// 通过 domain.save 完成 check-numeric-input-submissions 此阶段的边界操作
await domain.save()
// 核对 Object、hasOwn、calls、at、args 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.ok(!Object.hasOwn(calls.at(-1).args[2], 'count'))
// 推进 checked 的累计状态，将本轮处理计入后续判断
checked++

// A new caller must join this submission matrix instead of relying on the component's display error alone.
const consumers = readdirSync('src/views', { recursive: true })
  .filter(name => name.endsWith('.vue') && /<NumericInput\b/.test(readFileSync('src/views/' + name, 'utf8')))
  .map(name => name.replaceAll('\\', '/')).sort()
// 核对 consumers 满足 check-numeric-input-submissions 的回归契约，失败即停止验收
assert.deepEqual(consumers, [
  'platform/ContentSafetyOperations.vue', 'platform/ContentSafetyReviewUsage.vue', 'platform/DomainManagement.vue',
  'platform/StorageSettingsPanel.vue', 'supply/SupplyManagement.vue',
])
// 推进 checked 的累计状态，将本轮处理计入后续判断
checked++

// 通过 console.log 输出此处的诊断或检查结果
console.log('Numeric input submission checks passed: ' + checked + ' scenarios across five actual pages')

/** Exercise shared helpers and the actual Vue setup callers after extraction. */
import assert from 'node:assert/strict'
// F10 提交门禁使用实际校验器，保留原有权限和竞态验收。
import { validateNumericFields } from '../src/utils/numericInput.js'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, reactive } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../src/api/client.js 的正式接口，避免在本模块复制其实现
import { data, normalizeDecimalInput, parseScaled } from '../src/api/client.js'
// 复用 ../src/composables/useEnterpriseScope.js 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../src/composables/useEnterpriseScope.js'
// 复用 ../src/utils/dateTime.js 的正式接口，避免在本模块复制其实现
import { formatLocaleDateTime } from '../src/utils/dateTime.js'
// 复用 ../src/utils/display.js 的正式接口，避免在本模块复制其实现
import { formatNumber, formatPercent, translatedValue } from '../src/utils/display.js'
// 复用 ../src/utils/formEvents.js 的正式接口，避免在本模块复制其实现
import { createEnterSubmitHandler } from '../src/utils/formEvents.js'
// 复用 ../src/utils/formRules.js 的正式接口，避免在本模块复制其实现
import { createRequiredRules } from '../src/utils/formRules.js'
// 复用 ../src/utils/optionCache.js 的正式接口，避免在本模块复制其实现
import { cacheOptions, cachedOptionLoader, collectionOption, optionFor, optionLabel } from '../src/utils/optionCache.js'
// 复用 ../src/utils/operationReasons.js 的正式接口，避免在本模块复制其实现
import { operationReasonPayload, setReasonPolicy } from '../src/utils/operationReasons.js'
// 复用 ../src/utils/requestLifecycle.js 的正式接口，避免在本模块复制其实现
import { createRequestLifecycle } from '../src/utils/requestLifecycle.js'
// 复用 ../src/utils/roles.js 的正式接口，避免在本模块复制其实现
import { assignableRoleValues, creatableRoleValues, roleLabel } from '../src/utils/roles.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const fixture = JSON.parse(read('../../test/fixtures/role_creation_cases.json'))
// 初始化或更新当前状态，供后续渲染和交互使用。
let checked = 0
// 遍历当前集合，逐项更新页面状态或输出。
for (const [value, expected] of [
  ['9007199254740993.123456789012', 9007199254740993123456789012n],
  ['-0.0000000000019', -1n], ['0.0000000000009', 0n], [' 0001.2300 ', 1230000000000n],
  ['-0', 0n], ['', null], ['1e3', null], ['.5', null], [null, null], [true, null]
]) { assert.equal(parseScaled(value), expected); checked++ }
// 核对 data、Promise、resolve、code、items 满足 check-shared-logic 的回归契约，失败即停止验收
assert.deepEqual(await data(Promise.resolve({ code: 200, data: { items: [1] } })), { items: [1] })
// 初始化或更新当前状态，供后续渲染和交互使用。
const failure = new Error('request failed')
// 核对 data、Promise、reject、failure 满足 check-shared-logic 的回归契约，失败即停止验收
await assert.rejects(data(Promise.reject(failure)), error => error === failure)

/** Evaluate selected real page functions with their shared imports and page-specific notices. */
function pageFunctions(source, names, bindings) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const script = parse(source).descriptor.scriptSetup.content
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const nodes = babelParse(script, { sourceType: 'module' }).program.body
    .filter(node => node.type === 'FunctionDeclaration' && names.includes(node.id.name))
  // 核对 nodes、length 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(nodes.length, names.length)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const code = nodes.map(node => script.slice(node.start, node.end)).join('\n')
  // 结束当前分支并向调用方传递结果或错误。
  return new Function(...Object.keys(bindings), `${code}\nreturn {${names.join(',')}}`)(...Object.values(bindings))
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const [page, names] of [
  ['OperationReasonManagement', ['sceneLabel', 'notePolicyLabel', 'statusLabel']],
  ['ContentSafetyOperations', ['actionLabel']]
]) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const translationCalls = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = pageFunctions(read(`../src/views/platform/${page}.vue`), names, {
    translatedValue, t: key => { translationCalls.push(key); return `translated:${key}` }
  })
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const name of names) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const value of [undefined, null, '']) assert.equal(view[name](value), '-')
    // 核对 translationCalls、length 满足 check-shared-logic 的回归契约，失败即停止验收
    assert.equal(translationCalls.length, 0)
    // 核对 view、name 满足 check-shared-logic 的回归契约，失败即停止验收
    assert.match(view[name]('active'), /^translated:/)
    // 同步 translationCalls.length 的阶段状态，使后续读取反映本次处理结果
    translationCalls.length = 0
    // 同步 checked 的阶段状态，使后续读取反映本次处理结果
    checked += 5
  }
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const page of ['OrganizationManagement', 'QuotaGovernance']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const notices = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const source = read(`../src/views/governance/${page}.vue`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = pageFunctions(source, ['operationReasonPayload'], {
    buildOperationReasonPayload: operationReasonPayload, t: key => key,
    ElMessage: { warning: message => notices.push(message) }
  })
  // 核对 view、operationReasonPayload、operationReasonCode 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(view.operationReasonPayload({ operationReasonCode: '' }), null)
  // 核对 notices、pop 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.match(notices.pop(), /operationReasonRequired$/)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const form = { operationReasonCode: 'manual_correction', note: '  explanation  ', notePolicy: 'required' }
  // 核对 view、operationReasonPayload、form 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(view.operationReasonPayload(form), { operation_reason_code: 'manual_correction', note: 'explanation' })
  // 同步 form.note 的阶段状态，使后续读取反映本次处理结果
  form.note = ' '
  // 核对 view、operationReasonPayload、form 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(view.operationReasonPayload(form), null)
  // 核对 notices、pop 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.match(notices.pop(), /noteRequired$/)
  // 同步 form.note 的阶段状态，使后续读取反映本次处理结果
  form.note = 'private text'
  // 通过 setReasonPolicy 完成 check-shared-logic 此阶段的边界操作
  setReasonPolicy(form, { note_policy: 'forbidden' })
  // 核对 form、note 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(form.note, '')
  // 核对 view、operationReasonPayload、form 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(view.operationReasonPayload(form), { operation_reason_code: 'manual_correction' })
  // 通过 setReasonPolicy 完成 check-shared-logic 此阶段的边界操作
  setReasonPolicy(form, null)
  // 核对 form、notePolicy 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(form.notePolicy, 'optional')
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 8
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const organization = pageFunctions(read('../src/views/governance/OrganizationManagement.vue'), ['validatedAmount'], {
  normalizeDecimalInput, parseScaled, t: key => key, ElMessage: { warning() {} }
})
// 核对 organization、validatedAmount 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(organization.validatedAmount('0.000000000001'), '0.000000000001')
// 核对 organization、validatedAmount 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(organization.validatedAmount('0.0000000000009'), null)

/** Instantiate the actual setup function and capture its unmount hooks. */
function setupPage(path, props, bindings) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const unmount = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const source = read(path)
  // 通过 validateComponent 完成 check-shared-logic 此阶段的边界操作
  validateComponent(source, path)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const component = compileSetup(source, path, {
    useI18n: () => ({ t: key => key }), onMounted() {},
    onBeforeUnmount: callback => unmount.push(callback), ...bindings
  })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = effectScope()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = scope.run(() => component.setup(props, { expose() {}, emit() {} }))
  // 结束当前分支并向调用方传递结果或错误。
  return { view, close: () => { unmount.forEach(callback => callback()); scope.stop() } }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const roleAuth = reactive({ role: 'admin', isAdmin: false, isEnterpriseOwner: false, isDepartmentAdmin: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const dialog = setupPage('../src/views/platform/UserDialog.vue', {
  userForm: {}, authStore: roleAuth, enterpriseList: [], departmentList: []
}, { LazyRemoteSelect: {}, NumericInput: {}, RoleSelect: {}, assignableRoleValues, createEnterSubmitHandler })
// 遍历当前集合，逐项更新页面状态或输出。
for (const role of [...fixture.roles, '__proto__', 'toString']) {
  // 同步 roleAuth.role 的阶段状态，使后续读取反映本次处理结果
  roleAuth.role = role
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const expected = fixture.creatable_roles[role] || []
  // 核对 creatableRoleValues、role 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(creatableRoleValues(role), Array.isArray(expected) ? expected : [])
  // 核对 dialog、view、systemRoleValues、value 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(dialog.view.systemRoleValues.value, Array.isArray(expected) ? expected : [])
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 2
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = JSON.parse(read(`../src/locales/${locale}/common.json`))
  // 核对 roleLabel、key、split、reduce、obj 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(roleLabel(key => key.split('.').reduce((obj, part) => obj[part], messages), 'operations_admin'), messages.roles.operationsAdmin)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let activeLocale = locale
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const rules = createRequiredRules((key, params) => `${activeLocale}:${key}:${params.field}`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let validationError
  // 通过 rules.requiredInputRule('Name').validator 完成 check-shared-logic 此阶段的边界操作
  rules.requiredInputRule('Name').validator(null, '   ', error => { validationError = error })
  // 核对 validationError、message 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.match(validationError.message, new RegExp(`^${locale}:common.pleaseInput`))
  // 通过 rules.requiredInputRule('Name').validator 完成 check-shared-logic 此阶段的边界操作
  rules.requiredInputRule('Name').validator(null, 'ok', error => { validationError = error })
  // 核对 validationError 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(validationError, undefined)
  // 同步 activeLocale 的阶段状态，使后续读取反映本次处理结果
  activeLocale = `${locale}-changed`
  // 核对 rules、requiredSelectRule、message、startsWith、activeLocale 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.ok(rules.requiredSelectRule('Name').message.startsWith(activeLocale))
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 4
}
// 通过 dialog.close 完成 check-shared-logic 此阶段的边界操作
dialog.close()

// 初始化或更新当前状态，供后续渲染和交互使用。
const notice = ElMessage.warning
// 初始化或更新当前状态，供后续渲染和交互使用。
const notices = []
// 同步 ElMessage.warning 的阶段状态，使后续读取反映本次处理结果
ElMessage.warning = message => notices.push(message)
// 统一处理异步操作失败和资源收尾。
try {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  // 登录归属的默认企业不能自动成为业务下拉的选择。
  const admin = reactive({ isAdmin: true, enterpriseId: 1 })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = useEnterpriseScope(admin, key => key)
  // 核对 scope、enterpriseQuery、value 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(scope.enterpriseQuery.value, {})
  // 核对 scope、scopeBody、amount 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(scope.scopeBody({ amount: '1' }), null)
  // 核对 notices、length 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(notices.length, 1)
  // 同步 scope.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
  scope.enterpriseId.value = '7'
  // 核对 scope、scopeBody、enterprise_id 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(scope.scopeBody({ enterprise_id: 99 }), { enterprise_id: 7 })
  // 核对 scope、enterpriseQuery、value 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(scope.enterpriseQuery.value, { enterprise_id: 7 })
  // 通过 scope.resetEnterprise 完成 check-shared-logic 此阶段的边界操作
  scope.resetEnterprise()
  // 核对 scope、enterpriseId、value 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.equal(scope.enterpriseId.value, null)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const costScope = useEnterpriseScope(admin, key => key, { initialEnterpriseId: null })
  // 核对 costScope、selectedScopeParams、page 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(costScope.selectedScopeParams({ page: 2 }), { enterprise_id: null, page: 2 })
  // 同步 costScope.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
  costScope.enterpriseId.value = 8
  // 核对 costScope、selectedScopeParams、enterprise_id 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(costScope.selectedScopeParams({ enterprise_id: 9 }), { enterprise_id: 9 })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const employee = useEnterpriseScope({ isAdmin: false, enterpriseId: 7 }, key => key)
  // 核对 employee、enterpriseQuery、value 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(employee.enterpriseQuery.value, {})
  // 核对 employee、scopeBody、amount 满足 check-shared-logic 的回归契约，失败即停止验收
  assert.deepEqual(employee.scopeBody({ amount: '1' }), { amount: '1' })
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 8
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { ElMessage.warning = notice }

// 初始化或更新当前状态，供后续渲染和交互使用。
const firstCache = new Map(); const secondCache = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const payload = { items: [{ id: 7, display_name: 'Model A' }], total: 1, page: 3 }
// 初始化或更新当前状态，供后续渲染和交互使用。
const loader = cachedOptionLoader(async () => payload, firstCache, collectionOption)
// 核对 loader、page 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(await loader({ page: 3 }), payload)
// 通过 cacheOptions 完成 check-shared-logic 此阶段的边界操作
cacheOptions(secondCache, [{ value: 7, label: 'Model B' }])
// 核对 optionFor、firstCache、label 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(optionFor(firstCache, '7')[0].label, 'Model A')
// 核对 optionFor、secondCache、label 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(optionFor(secondCache, 7)[0].label, 'Model B')
// 核对 optionFor、firstCache 满足 check-shared-logic 的回归契约，失败即停止验收
assert.deepEqual(optionFor(firstCache, 8), [])
// 核对 optionLabel、firstCache 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(optionLabel(firstCache, 8, 'missing'), 'missing')
// 核对 formatPercent 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(formatPercent(null), '--')
// 核对 formatPercent 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(formatPercent(0), '0.00%')
// 核对 formatPercent 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(formatPercent('0.12345'), '12.35%')
// 核对 formatNumber 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(formatNumber(null), '-')
// 核对 formatLocaleDateTime 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(formatLocaleDateTime(null), '--')
// 核对 formatLocaleDateTime 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(formatLocaleDateTime('2026-09-12T00:00:00Z', 'en-US'), new Date('2026-09-12T00:00:00Z').toLocaleString('en-US'))
// 同步 checked 的阶段状态，使后续读取反映本次处理结果
checked += 11

// 定义 deferred 的前端行为与交互边界。
function deferred() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let resolve, reject
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  // 结束当前分支并向调用方传递结果或错误。
  return { promise, resolve, reject }
}
// 定义 queueInto 的前端行为与交互边界。
function queueInto(queue) {
  // 结束当前分支并向调用方传递结果或错误。
  return (...args) => { const pending = deferred(); queue.push({ ...pending, args }); return pending.promise }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const lists = []; const details = []
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = reactive({ isAdmin: true, enterpriseId: 7 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const audit = setupPage('../src/views/platform/RequestAudit.vue', {}, {
  createRequestLifecycle, translatedValue, useAuthStore: () => auth, enterpriseLookup: async () => ({ items: [] }),
  requestAudit: { list: queueInto(lists), detail: queueInto(details) },
  LazyRemoteSelect: {}, PageContainer: {}, AppPagination: {}, RequestAuditDetail: {}, RequestAuditRecording: {}
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const firstRead = audit.view.load()
// 同步 audit.view.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
audit.view.enterpriseId.value = 8
// 初始化或更新当前状态，供后续渲染和交互使用。
const secondRead = audit.view.load()
// 核对 lists、args、enterprise_id 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(lists[1].args[0].enterprise_id, 8)
// 通过 lists[0].resolve 完成 check-shared-logic 此阶段的边界操作
lists[0].resolve({ items: ['old enterprise'] }); await firstRead
// 核对 audit、view、result、value、items 满足 check-shared-logic 的回归契约，失败即停止验收
assert.deepEqual(audit.view.result.value.items, [])
// 核对 audit、view、loading、value 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(audit.view.loading.value, true)
// 通过 lists[1].resolve 完成 check-shared-logic 此阶段的边界操作
lists[1].resolve({ items: ['current enterprise'] }); await secondRead
// 核对 audit、view、result、value、items 满足 check-shared-logic 的回归契约，失败即停止验收
assert.deepEqual(audit.view.result.value.items, ['current enterprise'])
// 核对 audit、view、loading、value 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(audit.view.loading.value, false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const oldDetail = audit.view.showDetail({ id: 'old' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const newDetail = audit.view.showDetail({ id: 'new' })
// 通过 details[1].resolve 完成 check-shared-logic 此阶段的边界操作
details[1].resolve({ id: 'new' }); await newDetail
// 通过 details[0].resolve 完成 check-shared-logic 此阶段的边界操作
details[0].resolve({ id: 'old' }); await oldDetail
// 核对 audit、view、detail、value、id 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(audit.view.detail.value.id, 'new')
// 初始化或更新当前状态，供后续渲染和交互使用。
const unmountedRead = audit.view.load(); audit.close()
// 通过 lists[2].resolve 完成 check-shared-logic 此阶段的边界操作
lists[2].resolve({ items: ['unmounted'] }); await unmountedRead
// 核对 audit、view、result、value、items 满足 check-shared-logic 的回归契约，失败即停止验收
assert.deepEqual(audit.view.result.value.items, [])
// 同步 checked 的阶段状态，使后续读取反映本次处理结果
checked += 7

// 初始化或更新当前状态，供后续渲染和交互使用。
const reviews = []; const reviewProps = reactive({ enterpriseId: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const review = setupPage('../src/views/platform/ContentSafetyReviewUsage.vue', reviewProps, {
  createRequestLifecycle, translatedValue, watch() {}, contentSafety: { reviewUsage: queueInto(reviews) },
  AppPagination: {}, NumericInput: {}, validateNumericFields, ElMessage
})
// 同步 reviewProps.enterpriseId 的阶段状态，使后续读取反映本次处理结果
reviewProps.enterpriseId = 7
// 初始化或更新当前状态，供后续渲染和交互使用。
const reviewRead = review.view.load()
// 同步 reviewProps.enterpriseId 的阶段状态，使后续读取反映本次处理结果
reviewProps.enterpriseId = null
// 通过 review.view.load 完成 check-shared-logic 此阶段的边界操作
await review.view.load()
// 通过 reviews[0].resolve 完成 check-shared-logic 此阶段的边界操作
reviews[0].resolve({ items: ['stale'], summary: { calls: 9 } }); await reviewRead
// 核对 review、view、result、value 满足 check-shared-logic 的回归契约，失败即停止验收
assert.deepEqual(review.view.result.value, { items: [], summary: {} })
// 核对 review、view、loading、value 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(review.view.loading.value, false)
// 同步 reviewProps.enterpriseId 的阶段状态，使后续读取反映本次处理结果
reviewProps.enterpriseId = 8
// 初始化或更新当前状态，供后续渲染和交互使用。
const failedRead = review.view.load()
// 通过 reviews[1].reject 完成 check-shared-logic 此阶段的边界操作
reviews[1].reject(failure)
// 核对 failedRead 满足 check-shared-logic 的回归契约，失败即停止验收
await assert.rejects(failedRead, error => error === failure)
// 核对 review、view、loading、value 满足 check-shared-logic 的回归契约，失败即停止验收
assert.equal(review.view.loading.value, false)
// 通过 review.close 完成 check-shared-logic 此阶段的边界操作
review.close()
// 同步 checked 的阶段状态，使后续读取反映本次处理结果
checked += 4
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${checked} shared logic checks passed, including real Vue role forms, amount/reason callers and stale-response races.`)

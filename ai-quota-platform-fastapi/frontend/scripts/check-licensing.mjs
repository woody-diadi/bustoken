/** P2 页面行为校验：真正的 Vue 响应式、SFC setup 和 API 组装，传输使用隔离替身。 */
// 不启动业务服务，也不把浏览器缓存或假验签结果当作服务器权益。
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as vue from 'vue'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
// 复用 ../src/router/navigation.js 的正式接口，避免在本模块复制其实现
import { applicationRoutes, canAccessNavigation } from '../src/router/navigation.js'

// 只替换模块依赖，执行的函数体来自实际生产源码与 Vue SFC 编译结果。
async function evaluate(source, imports) {
  // 逐项处理 imports，限定本轮处理的输入范围
  for (const [original, replacement] of imports) {
    // 核对 source、includes、original 满足 check-licensing 的回归契约，失败即停止验收
    assert.ok(source.includes(original), `Missing dependency anchor: ${original}`)
    // 同步 source 的阶段状态，使后续读取反映本次处理结果
    source = source.replace(original, replacement)
  }
  // 将 Buffer、from、source、toString 交还调用方，结束本次处理路径
  return import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
}

/** 为真实异步页面请求提供可控制的顺序。 */
function deferred() {
  // 只有测试传输等待，不修改生产动作的时间或签名校验。
  let resolve, reject
  // 经 Promise 准备 promise，供后续回归核对使用
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  // 将 promise、resolve、reject 交还调用方，结束本次处理路径
  return { promise, resolve, reject }
}

// Vue watch 真实响应账号切换，管理员角色不能自行把未授权动作设为可用。
const auth = vue.reactive({ token: 'account-a', user: { id: 1 }, isAdmin: true })
// 经 deferred 准备 first，供后续回归核对使用；经 deferred 准备 second，供后续回归核对使用；经 deferred 准备 failing，供后续回归核对使用
const first = deferred(), second = deferred(), failing = deferred()
// 固定 pending 的成员与顺序，使后续处理有明确输入范围
const pending = [first, second, failing]
// 同步 globalThis.licensingTest 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest = {
  vue, auth, i18n: { t: (key) => key },
  api: { capabilities: () => pending.shift().promise }, messages: [], emitted: []
}
// 经 evaluate 准备 composable，供后续回归核对使用
const composable = await evaluate(readFileSync('src/composables/useLicensingCapabilities.js', 'utf8'), [
  ["import { ref, watch } from 'vue'", 'const { ref, watch } = globalThis.licensingTest.vue'],
  ["import { useI18n } from 'vue-i18n'", 'const useI18n = () => globalThis.licensingTest.i18n'],
  ["import { useAuthStore } from '../stores/auth'", 'const useAuthStore = () => globalThis.licensingTest.auth'],
  ["import { licensingApi } from '../api/licensing'", 'const licensingApi = globalThis.licensingTest.api']
])
// 经 vue.effectScope 准备 scope，供后续回归核对使用
const scope = vue.effectScope()
// 经 scope.run 准备 capabilities，供后续回归核对使用
const capabilities = scope.run(() => composable.useLicensingCapabilities())
// 核对 capabilities、allowed 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.allowed('reports.delivery_automation'), false)
// 初始检查不展示黄色拒绝提示；按钮仍保持原来的准入状态。
assert.equal(capabilities.notice('reports.delivery_automation'), '')
// 同步 auth.token 的阶段状态，使后续读取反映本次处理结果
auth.token = 'account-b'
// 同步 auth.user.id 的阶段状态，使后续读取反映本次处理结果
auth.user.id = 2
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 通过 second.resolve 完成 check-licensing 此阶段的边界操作
second.resolve({ actions: { 'reports.delivery_automation': { allowed: true } } })
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await second.promise
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 核对 capabilities、allowed 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.allowed('reports.delivery_automation'), true)
// 通过 first.resolve 完成 check-licensing 此阶段的边界操作
first.resolve({ actions: { 'reports.delivery_automation': { allowed: false } } })
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await first.promise
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 核对 capabilities、allowed 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.allowed('reports.delivery_automation'), true, 'Old account response must not replace new rights')
// 核对 capabilities、allowed 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.allowed('unknown.component'), false)
// 经 capabilities.refresh 准备 refresh，供后续回归核对使用
const refresh = capabilities.refresh()
// 核对 capabilities、notice 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.notice('reports.delivery_automation'), '')
// 通过 failing.reject 完成 check-licensing 此阶段的边界操作
failing.reject(new Error('isolated transport failure'))
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await refresh
// 核对 capabilities、allowed 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.allowed('reports.delivery_automation'), false, 'Failed refresh must not retain prior rights')
// 核对 capabilities、reason 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.reason('reports.delivery_automation'), 'licensing.reasons.LICENSE_CHECK_UNAVAILABLE')
// 核对 capabilities、notice 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.notice('reports.delivery_automation'), 'licensing.reasons.LICENSE_CHECK_UNAVAILABLE')
// 匿名状态不能请求需要认证的能力接口，避免登录页陷入刷新/重新登录循环。
let anonymousCalls = 0
// 同步 globalThis.licensingTest.api.capabilities 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.api.capabilities = async () => { anonymousCalls++; return { actions: {} } }
// 同步 auth.token 的阶段状态，使后续读取反映本次处理结果
auth.token = ''
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 通过 capabilities.refresh 完成 check-licensing 此阶段的边界操作
await capabilities.refresh()
// 核对 anonymousCalls 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(anonymousCalls, 0)
// 核对 capabilities、ensure 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(await capabilities.ensure('integrations.sso'), false)
// 登录后操作检查读取当前结果；同账号从授权到失效立即收回动作资格。
auth.token = 'account-c'
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 同步 globalThis.licensingTest.api.capabilities 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.api.capabilities = async () => ({ actions: { 'integrations.sso': { allowed: true } } })
// 核对 capabilities、ensure 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(await capabilities.ensure('integrations.sso'), true)
// 同步 globalThis.licensingTest.api.capabilities 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.api.capabilities = async () => ({ actions: { 'integrations.sso': { allowed: false, reason_code: 'LICENSE_EXPIRED' } } })
// 核对 capabilities、ensure 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(await capabilities.ensure('integrations.sso'), false)
// 核对 capabilities、reason 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.reason('integrations.sso'), 'licensing.reasons.LICENSE_EXPIRED')
// 核对 capabilities、notice 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.notice('integrations.sso'), 'licensing.reasons.LICENSE_EXPIRED')
// 同一账号的两次并发刷新不能使旧检查结果放行新的业务操作。
globalThis.licensingTest.api.capabilities = async () => ({ actions: { 'integrations.sso': { allowed: true } } })
// 核对 capabilities、ensure 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(await capabilities.ensure('integrations.sso'), true)
// 经 deferred 准备 oldCheck，供后续回归核对使用；经 deferred 准备 currentCheck，供后续回归核对使用
const oldCheck = deferred(), currentCheck = deferred()
// 固定 concurrent 的成员与顺序，使后续处理有明确输入范围
const concurrent = [oldCheck, currentCheck]
// 同步 globalThis.licensingTest.api.capabilities 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.api.capabilities = () => concurrent.shift().promise
// 经 capabilities.ensure 准备 oldOperation，供后续回归核对使用
const oldOperation = capabilities.ensure('integrations.sso')
// 经 capabilities.refresh 准备 currentRefresh，供后续回归核对使用
const currentRefresh = capabilities.refresh()
// 通过 oldCheck.resolve 完成 check-licensing 此阶段的边界操作
oldCheck.resolve({ actions: { 'integrations.sso': { allowed: true } } })
// 核对 oldOperation 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(await oldOperation, false)
// 核对 capabilities、reason 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.reason('integrations.sso'), 'licensing.checking')
// 通过 currentCheck.resolve 完成 check-licensing 此阶段的边界操作
currentCheck.resolve({ actions: { 'integrations.sso': { allowed: false, reason_code: 'LICENSE_EXPIRED' } } })
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await currentRefresh
// 核对 capabilities、allowed 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(capabilities.allowed('integrations.sso'), false)
// 通过 scope.stop 完成 check-licensing 此阶段的边界操作
scope.stop()

// 页面用 computed 控制按钮、watch 清理旧数据，必须在响应到达前建立真实订阅。
const actions = [
  'integrations.sso', 'integrations.oa_offboarding', 'workflow.approval_templates',
  'audit.compliance', 'reports.delivery_automation', 'operations.sla',
  'branding.customization', 'security.content_safety'
]
// 固定 granted 的成员与顺序，使后续处理有明确输入范围
const granted = { actions: Object.fromEntries(actions.map(action => [action, { allowed: true }])) }
// 固定 requests 的成员与顺序，使后续处理有明确输入范围
const requests = []
// 同步 globalThis.licensingTest.api.capabilities 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.api.capabilities = () => {
  // 经 deferred 准备 request，供后续回归核对使用
  const request = deferred()
  // 经 requests.push 累积本轮成员，让后续处理使用完整列表
  requests.push(request)
  // 将 request、promise 交还调用方，结束本次处理路径
  return request.promise
}
// 同步 auth.token 的阶段状态，使后续读取反映本次处理结果
auth.token = 'reactive-account-a'
// 同步 auth.user.id 的阶段状态，使后续读取反映本次处理结果
auth.user.id = 41
// 经 vue.effectScope 准备 reactiveScope，供后续回归核对使用
const reactiveScope = vue.effectScope()
// 经 reactiveScope.run 准备 reactiveGate，供后续回归核对使用
const reactiveGate = reactiveScope.run(() => composable.useLicensingCapabilities())
// 经 actions.map 准备 buttonStates，供后续回归核对使用
const buttonStates = actions.map(action => vue.computed(() => reactiveGate.allowed(action)))
// 固定 availabilityChanges 的成员与顺序，使后续处理有明确输入范围
const availabilityChanges = []
// 通过 reactiveScope.run 完成 check-licensing 此阶段的边界操作
reactiveScope.run(() => vue.watch(
  () => reactiveGate.allowed('workflow.approval_templates'),
  allowed => availabilityChanges.push(allowed),
  { flush: 'sync' }
))
// 为 assertButtons 固定可复用的处理边界，调用时再执行函数体
const assertButtons = (allowed, message) => {
  // 核对 buttonStates、map、state、value 满足 check-licensing 的回归契约，失败即停止验收
  assert.deepEqual(buttonStates.map(state => state.value), actions.map(() => allowed), message)
}
// 定义异步函数 resolveCapabilities，接收 request, result = granted
async function resolveCapabilities(request, result = granted) {
  // 通过 request.resolve 完成 check-licensing 此阶段的边界操作
  request.resolve(result)
  // 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
  await request.promise
  // 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
  await vue.nextTick()
}
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(false, 'Buttons start disabled while the initial capability request is pending')
// 通过 resolveCapabilities 完成 check-licensing 此阶段的边界操作
await resolveCapabilities(requests.shift())
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(true, 'Authorized responses must enable computed button states without another auth change')
// 核对 availabilityChanges 满足 check-licensing 的回归契约，失败即停止验收
assert.deepEqual(availabilityChanges, [true], 'Page watchers must observe initial authorization')

// 同会话刷新保留界面；撤权或失败必须使 computed/watch 同步撤回操作资格。
const revoked = reactiveGate.refresh()
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(true, 'Same-session checks must not temporarily disable authorized buttons')
// 通过 resolveCapabilities 完成 check-licensing 此阶段的边界操作
await resolveCapabilities(requests.shift(), { actions: {} })
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await revoked
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(false, 'Revocation must update every computed button state')
// 经 reactiveGate.refresh 准备 recovered，供后续回归核对使用
const recovered = reactiveGate.refresh()
// 通过 resolveCapabilities 完成 check-licensing 此阶段的边界操作
await resolveCapabilities(requests.shift())
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await recovered
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(true, 'A later successful check must restore computed button states')
// 经 reactiveGate.refresh 准备 failed，供后续回归核对使用
const failed = reactiveGate.refresh()
// 通过 requests.shift().reject 完成 check-licensing 此阶段的边界操作
requests.shift().reject(new Error('isolated capability failure'))
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await failed
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(false, 'Failed checks must withdraw computed permissions')
// 核对 availabilityChanges 满足 check-licensing 的回归契约，失败即停止验收
assert.deepEqual(availabilityChanges, [true, false, true, false])

// 用户 ID 和 Token 分别变化时，在异步 watch 执行前也不能借用旧会话权益。
for (const changeIdentity of [() => { auth.user.id = 42 }, () => { auth.token = 'reactive-account-b' }]) {
  // 经 reactiveGate.refresh 准备 restored，供后续回归核对使用
  const restored = reactiveGate.refresh()
  // 通过 resolveCapabilities 完成 check-licensing 此阶段的边界操作
  await resolveCapabilities(requests.shift())
  // 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
  await restored
  // 通过 assertButtons 完成 check-licensing 此阶段的边界操作
  assertButtons(true)
  // 通过 changeIdentity 完成 check-licensing 此阶段的边界操作
  changeIdentity()
  // 通过 assertButtons 完成 check-licensing 此阶段的边界操作
  assertButtons(false, 'Identity changes must invalidate computed permissions synchronously')
  // 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
  await vue.nextTick()
  // 通过 resolveCapabilities 完成 check-licensing 此阶段的边界操作
  await resolveCapabilities(requests.shift())
  // 通过 assertButtons 完成 check-licensing 此阶段的边界操作
  assertButtons(true, 'The new identity must become reactive after its own authorized response')
}
// 经 reactiveGate.refresh 准备 beforeLogout，供后续回归核对使用
const beforeLogout = reactiveGate.refresh()
// 经 requests.shift 准备 lateResponse，供后续回归核对使用
const lateResponse = requests.shift()
// 同步 auth.token 的阶段状态，使后续读取反映本次处理结果
auth.token = ''
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(false, 'Logout must immediately revoke computed permissions')
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 核对 requests、length 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(requests.length, 0, 'Logout must not issue an authenticated capability request')
// 通过 resolveCapabilities 完成 check-licensing 此阶段的边界操作
await resolveCapabilities(lateResponse)
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await beforeLogout
// 通过 assertButtons 完成 check-licensing 此阶段的边界操作
assertButtons(false, 'Late authorized responses must not restore a logged-out session')
// 通过 reactiveScope.stop 完成 check-licensing 此阶段的边界操作
reactiveScope.stop()

// SFC 编译覆盖新管理组件和已有操作入口，确保模板/脚本有效。
const views = [
  'src/components/LicensingNotice.vue', 'src/views/platform/LicensingManagement.vue',
  'src/views/platform/LicensingImport.vue', 'src/views/platform/UserManagement.vue',
  'src/views/platform/UserDialog.vue', 'src/views/platform/DomainManagement.vue',
  'src/components/BrandEditor.vue', 'src/views/platform/AuditCompliancePanel.vue',
  'src/views/platform/ContentSafetyOperations.vue',
  'src/views/analytics/SlaOperations.vue'
]
// 逐项处理 views，限定本轮处理的输入范围
for (const file of views) {
  // 经 parse 准备 parsed，供后续回归核对使用
  const parsed = parse(readFileSync(file, 'utf8'), { filename: file })
  // 核对 parsed、errors 满足 check-licensing 的回归契约，失败即停止验收
  assert.deepEqual(parsed.errors, [], file)
  // 通过 compileScript 完成 check-licensing 此阶段的边界操作
  compileScript(parsed.descriptor, { id: file })
  // 经 compileTemplate 准备 template，供后续回归核对使用
  const template = compileTemplate({ source: parsed.descriptor.template.content, filename: file, id: file })
  // 核对 template、errors 满足 check-licensing 的回归契约，失败即停止验收
  assert.deepEqual(template.errors, [], file)
}

// 管理页要展示后端实际用于新模型准入的同名 capability，不能退化为只展示组件目录。
const management = readFileSync('src/views/platform/LicensingManagement.vue', 'utf8')
// 核对 management 满足 check-licensing 的回归契约，失败即停止验收
assert.match(management, /model\.inference/)
// 经 JSON.parse 准备 locale，供后续回归核对使用
const locale = JSON.parse(readFileSync('src/locales/zh-CN/licensing.json', 'utf8'))
// 核对 locale、licensing、enforcementScope 满足 check-licensing 的回归契约，失败即停止验收
assert.match(locale.licensing.enforcementScope, /新模型请求/)

// 实际 import 组件 setup 供测试调用，只有消息、国际化和 HTTP 传输被替换。
const descriptor = parse(readFileSync('src/views/platform/LicensingImport.vue', 'utf8')).descriptor
// 保存 script 的阶段状态，供 check-licensing 后续判断与输出使用
const script = compileScript(descriptor, { id: 'licensing-import-behavior' }).content
// 经 deferred 准备 previewRequest，供后续回归核对使用
const previewRequest = deferred()
// 同一正文也可能遇到版本刷新，按真实异步顺序检查旧预览不能恢复确认。
const versionRequest = deferred()
// 固定 previews 的成员与顺序，使后续处理有明确输入范围
const previews = [previewRequest, versionRequest]
// 同步 globalThis.licensingTest.api 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.api = { preview: () => previews.shift().promise, import: async () => { throw new Error('state conflict') } }
// 经 evaluate 准备 component，供后续回归核对使用
const component = await evaluate(script, [
  ["import { computed, ref, watch } from 'vue'", 'const { computed, ref, watch } = globalThis.licensingTest.vue'],
  ["import { useI18n } from 'vue-i18n'", 'const useI18n = () => globalThis.licensingTest.i18n'],
  ["import { ElMessage } from 'element-plus'", 'const ElMessage = { warning: (...args) => globalThis.licensingTest.messages.push(args), error: (...args) => globalThis.licensingTest.messages.push(args), success: () => {} }'],
  ["import { licensingApi } from '../../api/licensing'", 'const licensingApi = globalThis.licensingTest.api'],
  ["import { formatDateTime } from '../../utils/dateTime'", 'const formatDateTime = (value) => value']
])
// 经 vue.effectScope 准备 importScope，供后续回归核对使用
const importScope = vue.effectScope()
// props 使用实际响应式对象，状态刷新必须触发组件的失效逻辑。
const formProps = vue.reactive({ initialized: true, installationVersion: 1 })
// 经 importScope.run 准备 setup，供后续回归核对使用
const setup = importScope.run(() => component.default.setup(
  formProps,
  { expose: () => {}, emit: (...event) => globalThis.licensingTest.emitted.push(event) }
))
// 同步 setup.document.value 的阶段状态，使后续读取反映本次处理结果
setup.document.value = 'first document'
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 经 setup.previewDocument 准备 previewing，供后续回归核对使用
const previewing = setup.previewDocument()
// 同步 setup.document.value 的阶段状态，使后续读取反映本次处理结果
setup.document.value = 'second document'
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 通过 previewRequest.resolve 完成 check-licensing 此阶段的边界操作
previewRequest.resolve({ installation_version: 1, preview_hash: 'a'.repeat(64) })
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await previewing
// 核对 setup、preview、value 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(setup.preview.value, null, 'Late preview cannot approve edited content')
// 正文未改但部署版本已变化，迟到响应同样必须丢弃。
const previewingOldVersion = setup.previewDocument()
// 同步 formProps.installationVersion 的阶段状态，使后续读取反映本次处理结果
formProps.installationVersion = 2
// 通过 vue.nextTick 完成 check-licensing 此阶段的边界操作
await vue.nextTick()
// 通过 versionRequest.resolve 完成 check-licensing 此阶段的边界操作
versionRequest.resolve({ installation_version: 1, preview_hash: 'a'.repeat(64) })
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
await previewingOldVersion
// 核对 setup、preview、value 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(setup.preview.value, null, 'Late preview cannot approve an older installation version')
// 同步 setup.preview.value 的阶段状态，使后续读取反映本次处理结果
setup.preview.value = { installation_version: 2, preview_hash: 'a'.repeat(64) }
// 同步 setup.confirmed.value 的阶段状态，使后续读取反映本次处理结果
setup.confirmed.value = true
// 通过 setup.importDocument 完成 check-licensing 此阶段的边界操作
await setup.importDocument()
// 核对 setup、preview、value 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(setup.preview.value, null)
// 核对 setup、confirmed、value 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(setup.confirmed.value, false)
// 核对 globalThis、licensingTest、emitted 满足 check-licensing 的回归契约，失败即停止验收
assert.deepEqual(globalThis.licensingTest.emitted, [], 'Failed import cannot report success')
// 过大文件不会读取正文，失败选择也撤销旧正文，不误导用户预览上一份文件。
await setup.readFile({ target: { value: 'oversized.json', files: [{ size: 64001, arrayBuffer: () => assert.fail('Unexpected oversized read') }] } })
// 核对 setup、document、value 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(setup.document.value, '')
// 通过 importScope.stop 完成 check-licensing 此阶段的边界操作
importScope.stop()

// 实际 API 模块只组装完整文件和服务端预览标识，不在浏览器扩大组件或人数。
const calls = []
// 同步 globalThis.licensingTest.request 的阶段状态，使后续读取反映本次处理结果
globalThis.licensingTest.request = {
  get: async (...args) => { calls.push(['GET', ...args]); return { data: {} } },
  post: async (...args) => { calls.push(['POST', ...args]); return { data: {} } }
}
// 经 evaluate 准备 apiModule，供后续回归核对使用
const apiModule = await evaluate(readFileSync('src/api/licensing.js', 'utf8'), [
  ["import request from '../utils/request'", 'const request = globalThis.licensingTest.request'],
  ["import { data } from './client'", 'const data = (promise) => promise.then(result => result.data)']
])
// 通过 apiModule.licensingApi.capabilities 完成 check-licensing 此阶段的边界操作
await apiModule.licensingApi.capabilities()
// 通过 apiModule.licensingApi.import 完成 check-licensing 此阶段的边界操作
await apiModule.licensingApi.import('full signed document', { installation_version: 8, preview_hash: 'b'.repeat(64) })
// 核对 calls 满足 check-licensing 的回归契约，失败即停止验收
assert.deepEqual(calls, [['GET', '/licensing/capabilities'], ['POST', '/licensing/import', {
  document: 'full signed document', expected_version: 8, preview_hash: 'b'.repeat(64)
}]])
// 许可管理与恢复对管理员始终可达，其他角色不会得到跨企业人数页面。
const route = applicationRoutes.find(item => item.path === '/licensing')
// 核对 route 满足 check-licensing 的回归契约，失败即停止验收
assert.ok(route)
// 核对 canAccessNavigation、route、role、custom_role_id、custom_permissions 满足 check-licensing 的回归契约，失败即停止验收
assert.equal(canAccessNavigation(route, { role: 'admin', custom_role_id: 9, custom_permissions: [] }), true)
// 逐项处理 ，限定本轮处理的输入范围
for (const role of ['enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee']) {
  // 核对 canAccessNavigation、route、role 满足 check-licensing 的回归契约，失败即停止验收
  assert.equal(canAccessNavigation(route, { role }), false)
}
// 在 check-licensing 此阶段完成表达式求值，保留其声明的副作用
delete globalThis.licensingTest
// 通过 console.log 输出此处的诊断或检查结果
console.log('Licensing UI passed: reactive computed/watch gates, initial grants, revocation, recovery, identity changes, logout, stale responses, import boundaries and SFC compilation.')

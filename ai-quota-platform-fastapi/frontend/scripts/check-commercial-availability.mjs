/** 执行八个商业组件的真实页面入口，验证前置授权与必要恢复通路。 */
// AST 提取只替换依赖，不改写被测业务函数；网络和弹窗均使用隔离替身。
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, ref } from 'vue'
// 复用 ../src/views/platform/domainManagementSchemas.js 的正式接口，避免在本模块复制其实现
import { schemas } from '../src/views/platform/domainManagementSchemas.js'

/** 装配生产声明，避免维护一份与页面行为脱节的测试实现。 */
function entrypoints(file, names, bindings) {
  // 经 parse 准备 { descriptor }，供后续回归核对使用
  const { descriptor } = parse(readFileSync(file, 'utf8'))
  // 保存 source 的阶段状态，供 check-commercial-availability 后续判断与输出使用
  const source = descriptor.scriptSetup.content
  // 保存 nodes 的阶段状态，供 check-commercial-availability 后续判断与输出使用
  const nodes = babelParse(source, { sourceType: 'module' }).program.body
  // 明确选择真实函数和箭头声明，不依赖空白或注释的正则匹配。
  const declarations = names.map(name => {
    // 经 nodes.find 准备 node，供后续回归核对使用
    const node = nodes.find(node => node.id?.name === name || node.declarations?.some(item => item.id.name === name))
    // 核对 node 满足 check-commercial-availability 的回归契约，失败即停止验收
    assert.ok(node, `${file}: ${name}`)
    // 将 source、slice、node、start、end 交还调用方，结束本次处理路径
    return source.slice(node.start, node.end)
  })
  // 将 Function、Object、keys、bindings、declarations 交还调用方，结束本次处理路径
  return new Function(...Object.keys(bindings), `${declarations.join('\n')}\nreturn { ${names.join(',')} }`)(...Object.values(bindings))
}

// 所有管理角色均有操作权限，确保断言验证的是组件准入而非角色意外拦截。
const messages = [], calls = []
// 为 t 固定可复用的处理边界，调用时再执行函数体
const t = key => key
// 固定 ElMessage 的成员与顺序，使后续处理有明确输入范围
const ElMessage = { warning: value => messages.push(value), error: value => messages.push(value), success: () => {} }
// 固定 ElMessageBox 的成员与顺序，使后续处理有明确输入范围
const ElMessageBox = { confirm: async () => {} }
// 将 stale 纳入响应式状态，使界面跟随其变化更新
const stale = ref(true)
// 保存 checks 的阶段状态，供 check-commercial-availability 后续判断与输出使用
let checks = 0
// 固定 gate 的成员与顺序，使后续处理有明确输入范围
const gate = {
  allowed: () => stale.value,
  reason: () => 'LICENSE_COMPONENT_NOT_AUTHORIZED',
  refresh: async () => { checks++; stale.value = false },
  ensure: async () => { checks++; stale.value = false; return false },
}
// 为 forbidden 固定可复用的处理边界，调用时再执行函数体
const forbidden = async () => assert.fail('Unlicensed action reached the business API')

// 匿名发现使用服务端显式返回的可用状态。
let outcome = { code: 200, data: { providers: [], availability: 'not_authorized' } }
// 同步 globalThis.availabilityTransport 的阶段状态，使后续读取反映本次处理结果
globalThis.availabilityTransport = {
  get: async (url, options) => {
    // 核对 url 满足 check-commercial-availability 的回归契约，失败即停止验收
    assert.equal(url, '/auth/sso/providers')
    // 核对 options、skipErrorMessage 满足 check-commercial-availability 的回归契约，失败即停止验收
    assert.equal(options.skipErrorMessage, true)
    // 根据 outcome、Error 区分处理路径，只推进当前适用的逻辑
    if (outcome instanceof Error) throw outcome
    // 将 outcome 交还调用方，结束本次处理路径
    return outcome
  },
}
// 经 readFileSync('src/api/auth.js', 'utf8').replace 准备 authSource，供后续回归核对使用
const authSource = readFileSync('src/api/auth.js', 'utf8').replace("import request from '@/utils/request'", 'const request = globalThis.availabilityTransport')
// 经 import 准备 authApi，供后续回归核对使用
const authApi = await import(`data:text/javascript;base64,${Buffer.from(authSource).toString('base64')}`)
// 将 oauthProviders 纳入响应式状态，使界面跟随其变化更新；将 oauthLoadingId 纳入响应式状态，使界面跟随其变化更新
const oauthProviders = ref([]), oauthLoadingId = ref(null)
// 经 entrypoints 准备 login，供后续回归核对使用
const login = entrypoints('src/views/core/Login.vue', ['loadOAuthProviders', 'startOAuthLogin'], {
  discoverSsoProviders: authApi.discoverSsoProviders, startSsoLogin: forbidden,
  oauthProviders, oauthLoadingId, brandingStore: { loadSsoBrand: forbidden }, ElMessage, t,
})
// 按 visit 的循环边界推进，逐轮完成本阶段处理
for (let visit = 0; visit < 3; visit++) await login.loadOAuthProviders()
// 核对 oauthProviders、value 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(oauthProviders.value, [])
// 核对 messages 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(messages, [], 'Repeated community login visits must stay quiet')
// 与许可证失效、普通权限拒绝和服务故障分开，不能仅按 HTTP 403 判断。
const rejected = (status, reason) => Object.assign(new Error(reason), { response: { status, data: { message: reason, data: { reason_code: reason } } } })
// 通过 login.startOAuthLogin 完成 check-commercial-availability 此阶段的边界操作
await login.startOAuthLogin({ id: 9, code: 'old-provider' })
// 核对 messages、length 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.equal(messages.length, 0)
// 逐项处理 ，限定本轮处理的输入范围
for (const [status, reason] of [[403, 'LICENSE_COMPONENT_NOT_AUTHORIZED'], [403, 'LICENSE_EXPIRED'], [403, 'AUTH_PERMISSION_DENIED'], [503, 'LICENSE_CHECK_UNAVAILABLE'], [500, 'COMMON_SERVER_ERROR']]) {
  // 同步 outcome 的阶段状态，使后续读取反映本次处理结果
  outcome = rejected(status, reason)
  // 通过 login.loadOAuthProviders 完成 check-commercial-availability 此阶段的边界操作
  await login.loadOAuthProviders()
  // 核对 messages、at 满足 check-commercial-availability 的回归契约，失败即停止验收
  assert.equal(messages.at(-1), reason)
}
// 核对 messages、length 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.equal(messages.length, 5, 'Each real discovery failure must be shown once')
// 在 check-commercial-availability 此阶段完成表达式求值，保留其声明的副作用
delete globalThis.availabilityTransport
// SSO 发现故障不会阻止密码表单；已绑定 2FA 仍进入二次验证而非完成登录。
const challengeToken = ref('')
// 经 entrypoints 准备 password，供后续回归核对使用
const password = entrypoints('src/views/core/Login.vue', ['handleLogin'], {
  loading: ref(false), formRef: ref({ validate: async () => true }),
  loginForm: { username: 'local-user', password: 'test-password' }, challengeToken, ElMessage, t,
  authStore: { login: async () => ({ code: 200, data: { two_factor_required: true, challenge_token: 'local-2fa' } }) },
  finishLogin: forbidden,
})
// 通过 password.handleLogin 完成 check-commercial-availability 此阶段的边界操作
await password.handleLogin()
// 核对 challengeToken、value 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.equal(challengeToken.value, 'local-2fa')

// SSO/OA 配置与自动分发共用资源编辑器，逐项验证新建拦截与停用/暂停保留。
for (const [resource, action, inactive] of [
  ['sso-configs', 'integrations.sso', { enabled: false }],
  ['oa-configs', 'integrations.oa_offboarding', { is_active: false }],
  ['export-schedules', 'reports.delivery_automation', { status: 'paused' }],
]) {
  // 将 editingId 纳入响应式状态，使界面跟随其变化更新；将 original 纳入响应式状态，使界面跟随其变化更新
  const editingId = ref(null), original = ref({ enabled: true, is_active: true })
  // 将 jsonPayload 纳入响应式状态，使界面跟随其变化更新
  const jsonPayload = ref(JSON.stringify({ enterprise_id: 10 }))
  // 经 entrypoints 准备 view，供后续回归核对使用
  const view = entrypoints('src/views/platform/DomainManagement.vue', ['save', 'remove'], {
    editorMode: ref('json'), validateNumericForm: () => true, jsonPayload,
    resourceLicenseAction: ref(resource === 'export-schedules' ? null : action), activeResource: ref(resource),
    editingId, editingResourceSnapshot: original, licenseGate: gate, deliveryAction: () => action,
    saving: ref(false), dialogVisible: ref(true), ElMessage, ElMessageBox, t, load: async () => {},
    management: { create: forbidden, update: async (...args) => calls.push(args),
      remove: resource === 'export-schedules' ? async (...args) => calls.push(args) : forbidden },
  })
  // 同步 stale.value 的阶段状态，使后续读取反映本次处理结果
  stale.value = true
  // 保存 before 的阶段状态，供 check-commercial-availability 后续判断与输出使用
  const before = checks
  // 通过 view.save 完成 check-commercial-availability 此阶段的边界操作
  await view.save()
  // 核对 checks 满足 check-commercial-availability 的回归契约，失败即停止验收
  assert.equal(checks, before + 1, `${resource} must refresh authorization before saving`)
  // 停用不能夹带新配置；恢复路径仅提交实际停用字段。
  editingId.value = 1
  // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
  jsonPayload.value = JSON.stringify(inactive)
  // 通过 view.save 完成 check-commercial-availability 此阶段的边界操作
  await view.save()
  // 核对 calls、at 满足 check-commercial-availability 的回归契约，失败即停止验收
  assert.deepEqual(calls.at(-1), [resource, 1, inactive])
  // 配置删除需要当前权益，撤销报表日程不要求组件授权。
  stale.value = true
  // 通过 view.remove 完成 check-commercial-availability 此阶段的边界操作
  await view.remove({ id: 1 })
  // 根据 resource 区分处理路径，只推进当前适用的逻辑
  if (resource === 'export-schedules') assert.deepEqual(calls.at(-1), [resource, 1])
}
// 经 schemas['sso-configs'].fields.find 准备 switchField，供后续回归核对使用
const switchField = schemas['sso-configs'].fields.find(field => field.path === 'require_two_factor')
// 核对 switchField、type 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.equal(switchField.type, 'switch')
// 核对 switchField、default 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.equal(switchField.default, true)

// 自定义审批新增与重新启用被阻止，既有模板停用继续调用业务入口。
const approvals = entrypoints('src/views/platform/ApprovalManagement.vue', ['ensureTemplates', 'showCreateTemplate', 'submitCreate', 'toggleTemplate', 'toggleWorkflow'], {
  licenseGate: gate, ElMessage, ElMessageBox, t, canManageTemplate: () => true,
  request: { put: async (...args) => { calls.push(args); return { code: 200 } } },
})
// 同步 stale.value 的阶段状态，使后续读取反映本次处理结果
stale.value = true
// 通过 approvals.showCreateTemplate 完成 check-commercial-availability 此阶段的边界操作
await approvals.showCreateTemplate()
// 通过 approvals.submitCreate 完成 check-commercial-availability 此阶段的边界操作
await approvals.submitCreate()
// 通过 approvals.toggleTemplate 完成 check-commercial-availability 此阶段的边界操作
await approvals.toggleTemplate({ id: 2 }, true)
// 通过 approvals.toggleWorkflow 完成 check-commercial-availability 此阶段的边界操作
await approvals.toggleWorkflow({ code: 'flow' }, true)
// 通过 approvals.toggleTemplate 完成 check-commercial-availability 此阶段的边界操作
await approvals.toggleTemplate({ id: 2, is_active: true }, false)
// 核对 calls、at 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(calls.at(-1), ['/approval/templates/2/toggle', { is_active: false }])
// 通过 approvals.toggleWorkflow 完成 check-commercial-availability 此阶段的边界操作
await approvals.toggleWorkflow({ code: 'flow', enabled: true }, false)
// 核对 calls、at 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(calls.at(-1), ['/approval/workflows/flow/toggle', { is_active: false }])

// SLA 初始化与整体刷新只读取事件和已受理报告；分页、探测、新报告不能沿用旧授权。
const sla = entrypoints('src/views/analytics/SlaOperations.vue', ['loadAll', 'loadHealth', 'runProbe', 'submitReport'], {
  licenseGate: gate, ElMessage, t, loading: ref(false), error: ref(''),
  slaOperations: { accountHealth: forbidden, createProbe: forbidden, createReport: forbidden },
  loadSummaryAndTrends: forbidden, loadEvents: async () => calls.push('events'), loadReports: async () => calls.push('reports'),
})
// 同步 stale.value 的阶段状态，使后续读取反映本次处理结果
stale.value = true
// 通过 sla.loadAll 完成 check-commercial-availability 此阶段的边界操作
await sla.loadAll()
// 核对 calls、slice 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(calls.slice(-2), ['events', 'reports'])
// 通过 sla.loadHealth 完成 check-commercial-availability 此阶段的边界操作
await sla.loadHealth()
// 通过 sla.runProbe 完成 check-commercial-availability 此阶段的边界操作
await sla.runProbe('provider_account', 1)
// 逐项处理 ，限定本轮处理的输入范围
for (const mode of ['preview', 'generate', 'schedule']) await sla.submitReport(mode)

// 合规摘要与新任务需授权；轮询已有任务和报告继续读取历史接口。
const compliance = entrypoints('src/views/platform/AuditCompliancePanel.vue', ['fetchSummary', 'submitVerification', 'retryVerification', 'submitReport', 'fetchVerifications', 'fetchReports'], {
  licenseGate: gate, complianceAllowed: computed(() => gate.allowed()), canLaunch: computed(() => gate.allowed()),
  summary: ref(null), summaryLoading: ref(false), ElMessage, t,
  verificationLoading: ref(false), verificationPage: ref(1), verificationPageSize: ref(20), verifications: ref([]), verificationTotal: ref(0),
  reportLoading: ref(false), reportPage: ref(1), reportPageSize: ref(20), reports: ref([]), reportTotal: ref(0),
  auditCompliance: {
    summary: forbidden, createVerification: forbidden, retryVerification: forbidden, createReport: forbidden,
    listVerifications: async () => { calls.push('verifications'); return { items: [] } },
    listReports: async () => { calls.push('compliance-reports'); return { items: [] } },
  },
})
// 通过 compliance.fetchSummary 完成 check-commercial-availability 此阶段的边界操作
await compliance.fetchSummary()
// 通过 compliance.submitVerification 完成 check-commercial-availability 此阶段的边界操作
await compliance.submitVerification()
// 通过 compliance.retryVerification 完成 check-commercial-availability 此阶段的边界操作
await compliance.retryVerification({ id: 1 })
// 通过 compliance.submitReport 完成 check-commercial-availability 此阶段的边界操作
await compliance.submitReport()
// 通过 compliance.fetchVerifications 完成 check-commercial-availability 此阶段的边界操作
await compliance.fetchVerifications()
// 通过 compliance.fetchReports 完成 check-commercial-availability 此阶段的边界操作
await compliance.fetchReports()
// 核对 calls、slice 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(calls.slice(-2), ['verifications', 'compliance-reports'])

// 并发摘要晚到不能覆盖更新后的结果；卸载期间完成的授权检查也不能产生新分析。
let finishOldSummary
// 经 Promise 准备 oldSummary，供后续回归核对使用
const oldSummary = new Promise(resolve => { finishOldSummary = resolve })
// 将 summaryValue 纳入响应式状态，使界面跟随其变化更新
const summaryValue = ref(null)
// 保存 summaries 的阶段状态，供 check-commercial-availability 后续判断与输出使用
let summaries = 0
// 固定 summaryBindings 的成员与顺序，使后续处理有明确输入范围
const summaryBindings = {
  licenseGate: { ensure: async () => true }, complianceAllowed: ref(true), mounted: true,
  summaryGeneration: 0, summary: summaryValue, summaryLoading: ref(false), ElMessage, t,
  auditCompliance: { summary: async () => ++summaries === 1 ? oldSummary : { total_logs: 2 } },
}
// 经 entrypoints 准备 summaryView，供后续回归核对使用
const summaryView = entrypoints('src/views/platform/AuditCompliancePanel.vue', ['fetchSummary'], summaryBindings)
// 经 summaryView.fetchSummary 准备 oldLoad，供后续回归核对使用
const oldLoad = summaryView.fetchSummary()
// 通过 Promise.resolve 完成 check-commercial-availability 此阶段的边界操作
await Promise.resolve()
// 通过 summaryView.fetchSummary 完成 check-commercial-availability 此阶段的边界操作
await summaryView.fetchSummary()
// 通过 finishOldSummary 完成 check-commercial-availability 此阶段的边界操作
finishOldSummary({ total_logs: 1 })
// 在 check-commercial-availability 此阶段完成表达式求值，保留其声明的副作用
await oldLoad
// 核对 summaryValue、value 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(summaryValue.value, { total_logs: 2 })
// 经 entrypoints 准备 unmounted，供后续回归核对使用
const unmounted = entrypoints('src/views/platform/AuditCompliancePanel.vue', ['fetchSummary'], {
  ...summaryBindings, mounted: false, auditCompliance: { summary: forbidden },
})
// 通过 unmounted.fetchSummary 完成 check-commercial-availability 此阶段的边界操作
await unmounted.fetchSummary()

// 品牌编辑、上传、发布、版本切换与 DNS 验证均为商业操作；恢复默认始终可用。
const brand = entrypoints('src/components/BrandEditor.vue', ['save', 'upload', 'publish', 'rollback', 'createBrandDomain', 'showVerification', 'restore'], {
  licenseGate: gate, brandingAllowed: computed(() => gate.allowed()), ElMessage, ElMessageBox, t,
  branding: { restoreDefault: async () => calls.push('restore-brand') }, props: { enterpriseId: 10 },
  changeVersion: (_action, send) => send(), snapshot: { profile: { revision: 1 } }, hydrate: () => {}, load: async () => {}, runtimeBrand: { loadAuthenticatedBrand: async () => {} },
})
// 逐项处理 ，限定本轮处理的输入范围
for (const name of ['save', 'upload', 'publish', 'rollback', 'createBrandDomain', 'showVerification']) {
  // 同步 stale.value 的阶段状态，使后续读取反映本次处理结果
  stale.value = true
  // 通过 brand[name] 完成 check-commercial-availability 此阶段的边界操作
  await brand[name]({ id: 1 })
}
// 通过 brand.restore 完成 check-commercial-availability 此阶段的边界操作
await brand.restore()
// 核对 calls、at 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.equal(calls.at(-1), 'restore-brand')

// 内容安全新配置与外部诊断均需授权；应急回滚和缓存恢复不被授权检查阻断。
const content = entrypoints('src/views/platform/ContentSafetyOperations.vue', ['saveDraft', 'publishDraft', 'runTextPreview', 'runFilePreview', 'diagnose', 'saveCredential', 'rollback', 'refreshCache'], {
  auth: { isAdmin: false }, licenseGate: gate, contentSafetyAllowed: computed(() => gate.allowed()), ElMessage, ElMessageBox, t,
  scopedBody: body => body, state: { active_version: 1 }, workspaceReady: ref(true), refreshingCache: ref(false),
  runScoped: async (_key, fn) => fn(() => true),
  contentSafety: { rollback: async () => calls.push('restore-safety'), refreshCache: async () => calls.push('refresh-safety') },
})
// 逐项处理 ，限定本轮处理的输入范围
for (const name of ['saveDraft', 'publishDraft', 'runTextPreview', 'runFilePreview', 'diagnose', 'saveCredential']) {
  // 同步 stale.value 的阶段状态，使后续读取反映本次处理结果
  stale.value = true
  // 通过 content[name] 完成 check-commercial-availability 此阶段的边界操作
  await content[name]({ id: 1 })
}
// 通过 content.rollback 完成 check-commercial-availability 此阶段的边界操作
await content.rollback({ version: 1 })
// 通过 content.refreshCache 完成 check-commercial-availability 此阶段的边界操作
await content.refreshCache()
// 核对 calls、slice 满足 check-commercial-availability 的回归契约，失败即停止验收
assert.deepEqual(calls.slice(-2), ['restore-safety', 'refresh-safety'])
// 通过 console.log 输出此处的诊断或检查结果
console.log('Eight commercial components passed: anonymous SSO, precise failures, fresh operation checks, history and recovery boundaries, SSO 2FA switch.')

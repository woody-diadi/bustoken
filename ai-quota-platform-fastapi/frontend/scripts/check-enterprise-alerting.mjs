/** Execute alert policy dialogs with real Vue proxies for both management roles. */
// Compile the production component; only its HTTP and UI dependencies are isolated.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, effectScope, isReactive, ref } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// API JSON becomes reactive after loadAll, including nested setting arrays.
const filename = 'src/views/alerting/AlertManagement.vue'
// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync(new URL(`../${filename}`, import.meta.url), 'utf8')
// 通过 validateComponent 完成 check-enterprise-alerting 此阶段的边界操作
validateComponent(source, filename)
// 固定 template 的成员与顺序，使后续处理有明确输入范围
const template = {
  code: 'business_quota', name: 'Quota warning', default_severity: 'warning',
  default_settings: { threshold: 80, scope_types: ['enterprise', 'department'] },
  setting_fields: [{ key: 'threshold' }, { key: 'scope_types' }],
}

// Admin supplies an explicit tenant; an enterprise owner relies on server-side identity scope.
for (const role of ['enterprise_owner', 'admin']) {
  // 固定 auth 的成员与顺序，使后续处理有明确输入范围
  const auth = { isAdmin: role === 'admin', enterpriseId: 7, enterpriseName: 'Test enterprise' }
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 messages 的成员与顺序，使后续处理有明确输入范围
  const calls = [], messages = []
  // 固定 existing 的成员与顺序，使后续处理有明确输入范围
  const existing = {
    id: 41, enterprise_id: 7, scenario_code: template.code, name: 'Existing policy',
    severity: 'critical', cooldown_seconds: 300, notify_on_recovery: true, enabled: true,
    settings: { threshold: 90, scope_types: ['department'], retired_setting: 'ignored' },
    recipients: [{ channel_type: 'in_app', user_id: 12 }],
  }
  // Fresh plain JSON simulates each HTTP response without sharing state between roles.
  const copy = value => JSON.parse(JSON.stringify(value))
  // 为 capture 固定可复用的处理边界，调用时再执行函数体
  const capture = (kind, body, id) => calls.push({ kind, body: copy(body), id })
  // 固定 imports 的成员与顺序，使后续处理有明确输入范围
  const imports = {
    Refresh: {}, Plus: {}, LazyRemoteSelect: {}, DateTimeText: {}, EmptyState: {}, PageContainer: {}, TableToolbar: {},
    useAuthStore: () => auth, useI18n: () => ({ t: key => key }),
    useEnterpriseScope: () => ({ enterpriseId: ref(7), enterpriseQuery: computed(() => auth.isAdmin ? { enterprise_id: 7 } : {}) }),
    enterpriseLookup: async () => ({ items: [{ value: 7, label: 'Test enterprise' }] }),
    ElMessage: Object.fromEntries(['warning', 'error', 'success'].map(kind => [kind, text => messages.push({ kind, text })])),
    ElMessageBox: { confirm: async () => {} }, getErrorMessage: error => error.message,
    management: { list: async () => ({ items: [] }) },
    enterpriseAlerts: {
      scenarios: async () => ({ items: [copy(template)] }),
      policies: async () => ({ items: [copy(existing)] }),
      recipientCandidates: async () => ({ items: [{ id: 12, username: 'Recipient', email_configured: false }] }),
      events: async () => ({ items: [] }),
      createPolicy: async body => capture('create', body),
      updatePolicy: async (id, body) => capture('update', body, id),
    },
    // 定义方法 onMounted，由调用方按声明参数触发
    onMounted() {},
  }
  // 经 effectScope 准备 scope，供后续回归核对使用
  const scope = effectScope()
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 compileSetup 准备 component，供后续回归核对使用
    const component = compileSetup(source, filename, imports)
    // 经 scope.run 准备 view，供后续回归核对使用
    const view = scope.run(() => component.setup({}, { expose() {} }))
    // 通过 view.loadAll 完成 check-enterprise-alerting 此阶段的边界操作
    await view.loadAll()
    // 核对 view、loadError、value 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(view.loadError.value, '')
    // 核对 isReactive、view、scenarios、value、default_settings 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(isReactive(view.scenarios.value[0].default_settings), true)

    // Opening a template must succeed, and editing/cancelling must not mutate its defaults.
    view.openTemplate(view.scenarios.value[0])
    // 核对 view、policyDialog、value 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(view.policyDialog.value, true)
    // 经 view.policyForm.settings.scope_types.push 累积本轮成员，让后续处理使用完整列表
    view.policyForm.settings.scope_types.push('project')
    // 同步 view.policyForm.settings.threshold 的阶段状态，使后续读取反映本次处理结果
    view.policyForm.settings.threshold = 95
    // 核对 view、scenarios、value、default_settings 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.deepEqual(view.scenarios.value[0].default_settings, template.default_settings)
    // 同步 view.policyDialog.value 的阶段状态，使后续读取反映本次处理结果
    view.policyDialog.value = false
    // 通过 view.openTemplate 完成 check-enterprise-alerting 此阶段的边界操作
    view.openTemplate(view.scenarios.value[0])
    // 核对 view、policyForm、settings 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.deepEqual(view.policyForm.settings, template.default_settings)

    // Saving an enabled in-app policy preserves recipients and the role's tenant boundary.
    view.policyForm.name = `${role} policy`
    // 同步 view.policyForm.enabled 的阶段状态，使后续读取反映本次处理结果
    view.policyForm.enabled = true
    // 同步 view.policyForm.in_app_user_ids 的阶段状态，使后续读取反映本次处理结果
    view.policyForm.in_app_user_ids = [12]
    // 通过 view.savePolicy 完成 check-enterprise-alerting 此阶段的边界操作
    await view.savePolicy()
    // 核对 calls、length 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls.length, 1)
    // 核对 calls、kind 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls[0].kind, 'create')
    // 核对 calls、body、enterprise_id 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls[0].body.enterprise_id, auth.isAdmin ? 7 : undefined)
    // 核对 calls、body、recipients 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.deepEqual(calls[0].body.recipients, [{ channel_type: 'in_app', user_ids: [12] }])
    // 核对 view、policyDialog、value 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(view.policyDialog.value, false)

    // Existing nested settings are proxies too; reopening must discard cancelled local edits.
    const row = view.policies.value[0]
    // 核对 isReactive、row、settings、scope_types 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(isReactive(row.settings.scope_types), true)
    // 通过 view.openPolicy 完成 check-enterprise-alerting 此阶段的边界操作
    view.openPolicy(row)
    // 核对 view、policyDialog、value 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(view.policyDialog.value, true)
    // 核对 view、policyForm、settings、retired_setting 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(view.policyForm.settings.retired_setting, undefined)
    // 经 view.policyForm.settings.scope_types.push 累积本轮成员，让后续处理使用完整列表
    view.policyForm.settings.scope_types.push('project')
    // 核对 row、settings、scope_types 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.deepEqual(row.settings.scope_types, ['department'])
    // 通过 view.openPolicy 完成 check-enterprise-alerting 此阶段的边界操作
    view.openPolicy(row)
    // 核对 view、policyForm、settings、scope_types 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.deepEqual(view.policyForm.settings.scope_types, ['department'])
    // 同步 view.policyForm.settings.threshold 的阶段状态，使后续读取反映本次处理结果
    view.policyForm.settings.threshold = 95
    // 通过 view.savePolicy 完成 check-enterprise-alerting 此阶段的边界操作
    await view.savePolicy()
    // 核对 calls、length 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls.length, 2)
    // 核对 calls、kind 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls[1].kind, 'update')
    // 核对 calls、id 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls[1].id, 41)
    // 核对 calls、body、settings、threshold 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls[1].body.settings.threshold, 95)
    // 核对 calls、body、enterprise_id 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(calls[1].body.enterprise_id, auth.isAdmin ? 7 : undefined)
    // 核对 messages、some、item、kind 满足 check-enterprise-alerting 的回归契约，失败即停止验收
    assert.equal(messages.some(item => item.kind !== 'success'), false)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // Dispose watchers even when a regression throws before a dialog is opened.
    scope.stop()
  }
}

// The aggregate smoke runner automatically discovers this executable regression.
console.log('Enterprise alert dialogs passed: owner/admin create, edit, save, tenant scope and nested settings isolation.')

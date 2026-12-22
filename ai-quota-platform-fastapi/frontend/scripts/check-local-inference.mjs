/** 检查本地推理控制中心的页面、API、网络策略和清理契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { createSSRApp, defineComponent, effectScope, h } from 'vue'
// 复用 ../src/utils/formRules.js 的正式接口，避免在本模块复制其实现
import { createRequiredRules } from '../src/utils/formRules.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, compileSetup, validateComponent } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
/** 读取本地推理 smoke 检查所需的前端源码文件。 */
const read = (path) => readFileSync(resolve(root, path), 'utf-8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = read('src/views/supply/SupplyManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const panel = read('src/views/supply/LocalInferencePanel.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = read('src/api/supply.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zh = read('src/locales/zh-CN/local_inference.json')
// 初始化或更新当前状态，供后续渲染和交互使用。
const en = read('src/locales/en/local_inference.json')

// 核对 page 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(page, /LocalInferencePanel/)
// 核对 page 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(page, /name="local-inference"/)
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'localInferenceProviders',
  'diagnoseLocalInferenceAccount',
  'syncLocalInferenceProvider',
  'localInferenceModelMatrix',
  'updateLocalInferenceModelBinding',
  'testLocalInference'
]) assert.match(api, new RegExp(token))
// 遍历当前集合，逐项更新页面状态或输出。
for (const token of [
  'diagnosticResult',
  'syncResult',
  'pending_review',
  'protocol_mismatch',
  'networkPolicy',
  'max_output_tokens'
]) assert.match(panel, new RegExp(token))
// 核对 panel 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(panel, /ref="wizardProviderFormRef"[^>]*:rules="wizardProviderRules"/)
// 核对 panel 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(panel, /ref="wizardAccountFormRef"[^>]*:rules="wizardAccountRules"/)
// 核对 panel 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(panel, /prop="api_key"/)
// 核对 panel 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(panel, /wizardAccountFormRef\.value\.validate\(\)/)
// 核对 panel、indexOf 满足 check-local-inference 的回归契约，失败即停止验收
assert.ok(panel.indexOf('wizardAccountFormRef.value.validate()') < panel.indexOf('supply.createLocalInferenceAccount'), 'wizard validation must run before local account creation')
// 核对 page、panel、api 满足 check-local-inference 的回归契约，失败即停止验收
assert.doesNotMatch(page + panel + api, /enterprise\/local-llm|LocalLLM/)
// 核对 zh 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(zh, /本地推理/)
// 核对 en 满足 check-local-inference 的回归契约，失败即停止验收
assert.match(en, /Local Inference/)

// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/supply/LocalInferencePanel.vue'
// 通过 validateComponent 完成 check-local-inference 此阶段的边界操作
validateComponent(panel, filename)
// 初始化或更新当前状态，供后续渲染和交互使用。
const wrapper = defineComponent({ setup: (_props, { slots }) => () => h('div', slots.default?.()) })
// 初始化或更新当前状态，供后续渲染和交互使用。
const hidden = defineComponent({ setup: () => () => null })

/** Keep the actual setup and templates; replace only external UI and API dependencies. */
function bindings(isAdmin, messages, calls) {
  // 结束当前分支并向调用方传递结果或错误。
  return {
    createRequiredRules,
    useRouter: () => ({ push(destination) { calls.push(destination) } }),
    createLookupLoader: () => async () => ({ items: [] }),
    LazyRemoteSelect: hidden,
    useAuthStore: () => ({ isAdmin, enterpriseId: isAdmin ? null : 7 }),
    useI18n: () => ({ t: key => key.split('.').reduce((value, part) => value?.[part], messages) || key }),
    supply: {
      createLocalInferenceNetworkPolicy: async body => { calls.push(body); return { id: 21, ...body } },
      localInferenceNetworkPolicies: async () => ({ items: [{ id: 21, enterprise_id: 7, scope: 'enterprise', status: 'active' }] }),
    },
    ElMessage: { success() {}, error(error) { throw new Error(error) } }, ElMessageBox: {},
    getErrorMessage: error => error.message, Delete: hidden, Edit: hidden, Plus: hidden,
    AppPagination: hidden, DateTimeText: hidden, EmptyState: hidden, TableToolbar: wrapper,
  }
}

/** Expose injected imports as setup bindings so the real template keeps its normal binding metadata. */
function renderableSource(source) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const script = parse(source).descriptor.scriptSetup.content
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let injected = script
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const imports = babelParse(script, { sourceType: 'module' }).program.body
    .filter(node => node.type === 'ImportDeclaration' && node.source.value !== 'vue')
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const node of imports.toReversed()) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const names = node.specifiers.map(item => item.local.name).join(', ')
    // 同步 injected 的阶段状态，使后续读取反映本次处理结果
    injected = injected.slice(0, node.start) + `const { ${names} } = injectedBindings` + injected.slice(node.end)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return source.replace(script, injected)
}

/** Render visible dialogs and preserve the disabled/value attributes used by real controls. */
function control(name) {
  // 结束当前分支并向调用方传递结果或错误。
  return defineComponent({
    props: ['modelValue', 'title', 'label', 'disabled', 'value'],
    setup: (props, { slots }) => () => {
      // 根据当前状态选择对应的界面或交互分支。
      if (name === 'el-table' || (['el-dialog', 'el-drawer'].includes(name) && !props.modelValue)) return null
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const tag = ({ 'el-button': 'button', 'el-select': 'select', 'el-option': 'option' })[name] || 'div'
      // 结束当前分支并向调用方传递结果或错误。
      return h(tag, { disabled: props.disabled, value: props.value }, [props.label, slots.default?.(), slots.footer?.()])
    },
  })
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const uiSource = renderableSource(panel)
// 遍历当前集合，逐项更新页面状态或输出。
for (const messages of [JSON.parse(zh), JSON.parse(en)]) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const [isAdmin, canConfigure] of [[false, true], [true, true], [false, false]]) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const calls = []
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const injectedBindings = bindings(isAdmin, messages, calls)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const component = compileComponent(uiSource, filename, { bindings: { injectedBindings } })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const app = createSSRApp(component, { enterpriseId: 7, canConfigure })
    // 通过 app.directive 完成 check-local-inference 此阶段的边界操作
    app.directive('loading', {})
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const controls = [...new Set([...panel.matchAll(/<(el-[\w-]+)/g)].map(match => match[1]))]
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const name of controls) app.component(name, control(name))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const html = await renderToString(app)
    // 核对 html、includes、messages、localInference、networkPolicies 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(html.includes(messages.localInference.networkPolicies), canConfigure, 'policy entry follows supply management rights')
    // 根据当前状态选择对应的界面或交互分支。
    if (!canConfigure) continue

    // 初始化或更新当前状态，供后续渲染和交互使用。
    const setup = compileSetup(panel, filename, { ...injectedBindings, onMounted() {}, onBeforeUnmount() {} })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const scope = effectScope()
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const props = { enterpriseId: 7, canConfigure }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const view = scope.run(() => setup.setup(props, { expose() {} }))
    // 通过 view.openPolicyDialog 完成 check-local-inference 此阶段的边界操作
    view.openPolicyDialog()
    // 核对 view、policyForm、scope 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.policyForm.scope, 'enterprise')
    // 同步 view.policyForm.name 的阶段状态，使后续读取反映本次处理结果
    view.policyForm.name = 'Tenant node'
    // 同步 view.policyForm.cidrs 的阶段状态，使后续读取反映本次处理结果
    view.policyForm.cidrs = '10.0.0.5/32'
    // 通过 view.savePolicy 完成 check-local-inference 此阶段的边界操作
    await view.savePolicy()
    // 核对 calls、enterprise_id 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls[0].enterprise_id, 7)
    // 核对 calls、scope 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls[0].scope, 'enterprise')
    // 核对 view、usablePolicies、value、map、item 满足 check-local-inference 的回归契约，失败即停止验收
    assert.deepEqual(view.usablePolicies.value.map(item => item.id), [21])
    // 通过 scope.stop 完成 check-local-inference 此阶段的边界操作
    scope.stop()

    // Open the existing dialog before SSR so its scope choices are actually rendered.
    const openSource = uiSource.replace('const policyVisible = ref(false)', 'const policyVisible = ref(true)')
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const dialogApp = createSSRApp(compileComponent(openSource, filename, { bindings: { injectedBindings } }), props)
    // 通过 dialogApp.directive 完成 check-local-inference 此阶段的边界操作
    dialogApp.directive('loading', {})
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const name of controls) dialogApp.component(name, control(name))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const dialogHtml = await renderToString(dialogApp)
    // 核对 dialogHtml 满足 check-local-inference 的回归契约，失败即停止验收
    assert.match(dialogHtml, /<option[^>]*value="enterprise"/)
    // 核对 test、dialogHtml 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(/<option[^>]*value="system"/.test(dialogHtml), isAdmin, 'only admins can choose system policies')
    // 核对 test、dialogHtml 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(/<select disabled/.test(dialogHtml), !isAdmin, 'owners are locked to enterprise scope')
  }
}
// Run the real wizard setup through partial saves, retries, and existing-provider registration.
for (const [isAdmin, providerScope, existing, providerEnterpriseId] of [
  [false, 'enterprise', false, 7], [false, 'enterprise', true, 7],
  [true, 'enterprise', true, 8], [true, 'system', false, null],
]) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const calls = { policies: [], provider: [], account: [], diagnose: [], sync: [], errors: [] }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const provider = { id: 31, enterprise_id: providerEnterpriseId, scope: providerScope, provider_type: 'ollama', name: 'Ollama', code: 'ollama' }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const deps = bindings(isAdmin, JSON.parse(en), [])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let rejectAccount = true
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let rejectDiagnosis = true
  // 同步 deps.ElMessage.error 的阶段状态，使后续读取反映本次处理结果
  deps.ElMessage.error = message => calls.errors.push(message)
  // 通过 Object.assign 完成 check-local-inference 此阶段的边界操作
  Object.assign(deps.supply, {
    createLocalInferenceProvider: async body => { calls.provider.push(body); return provider },
    createAccountPool: async () => { throw new Error('Registration must not force routing before cost setup') },
    createLocalInferenceAccount: async (id, body) => {
      // 经 calls.account.push 累积本轮成员，让后续处理使用完整列表
      calls.account.push({ id, body })
      // 根据当前状态选择对应的界面或交互分支。
      if (rejectAccount) throw new Error('Node registration failed')
      // 结束当前分支并向调用方传递结果或错误。
      return { id: 41, enterprise_id: providerEnterpriseId, provider_id: provider.id }
    },
    diagnoseLocalInferenceAccount: async (id, params) => {
      // 经 calls.diagnose.push 累积本轮成员，让后续处理使用完整列表
      calls.diagnose.push({ id, params })
      // 根据当前状态选择对应的界面或交互分支。
      if (rejectDiagnosis) throw new Error('Connection interrupted')
      // 结束当前分支并向调用方传递结果或错误。
      return { stages: [{ stage: 'protocol', status: 'passed' }], result: { status: 'healthy', safe_message: 'Connected' } }
    },
    syncLocalInferenceAccount: async (id, params) => { calls.sync.push({ id, params }); return { id: 51, status: 'queued' } },
    localInferenceNetworkPolicies: async params => { calls.policies.push(params); return { items: [
      { id: 21, enterprise_id: 7, scope: 'enterprise', status: 'active' },
      { id: 22, enterprise_id: 8, scope: 'enterprise', status: 'active' },
      { id: 23, enterprise_id: null, scope: 'system', status: 'active' },
      { id: 24, enterprise_id: providerEnterpriseId, scope: providerScope, status: 'disabled' },
    ].filter(item => !params.enterprise_id || item.scope === 'system' || item.enterprise_id === params.enterprise_id) } },
  })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let cleanup
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const setup = compileSetup(panel, filename, { ...deps, onMounted() {}, onBeforeUnmount(fn) { cleanup = fn } })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = effectScope()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = scope.run(() => setup.setup({ enterpriseId: 7, canConfigure: true }, { expose() {} }))
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (existing) view.openNodeWizard(provider)
    // 根据当前状态选择对应的界面或交互分支。
    else { view.openWizard(); Object.assign(view.wizard, provider); view.wizardStep.value = 1 }
    // 通过 Promise.resolve 完成 check-local-inference 此阶段的边界操作
    await Promise.resolve()
    // 核对 calls、policies 满足 check-local-inference 的回归契约，失败即停止验收
    assert.deepEqual(calls.policies[0], { enterprise_id: existing ? providerEnterpriseId || undefined : 7 })
    // 核对 view、usablePolicies、value、map、item 满足 check-local-inference 的回归契约，失败即停止验收
    assert.deepEqual(view.usablePolicies.value.map(item => item.id), [providerScope === 'system' ? 23 : providerEnterpriseId === 8 ? 22 : 21])
    // 同步 view.wizardAccountFormRef.value 的阶段状态，使后续读取反映本次处理结果
    view.wizardAccountFormRef.value = { validate: async () => false }
    // 通过 view.createAndDiagnose 完成 check-local-inference 此阶段的边界操作
    await view.createAndDiagnose()
    // 核对 calls、account、length 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.account.length, 0, 'invalid forms must not create nodes')
    // 核对 calls、provider、length 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.provider.length, 0, 'invalid forms must not create providers')
    // 同步 view.wizardAccountFormRef.value 的阶段状态，使后续读取反映本次处理结果
    view.wizardAccountFormRef.value = { validate: async () => true }
    // 通过 Object.assign 完成 check-local-inference 此阶段的边界操作
    Object.assign(view.wizard, { endpoint: 'http://127.0.0.1:11434', account_label: 'Local node', network_policy_id: view.usablePolicies.value[0].id })
    // 通过 Promise.all 完成 check-local-inference 此阶段的边界操作
    await Promise.all([view.createAndDiagnose(), view.createAndDiagnose()])
    // 核对 calls、account、length 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.account.length, 1, 'concurrent clicks must not duplicate requests')
    // 核对 view、errorTitle、value 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.errorTitle.value, JSON.parse(en).localInference.createFailed)
    // 核对 view、wizardStep、value 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.wizardStep.value, 1, 'registration failures keep the editable node step')
    // 同步 rejectAccount 的阶段状态，使后续读取反映本次处理结果
    rejectAccount = false
    // 通过 view.createAndDiagnose 完成 check-local-inference 此阶段的边界操作
    await view.createAndDiagnose()
    // 核对 calls、provider、length 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.provider.length, existing ? 0 : 1, 'retry must reuse the saved provider')
    // 核对 calls、account、length 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.account.length, 2)
    // 核对 calls、account、id 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.account[1].id, provider.id)
    // 核对 calls、account、body、enterprise_id 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.account[1].body.enterprise_id, providerEnterpriseId || undefined)
    // 核对 Object、hasOwn、calls、account、body 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(Object.hasOwn(calls.account[1].body, 'initial_pool_id'), false, 'node registration is independent of pool entry')
    // 核对 view、wizardStep、value 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.wizardStep.value, 2, 'saved nodes advance even when diagnosis fails')
    // 核对 view、errorTitle、value 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.errorTitle.value, JSON.parse(en).localInference.diagnosisFailed)
    // 同步 rejectDiagnosis 的阶段状态，使后续读取反映本次处理结果
    rejectDiagnosis = false
    // 通过 view.diagnoseCreatedAccount 完成 check-local-inference 此阶段的边界操作
    await view.diagnoseCreatedAccount()
    // 核对 view、diagnosticResult、value、status 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.diagnosticResult.value.status, 'healthy')
    // 核对 view、errorMessage、value 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(view.errorMessage.value, '')
    // 核对 calls、account、length 满足 check-local-inference 的回归契约，失败即停止验收
    assert.equal(calls.account.length, 2, 'diagnostic retry must not create another node')
    // 核对 calls、diagnose、map、call、params 满足 check-local-inference 的回归契约，失败即停止验收
    assert.deepEqual(calls.diagnose.map(call => call.params), [{ enterprise_id: providerEnterpriseId || undefined }, { enterprise_id: providerEnterpriseId || undefined }])
    // 通过 view.startWizardSync 完成 check-local-inference 此阶段的边界操作
    await view.startWizardSync()
    // 核对 calls、sync 满足 check-local-inference 的回归契约，失败即停止验收
    assert.deepEqual(calls.sync, [{ id: 41, params: { enterprise_id: providerEnterpriseId || undefined } }])
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { cleanup(); scope.stop() }
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Local inference smoke passed: unified supply UI, diagnostics, matrix, sync and restricted test.')
// 通过 console.log 输出此处的诊断或检查结果
console.log('Network policy permissions passed: bilingual owner/admin/read-only UI, enterprise saves and refreshed choices.')
// 通过 console.log 输出此处的诊断或检查结果
console.log('Node registration passed: validation, duplicate prevention, partial-save recovery, diagnostic retry and scoped sync.')

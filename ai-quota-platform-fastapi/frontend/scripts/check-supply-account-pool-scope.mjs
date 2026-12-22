/** Execute the account form's default-pool selection and lazy lookup under each scope. */
import assert from 'node:assert/strict'
// F10 提交门禁使用实际校验器，保留原有权限和竞态验收。
import { validateNumericFields } from '../src/utils/numericInput.js'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// SSR 渲染真实表格模板，以实际事件处理器验证跳转和操作栏，而非复制模板逻辑。
import { compile, createSSRApp, effectScope, h, inject, provide } from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 使用真实按钮核对圆形按钮没有空文字插槽造成的图标偏移。
import { ElButton } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import * as icons from '@element-plus/icons-vue'
// 复用 async-validator 的正式接口，避免在本模块复制其实现
import asyncValidator from 'async-validator'
// 复用 ../src/api/types.js 的正式接口，避免在本模块复制其实现
import * as types from '../src/api/types.js'
// Execute the real UTC serializer added at the supply form's API boundary.
import { toUtcIsoString } from '../src/api/client.js'
// 复用 ../src/composables/useEnterpriseScope.js 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../src/composables/useEnterpriseScope.js'
// 复用 ../src/utils/formRules.js 的正式接口，避免在本模块复制其实现
import { createRequiredRules } from '../src/utils/formRules.js'
// 复用 ../src/utils/display.js 的正式接口，避免在本模块复制其实现
import { formatNumber, translatedValue } from '../src/utils/display.js'
// 复用 ../src/utils/errors.js 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../src/utils/errors.js'
// 复用 ../src/utils/quotaPreview.js 的正式接口，避免在本模块复制其实现
import { groupAccountsByProvider } from '../src/utils/quotaPreview.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/supply/SupplyManagement.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const source = readFileSync(new URL(`../${filename}`, import.meta.url), 'utf8')
// 通过 validateComponent 完成 check-supply-account-pool-scope 此阶段的边界操作
validateComponent(source, filename)

/** Keep the real setup and scope composable; only external data and UI components are stubbed. */
function setup(isAdmin, enterpriseId, products = [], language = 'zh-CN', canManage = true) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const calls = [], errors = []
  // 同时加载表单、供应列表和工作区文案，覆盖两种语言下的入口与禁用提示。
  const messages = Object.assign({}, ...['subscriptions', 'runtime', 'workspace', 'common'].map(name => JSON.parse(
    readFileSync(new URL(`../src/locales/${language}/${name}.json`, import.meta.url), 'utf8')
  )))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let empty = false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const list = (source, params) => {
    // 经 calls.push 累积本轮成员，让后续处理使用完整列表
    calls.push({ source, params })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const owner = isAdmin ? params.enterprise_id : enterpriseId
    // 结束当前分支并向调用方传递结果或错误。
    return { items: empty ? [] : [{ id: owner || 1, enterprise_id: owner || null, code: 'default', name: 'DeepSeek 默认池' }] }
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const component = compileSetup(source, filename, {
    ...types, toUtcIsoString, validateNumericFields, useEnterpriseScope, createRequiredRules, formatNumber, translatedValue, groupAccountsByProvider,
    getErrorMessage: errorMessage,
    useRoute: () => ({ query: {} }),
    // 捕获页面真实跳转；只切换供应管理能力，保留只读访问和其他表单依赖。
    useRouter: () => ({ push: route => calls.push({ source: 'navigate', route }), replace() {} }),
    useAuthStore: () => ({ isAdmin, enterpriseId, hasCapability: capability => capability !== 'supply:manage' || canManage }),
    useI18n: () => ({ t: key => key.split('.').reduce((value, part) => value?.[part], messages) || key }),
    supply: {
      accountPools: async params => list('selection', params),
      providerAccounts: async () => ({ items: [] }),
      // 详情接口记录独立账号上下文，供全局列表和切换竞态回归复用真实页面方法。
      quotaWindows: async (id, params) => { calls.push({ source: 'windows', id, params }); return { items: [{ id }] } },
      windowGuardrailPolicies: async (id, params) => { calls.push({ source: 'guardrails', id, params }); return { items: [] } },
      subscriptionProducts: async () => ({ items: products }),
      createProviderAccount: async body => { calls.push({ source: 'create', body }); return { id: 21, ...body } }
    },
    costing: {}, onMounted() {}, enterpriseLookup() {},
    createLookupLoader: (resource, params) => async extra => {
      // 核对 resource 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(resource, 'accountPools')
      // 结束当前分支并向调用方传递结果或错误。
      return list('lookup', { ...params(), ...extra })
    },
    ElMessage: { warning: error => errors.push(error), error: error => errors.push(error), success() {} }, ElMessageBox: {},
    // 图标仅影响展示，供应归属回归继续执行真实页面逻辑。
    ...icons,
    AccountResponseContract: {}, ProtocolHeadersEditor: {}, LazyRemoteSelect: {}, LocalInferencePanel: {}, QuotaSourceManager: {}, AccountQuotaDrawer: {},
    AccountQuotaMeters: {}, EllipsisText: {}, AppPagination: {}, BooleanStatusTag: {}, BreadcrumbBar: {},
    DateTimeText: {}, EmptyState: {}, NumericInput: {}, PageContainer: {}, TableToolbar: {},
  })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = effectScope()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = scope.run(() => component.setup({}, { expose() {} }))
  // 同步 view.providers.value 的阶段状态，使后续读取反映本次处理结果
  view.providers.value = [{ id: 1001, name: 'DeepSeek', provider_type: 'openai_api' }]
  // 结束当前分支并向调用方传递结果或错误。
  return { view, calls, errors, empty: value => { empty = value }, close: () => scope.stop() }
}

/** Provider changes and opening the pool dropdown must resolve the same resource owner. */
async function selectAndLookup(page, expectedEnterprise, expectedPool) {
  // 同步 page.calls.length 的阶段状态，使后续读取反映本次处理结果
  page.calls.length = 0
  // 同步 page.view.accountForm.provider_id 的阶段状态，使后续读取反映本次处理结果
  page.view.accountForm.provider_id = 1001
  // 通过 page.view.handleAccountProviderChange 完成 check-supply-account-pool-scope 此阶段的边界操作
  await page.view.handleAccountProviderChange(1001)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const options = await page.view.accountPoolLookup({ page: 1 })
  // 核对 page、calls、map、call、source 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.deepEqual(page.calls.map(call => call.source), ['selection', 'lookup'])
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const { params } of page.calls) {
    // 核对 params、enterprise_id 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(params.enterprise_id, expectedEnterprise)
    // 核对 params、provider_id 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(params.provider_id, 1001)
  }
  // 核对 page、view、accountForm、pool_ids 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.deepEqual(page.view.accountForm.pool_ids, expectedPool ? [expectedPool] : [])
  // 核对 options、items、length 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.equal(options.items.length, expectedPool ? 1 : 0)
  // 根据当前状态选择对应的界面或交互分支。
  if (expectedPool) assert.equal(options.items[0].disabled, true)
  // 核对 page、errors 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.deepEqual(page.errors, [])
}

// Enterprise owners rely on their authenticated enterprise; an absent default stays unselected until save.
const owner = setup(false, 12)
// 通过 owner.view.openAccount 完成 check-supply-account-pool-scope 此阶段的边界操作
await owner.view.openAccount()
// 通过 selectAndLookup 完成 check-supply-account-pool-scope 此阶段的边界操作
await selectAndLookup(owner, undefined, 12)
// 通过 owner.empty 完成 check-supply-account-pool-scope 此阶段的边界操作
owner.empty(true)
// 通过 selectAndLookup 完成 check-supply-account-pool-scope 此阶段的边界操作
await selectAndLookup(owner, undefined, null)
// 通过 owner.close 完成 check-supply-account-pool-scope 此阶段的边界操作
owner.close()

// An admin's remembered enterprise must not leak into system-account pool requests.
const admin = setup(true, 7)
// 通过 admin.view.openAccount 完成 check-supply-account-pool-scope 此阶段的边界操作
await admin.view.openAccount()
// 通过 selectAndLookup 完成 check-supply-account-pool-scope 此阶段的边界操作
await selectAndLookup(admin, 7, 7)
// 同步 admin.view.accountForm.scope 的阶段状态，使后续读取反映本次处理结果
admin.view.accountForm.scope = 'system'
// 通过 admin.view.handleAccountScopeChange 完成 check-supply-account-pool-scope 此阶段的边界操作
admin.view.handleAccountScopeChange()
// 通过 selectAndLookup 完成 check-supply-account-pool-scope 此阶段的边界操作
await selectAndLookup(admin, undefined, 1)
// 同步 admin.view.accountForm.scope 的阶段状态，使后续读取反映本次处理结果
admin.view.accountForm.scope = 'enterprise'
// 通过 admin.view.handleAccountScopeChange 完成 check-supply-account-pool-scope 此阶段的边界操作
admin.view.handleAccountScopeChange()
// 通过 selectAndLookup 完成 check-supply-account-pool-scope 此阶段的边界操作
await selectAndLookup(admin, 7, 7)
// Editing a row from another enterprise follows that account's immutable owner.
admin.view.accountForm.enterprise_id = 12
// 通过 selectAndLookup 完成 check-supply-account-pool-scope 此阶段的边界操作
await selectAndLookup(admin, 12, 12)
// 通过 admin.close 完成 check-supply-account-pool-scope 此阶段的边界操作
admin.close()

// 通过 console.log 输出此处的诊断或检查结果
console.log('Supply account pool scope checks passed (owner, missing default, admin system and enterprise, edited account).')

// 全局入口、已有其他企业筛选及系统账号详情都以被点击行确定范围。
for (const [selection, row, expected] of [
  [null, { id: 4, enterprise_id: 2, scope: 'enterprise' }, { enterprise_id: 2 }],
  [9, { id: 4, enterprise_id: 2, scope: 'enterprise' }, { enterprise_id: 2 }],
  [9, { id: 5, enterprise_id: null, scope: 'system' }, {}]
]) {
  // 经 setup 准备 page，供后续回归核对使用
  const page = setup(true, selection)
  // 通过 page.view.openSupplyDetail 完成 check-supply-account-pool-scope 此阶段的边界操作
  await page.view.openSupplyDetail(row)
  // 核对 page、calls、filter、call、includes 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.deepEqual(page.calls.filter(call => ['windows', 'guardrails'].includes(call.source)).map(call => call.params), [expected, expected])
  // 核对 page、view、detail、windows、id 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.equal(page.view.detail.windows[0].id, row.id)
  // 核对 page、view、detailError、value 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.equal(page.view.detailError.value, '')
  // 通过 page.close 完成 check-supply-account-pool-scope 此阶段的边界操作
  page.close()
}

// 后到的旧账号响应不得覆盖已经选中的新账号，真实 loader 的序号负责丢弃旧结果。
const race = setup(true, null)
// 固定 pendingWindows 的成员与顺序，使后续处理有明确输入范围
const pendingWindows = []
// 同步 race.view.supply.quotaWindows 的阶段状态，使后续读取反映本次处理结果
race.view.supply.quotaWindows = (id, params) => new Promise(resolve => pendingWindows.push({ id, params, resolve }))
// 经 race.view.openSupplyDetail 准备 oldDetail，供后续回归核对使用
const oldDetail = race.view.openSupplyDetail({ id: 4, enterprise_id: 2, scope: 'enterprise' })
// 经 race.view.openSupplyDetail 准备 newDetail，供后续回归核对使用
const newDetail = race.view.openSupplyDetail({ id: 8, enterprise_id: 3, scope: 'enterprise' })
// 通过 pendingWindows[1].resolve 完成 check-supply-account-pool-scope 此阶段的边界操作
pendingWindows[1].resolve({ items: [{ id: 8 }] })
// 在 check-supply-account-pool-scope 此阶段完成表达式求值，保留其声明的副作用
await newDetail
// 通过 pendingWindows[0].resolve 完成 check-supply-account-pool-scope 此阶段的边界操作
pendingWindows[0].resolve({ items: [{ id: 4 }] })
// 在 check-supply-account-pool-scope 此阶段完成表达式求值，保留其声明的副作用
await oldDetail
// 核对 race、view、detail、windows、id 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
assert.equal(race.view.detail.windows[0].id, 8)
// 当前加载错误单独展示，不能沿用上个账号数据或伪装成无观测。
race.view.supply.quotaWindows = async () => { throw new Error('detail unavailable') }
// 通过 race.view.loadSupplyDetail 完成 check-supply-account-pool-scope 此阶段的边界操作
await race.view.loadSupplyDetail()
// 核对 race、view、detailError、value 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
assert.equal(race.view.detailError.value, 'detail unavailable')
// 核对 race、view、detail、windows 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
assert.deepEqual(race.view.detail.windows, [])
// 通过 race.close 完成 check-supply-account-pool-scope 此阶段的边界操作
race.close()
// 通过 console.log 输出此处的诊断或检查结果
console.log('Supply detail scope and response-race checks passed (global, stale filter, system, late response, error state).')

// Execute the same validation engine as Element Plus before attempting an account save.
const Schema = asyncValidator.default
// 初始化或更新当前状态，供后续渲染和交互使用。
const draft = { id: 1, name: 'opencode go', status: 'active', published_version: null }
// 初始化或更新当前状态，供后续渲染和交互使用。
const published = { ...draft, id: 2, published_version: { id: 10, status: 'published' } }
// 初始化或更新当前状态，供后续渲染和交互使用。
const inactive = { ...published, id: 3, status: 'disabled' }
// 遍历当前集合，逐项更新页面状态或输出。
for (const language of ['zh-CN', 'en']) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const products of [[draft], [draft, published], [published, { ...published, id: 4 }]]) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const page = setup(false, 12, products, language)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const { view } = page
    // 通过 view.openAccount 完成 check-supply-account-pool-scope 此阶段的边界操作
    await view.openAccount()
    // 同步 view.providers.value 的阶段状态，使后续读取反映本次处理结果
    view.providers.value = [{ id: 1002, name: 'OpenCode Go', provider_type: 'opencode_go' }]
    // Go follows the same enterprise default configuration and credential fields as other providers.
    view.quotaSources.value = [{ id: 91, provider_id: 1002, scope: 'enterprise', enterprise_id: 12, is_default: true, resource_mode: 'quota_windows' }]
    // 同步 view.accountForm.provider_id 的阶段状态，使后续读取反映本次处理结果
    view.accountForm.provider_id = 1002
    // 同步 view.accountForm.api_key 的阶段状态，使后续读取反映本次处理结果
    view.accountForm.api_key = 'test-only-key'
    // 同步 view.accountForm.account_label 的阶段状态，使后续读取反映本次处理结果
    view.accountForm.account_label = 'opencode go'
    // 通过 view.handleAccountProviderChange 完成 check-supply-account-pool-scope 此阶段的边界操作
    await view.handleAccountProviderChange(1002)
    // 核对 view、accountForm、subscription_product_id 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(view.accountForm.subscription_product_id, products.includes(draft) && products.includes(published) ? 2 : null)
    // 核对 view、isAccountProductAvailable、draft 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(view.isAccountProductAvailable(draft), false)
    // 核对 view、isAccountProductAvailable、inactive 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(view.isAccountProductAvailable(inactive), false)
    // 核对 view、isAccountProductAvailable、published 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(view.isAccountProductAvailable(published), true)
    // 同步 view.accountFormRef.value 的阶段状态，使后续读取反映本次处理结果
    view.accountFormRef.value = { validate: async () => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const rules = Object.fromEntries(Object.entries(view.accountRules.value)
        .map(([field, items]) => [field, items.map(({ trigger, ...rule }) => rule)]))
      // 通过 new Schema(rules).validate 完成 check-supply-account-pool-scope 此阶段的边界操作
      await new Schema(rules).validate(view.accountForm, { firstFields: true })
      // 结束当前分支并向调用方传递结果或错误。
      return true
    } }
    // 同步 view.accountForm.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
    view.accountForm.subscription_product_id = draft.id
    // 通过 view.saveAccount 完成 check-supply-account-pool-scope 此阶段的边界操作
    await view.saveAccount()
    // 核对 page、calls、filter、call、source 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(page.calls.filter(call => call.source === 'create').length, 0)
    // 核对 view、accountFormRef、value、validate 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    await assert.rejects(view.accountFormRef.value.validate(), error =>
      error.fields.subscription_product_id[0].message.includes(language === 'en' ? 'publish' : '发布'))
    // 根据当前状态选择对应的界面或交互分支。
    if (products.includes(published)) {
      // 同步 view.accountForm.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
      view.accountForm.subscription_product_id = published.id
      // 通过 view.saveAccount 完成 check-supply-account-pool-scope 此阶段的边界操作
      await view.saveAccount()
      // 核对 page、calls、filter、call、source 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(page.calls.filter(call => call.source === 'create').length, 1)
      // 核对 page、calls、find、call、source 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(page.calls.find(call => call.source === 'create').body.subscription_product_id, published.id)
      // 核对 page、errors 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.deepEqual(page.errors, [])
    }
    // An unchanged existing binding must allow ordinary edits even without a selectable version.
    view.accountForm.id = 21
    // 同步 view.accountForm.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
    view.accountForm.subscription_product_id = draft.id
    // 同步 view.originalSubscriptionProductId.value 的阶段状态，使后续读取反映本次处理结果
    view.originalSubscriptionProductId.value = draft.id
    // 通过 view.accountFormRef.value.validate 完成 check-supply-account-pool-scope 此阶段的边界操作
    await view.accountFormRef.value.validate()
    // 通过 page.close 完成 check-supply-account-pool-scope 此阶段的边界操作
    page.close()
  }
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Subscription account selection checks passed (unpublished, published, disabled, existing binding, zh-CN/en).')

/** Render a real supply table and capture its model buttons and provider menu commands. */
async function renderConfigurationTable(page, data, row) {
  // 只替换组件展示层，行插槽、权限条件及点击表达式仍由真实 Vue 模板执行。
  const template = [...source.matchAll(/<el-table\s[\s\S]*?<\/el-table>/g)].map(match => match[0])
    .find(table => table.includes(`:data="${data}"`))
  // 核对 template 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
  assert.ok(template, `Missing supply table: ${data}`)
  // 所有资源主键刻意与供应商主键不同，暴露旧实现的错误类型假设。
  const buttons = [], columns = [], menus = [], items = []
  // 固定 state 的成员与顺序，使后续处理有明确输入范围
  const state = { ...page.view, [data]: [row], group: { accounts: [row] } }
  // 兜底账号表原本跟在分组表之后，补回相邻条件以保留 v-else 的真实语义。
  const render = compile((data === 'accounts' ? '<div v-if="false"></div>' : '') + template, { onError: error => { throw error } })
  // 经 createSSRApp 准备 app，供后续回归核对使用
  const app = createSSRApp({ setup: () => state, render })
  // 缺失组件或无效模板不能被静默忽略，否则渲染回归会给出假阳性。
  app.config.warnHandler = message => { throw new Error(message) }
  // 模拟 Element Plus 的逐行插槽，同时记录按钮所属列。
  app.component('ElTable', {
    props: ['data'], setup(props, { slots }) {
      // 通过 provide 完成 check-supply-account-pool-scope 此阶段的边界操作
      provide('rows', props.data)
      // 将 h、slots、default 交还调用方，结束本次处理路径
      return () => h('section', slots.default?.())
    }
  })
  // 通过 app.component 完成 check-supply-account-pool-scope 此阶段的边界操作
  app.component('ElTableColumn', {
    props: ['label'], setup(props, { slots }) {
      // 经 inject 准备 rows，供后续回归核对使用
      const rows = inject('rows', [])
      // 通过 provide 完成 check-supply-account-pool-scope 此阶段的边界操作
      provide('column', props.label)
      // 经 columns.push 累积本轮成员，让后续处理使用完整列表
      columns.push(props.label)
      // 将 h、rows、map、item、slots 交还调用方，结束本次处理路径
      return () => h('div', rows.map(item => slots.default?.({ row: item })))
    }
  })
  // 按可访问名称识别模型入口，保留真实 onClick，校验禁用态不依赖浏览器鼠标行为。
  app.component('ElButton', {
    props: ['disabled', 'circle', 'link'], setup(props, { attrs, slots }) {
      // 根据 attrs、page、view、t 区分处理路径，只推进当前适用的逻辑
      if (attrs['aria-label'] === page.view.t('workspace.models')) buttons.push({ ...props, column: inject('column'), click: attrs.onClick })
      // 将 h、ElButton、attrs、props、slots 交还调用方，结束本次处理路径
      return () => h(ElButton, { ...attrs, ...props }, slots)
    }
  })
  // 菜单项使用真实 command 值，覆盖同一策略下选择不同供应商的情况。
  app.component('ElDropdown', {
    props: ['disabled'], setup(props, { attrs, slots }) {
      // 经 menus.push 累积本轮成员，让后续处理使用完整列表
      menus.push({ ...props, select: attrs.onCommand })
      // 将 h、slots、default、dropdown 交还调用方，结束本次处理路径
      return () => h('div', [slots.default?.(), slots.dropdown?.()])
    }
  })
  // 通过 app.component 完成 check-supply-account-pool-scope 此阶段的边界操作
  app.component('ElDropdownItem', {
    props: ['command'], setup(props, { slots }) {
      // 经 items.push 累积本轮成员，让后续处理使用完整列表
      items.push(props.command)
      // 将 h、slots、default 交还调用方，结束本次处理路径
      return () => h('span', slots.default?.())
    }
  })
  // 无关展示组件仅展开默认插槽，避免测试触发外部请求。
  for (const name of ['ElTooltip', 'ElDropdownMenu', 'ElTag', 'ElSwitch', 'EllipsisText', 'BooleanStatusTag', 'AccountQuotaMeters', 'EmptyState']) {
    // 通过 app.component 完成 check-supply-account-pool-scope 此阶段的边界操作
    app.component(name, { setup: (_, { slots }) => () => h('span', slots.default?.()) })
  }
  // 经 renderToString 准备 html，供后续回归核对使用
  const html = await renderToString(app)
  // 将 buttons、columns、menus、items、html 交还调用方，结束本次处理路径
  return { buttons, columns, menus, items, html }
}

// 为每种入口使用互不相等的对象/供应商主键，保留跨企业筛选时的资源归属。
const navigationCases = [
  { data: 'providers', row: { id: 1001 }, providerId: 1001 },
  { data: 'group.accounts', row: { id: 201, provider_id: 1001 }, providerId: 1001, accountId: 201 },
  { data: 'accounts', row: { id: 202, provider_id: 1002 }, providerId: 1002, accountId: 202 },
  // Enterprise queries now have their own manager; provider navigation stays on supply resource tables.
  { data: 'pools', row: { id: 301, provider_id: 1002 }, providerId: 1002 }
]
// 同时覆盖管理员跨企业、企业管理角色和只读角色，保证独立列仍可访问。
for (const language of ['zh-CN', 'en']) {
  // 逐项处理 isAdmin、canManage，限定本轮处理的输入范围
  for (const role of [{ isAdmin: true, canManage: true }, { isAdmin: false, canManage: true }, { isAdmin: false, canManage: false }]) {
    // 经 setup 准备 page，供后续回归核对使用
    const page = setup(role.isAdmin, role.isAdmin ? 7 : 12, [], language, role.canManage)
    // 逐项处理 navigationCases，限定本轮处理的输入范围
    for (const item of navigationCases) {
      // 固定 row 的成员与顺序，使后续处理有明确输入范围
      const row = { enterprise_id: 12, scope: 'enterprise', scope_key: 'enterprise:12', status: 'draft', ...item.row }
      // 经 renderConfigurationTable 准备 rendered，供后续回归核对使用
      const rendered = await renderConfigurationTable(page, item.data, row)
      // 核对 rendered、buttons、length 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(rendered.buttons.length, 1, `${item.data}: one model entry per row`)
      // 已有操作栏时只保留一个操作列；原本没有操作栏的账号表和只读表继续保留独立列。
      const hasOperations = item.data !== 'accounts' && (role.canManage || ['pools', 'group.accounts'].includes(item.data))
      // 经 page.view.t 准备 expectedColumn，供后续回归核对使用
      const expectedColumn = page.view.t(hasOperations ? 'supply.columns.operation' : 'workspace.models')
      // 核对 rendered、buttons、column 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(rendered.buttons[0].column, expectedColumn)
      // 核对 rendered、columns、filter、label、expectedColumn 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(rendered.columns.filter(label => label === expectedColumn).length, 1)
      // 核对 rendered、buttons、disabled 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(rendered.buttons[0].disabled, false)
      // 无文字圆形按钮不能渲染空 span，否则 Element Plus 会保留图文间距。
      assert.doesNotMatch(rendered.html, /<span[^>]*><!--v-if--><\/span>/)
      // 点击真实模板事件，验证最终路由而非内部转换函数的实现细节。
      rendered.buttons[0].click()
      // 核对 page、calls、at、route 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.deepEqual(page.calls.at(-1).route, { path: '/provider-configuration', query: {
        provider_id: item.providerId, enterprise_id: 12, ...(item.accountId ? { account_id: item.accountId } : {})
      } })
      // 系统资源在表格中禁用，即使直接调用事件也不能借用管理员的企业筛选值跳转。
      const system = { ...row, enterprise_id: null, scope: 'system', scope_key: 'system' }
      // 经 renderConfigurationTable 准备 unavailable，供后续回归核对使用
      const unavailable = await renderConfigurationTable(page, item.data, system)
      // 核对 unavailable、buttons、disabled 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(unavailable.buttons[0].disabled, true)
      // 保存 before 的阶段状态，供 check-supply-account-pool-scope 后续判断与输出使用
      const before = page.calls.length
      // 根据 unavailable、menus、length 区分处理路径，只推进当前适用的逻辑
      if (unavailable.menus.length) unavailable.menus[0].select(1001)
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else unavailable.buttons[0].click()
      // 核对 page、calls、length 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(page.calls.length, before)
      // 核对 page、view、configurationHint、system 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.notEqual(page.view.configurationHint(system), 'workspace.enterpriseOnly')
    }
    // 比例策略没有模型配置入口；无草稿和只读场景也不出现空操作栏。
    for (const status of ['draft', 'published']) {
      // 经 renderConfigurationTable 准备 policy，供后续回归核对使用
      const policy = await renderConfigurationTable(page, 'capPolicies', { id: 502, enterprise_id: 12, status, lines: [] })
      // 核对 policy、buttons、length 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(policy.buttons.length, 0)
      // 核对 policy、menus、length 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(policy.menus.length, 0)
      // 核对 policy、columns、includes、page、view 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
      assert.equal(policy.columns.includes(page.view.t('supply.columns.operation')), role.canManage && status === 'draft')
    }
    // 额外验证供应商归属冲突，不能仅凭行上的正数企业 ID 放行。
    const before = page.calls.length
    // 通过 page.view.openConfiguration 完成 check-supply-account-pool-scope 此阶段的边界操作
    page.view.openConfiguration({ id: 1001, enterprise_id: 12, provider_scope_key: 'system' })
    // 通过 page.view.openConfiguration 完成 check-supply-account-pool-scope 此阶段的边界操作
    page.view.openConfiguration({ id: 1001, enterprise_id: 12, scope_key: 'enterprise:7' })
    // 核对 page、calls、length 满足 check-supply-account-pool-scope 的回归契约，失败即停止验收
    assert.equal(page.calls.length, before)
    // 通过 page.close 完成 check-supply-account-pool-scope 此阶段的边界操作
    page.close()
  }
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Supply workspace navigation passed (five model entries, distinct IDs, draft-only policy actions, action columns, scopes, roles and zh-CN/en).')

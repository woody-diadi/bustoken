/** Run the real subscription form with both locales and verify that invalid codes never reach the API. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { compile, createSSRApp, effectScope, h, inject, provide } from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { createI18n } from 'vue-i18n'
// 复用 ../src/composables/useEnterpriseScope.js 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../src/composables/useEnterpriseScope.js'
// 复用 ../src/utils/errors.js 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../src/utils/errors.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/supply/SubscriptionProducts.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const source = readFileSync(new URL(`../${filename}`, import.meta.url), 'utf8')
// 通过 validateComponent 完成 check-subscription-product-validation 此阶段的边界操作
validateComponent(source, filename)

/** Use actual translations and setup logic, replacing only external requests and UI services. */
function setup(locale) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = Object.assign({}, ...['subscriptions', 'common'].map(name => JSON.parse(
    readFileSync(new URL(`../src/locales/${locale}/${name}.json`, import.meta.url), 'utf8')
  )))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const i18n = createI18n({ legacy: false, locale, messages: { [locale]: messages } })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const requests = [], versionRequests = [], publications = [], confirmations = [], errors = [], successes = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const detail = { product: null, versions: [] }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const component = compileSetup(source, filename, {
    useI18n: () => i18n.global, useEnterpriseScope,
    useRoute: () => ({ query: {} }), useRouter: () => ({ replace() {} }),
    useAuthStore: () => ({ isAdmin: false, enterpriseId: 7, hasCapability: () => true }),
    supply: {
      createSubscriptionProduct: async body => { requests.push({ ...body }); return { id: 21 } },
      subscriptionProducts: async () => ({ items: [], total: 0 }),
      subscriptionProduct: async () => detail,
      createSubscriptionProductVersion: async (id, body) => versionRequests.push({ id, body }),
      publishSubscriptionProductVersion: async (id, versionId, body) => publications.push({ id, versionId, body }),
    },
    getErrorMessage: errorMessage, normalizeDecimalInput: value => value,
    createLookupLoader: () => async () => ({ items: [] }), onMounted() {},
    ElMessage: { error: message => errors.push(message), success: message => successes.push(message) },
    ElMessageBox: { confirm: async message => confirmations.push(message) }, Plus: {}, Refresh: {}, Upload: {}, View: {},
    AppPagination: {}, EmptyState: {}, PageContainer: {}, TableToolbar: {}, LazyRemoteSelect: {},
  })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = effectScope()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = scope.run(() => component.setup({}, { expose() {} }))
  // 结束当前分支并向调用方传递结果或错误。
  return { view, requests, versionRequests, publications, confirmations, errors, successes, messages, detail, close: () => scope.stop() }
}

/** Render the actual version-table template with lightweight Element Plus presentation stubs. */
async function renderVersions(view) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const template = source.match(/<el-table :data="versions"[\s\S]*?<\/el-table>/)?.[0]
  // 核对 template 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.ok(template, 'the commercial version table must exist')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const app = createSSRApp({ setup: () => ({ ...view }), render: compile(template) })
  // 通过 app.component 完成 check-subscription-product-validation 此阶段的边界操作
  app.component('ElTable', {
    props: ['data'], setup(props, { slots }) {
      // 通过 provide 完成 check-subscription-product-validation 此阶段的边界操作
      provide('rows', props.data)
      // 结束当前分支并向调用方传递结果或错误。
      return () => h('section', slots.default?.())
    }
  })
  // 通过 app.component 完成 check-subscription-product-validation 此阶段的边界操作
  app.component('ElTableColumn', {
    props: ['label'], setup(props, { slots }) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const rows = inject('rows', [])
      // 结束当前分支并向调用方传递结果或错误。
      return () => h('div', [h('strong', props.label), ...rows.map(row => slots.default?.({ row }))])
    }
  })
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const name of ['ElTag', 'ElButton']) app.component(name, { setup: (_, { slots }) => () => h('span', slots.default?.()) })
  // 结束当前分支并向调用方传递结果或错误。
  return renderToString(app)
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const page = setup(locale)
  // 通过 page.view.openProductDialog 完成 check-subscription-product-validation 此阶段的边界操作
  page.view.openProductDialog()
  // 通过 Object.assign 完成 check-subscription-product-validation 此阶段的边界操作
  Object.assign(page.view.productForm, { provider_id: 1002, name: 'opencode go' })
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const code of ['opencode go', 'OpenCode', '1opencode', '产品', 'a'.repeat(65), ' opencode-go', 'opencode-go\n']) {
    // 同步 page.view.productForm.code 的阶段状态，使后续读取反映本次处理结果
    page.view.productForm.code = code
    // 通过 page.view.saveProduct 完成 check-subscription-product-validation 此阶段的边界操作
    await page.view.saveProduct()
    // 核对 page、errors、at 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.errors.at(-1), page.messages.subscriptions.codeFormat)
    // 核对 page、requests、length 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.requests.length, 0, 'invalid product code must not trigger creation')
    // 核对 page、view、productDialog、value 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.view.productDialog.value, true)
    // 核对 page、view、saving、value 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.view.saving.value, false)
    // 核对 page、view、productForm、code 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.view.productForm.code, code, 'validation must not silently rewrite identifiers')
    // 核对 page、view、productForm、name 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.view.productForm.name, 'opencode go')
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const formatMessage = page.messages.subscriptions.codeFormat
  // 核对 formatMessage 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.match(formatMessage, locale === 'zh-CN' ? /产品代码.*不能含空格/ : /Product code.*Spaces are not allowed/)
  // 核对 formatMessage、includes 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.ok(formatMessage.includes('opencode-go'))
  // Keep the API validation message and the form's help/error text consistent.
  const backend = JSON.parse(readFileSync(new URL(`../../app/i18n/locales/${locale}/errors.json`, import.meta.url), 'utf8'))
  // 核对 formatMessage 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.equal(formatMessage, backend.SUBSCRIPTION_PRODUCT_CODE_INVALID)

  // 同步 page.errors.length 的阶段状态，使后续读取反映本次处理结果
  page.errors.length = 0
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const code of ['a', 'opencode-go', 'opencode_go', 'opencode.go', 'opencode9', 'a'.repeat(64)]) {
    // 同步 page.view.productDialog.value 的阶段状态，使后续读取反映本次处理结果
    page.view.productDialog.value = true
    // 同步 page.view.productForm.code 的阶段状态，使后续读取反映本次处理结果
    page.view.productForm.code = code
    // 通过 page.view.saveProduct 完成 check-subscription-product-validation 此阶段的边界操作
    await page.view.saveProduct()
    // 核对 page、requests、at、code 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.requests.at(-1).code, code)
    // 核对 page、requests、at、name 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.requests.at(-1).name, 'opencode go')
    // 核对 page、view、productDialog、value 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.view.productDialog.value, false)
    // 核对 page、view、saving、value 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.view.saving.value, false)
    // 核对 page、successes、at 满足 check-subscription-product-validation 的回归契约，失败即停止验收
    assert.equal(page.successes.at(-1), page.messages.subscriptions.created)
  }
  // 核对 page、requests、length 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.equal(page.requests.length, 6)
  // 核对 page、errors 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.deepEqual(page.errors, [])

  // Every subscription publishes only original-currency procurement terms without a type selector.
  page.detail.product = { id: 21, enterprise_id: 7 }
  // 同步 page.detail.versions 的阶段状态，使后续读取反映本次处理结果
  page.detail.versions = [{ id: 31, version_no: 1, status: 'published', subscription_amount: '10',
    payment_currency: 'USD', billing_interval_count: 1, billing_interval: 'monthly' }]
  // 通过 page.view.openDetail 完成 check-subscription-product-validation 此阶段的边界操作
  await page.view.openDetail(page.detail.product)
  // 经 renderVersions 准备 html，供后续回归核对使用
  const html = await renderVersions(page.view)
  // 核对 html、includes 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.ok(html.includes('10 USD'))
  // 核对 source、includes 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.equal(source.includes('product_type'), false)
  // 通过 page.view.openPublishDialog 完成 check-subscription-product-validation 此阶段的边界操作
  page.view.openPublishDialog({ ...page.detail.versions[0], status: 'draft' })
  // 通过 page.view.publishVersion 完成 check-subscription-product-validation 此阶段的边界操作
  await page.view.publishVersion()
  // 核对 page、confirmations、at 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.equal(page.confirmations.at(-1), page.messages.subscriptions.publishConfirm.replace('{version}', '1'))
  // 核对 page、publications、at、versionId 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.equal(page.publications.at(-1).versionId, 31)
  // 通过 page.view.openVersionDialog 完成 check-subscription-product-validation 此阶段的边界操作
  page.view.openVersionDialog(page.detail.product)
  // 通过 Object.assign 完成 check-subscription-product-validation 此阶段的边界操作
  Object.assign(page.view.versionForm, { subscription_amount: '10', payment_currency: 'USD' })
  // 通过 page.view.saveVersion 完成 check-subscription-product-validation 此阶段的边界操作
  await page.view.saveVersion()
  // 核对 page、versionRequests 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.deepEqual(page.versionRequests[0], {
    id: 21, body: { subscription_amount: '10', payment_currency: 'USD', billing_interval: 'monthly',
      billing_interval_count: 1, custom_billing_rrule: null, source_reference: null }
  })
  // 核对 page、errors 满足 check-subscription-product-validation 的回归契约，失败即停止验收
  assert.deepEqual(page.errors, [])
  // 通过 page.close 完成 check-subscription-product-validation 此阶段的边界操作
  page.close()
}

// 通过 console.log 输出此处的诊断或检查结果
console.log('Subscription products passed (bilingual validation, original-currency terms, publication confirmations, ordinary subscription forms).')

/** F07: execute the actual Vue setup and costing adapter against captured HTTP requests. */
// Keep Vue reactivity, API serialization and both languages real; replace only external effects.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 ../src/api/client.js 的正式接口，避免在本模块复制其实现
import * as client from '../src/api/client.js'
// 复用 ../src/utils/optionCache.js 的正式接口，避免在本模块复制其实现
import * as options from '../src/utils/optionCache.js'
// 复用 ../src/api/types.js 的正式接口，避免在本模块复制其实现
import * as types from '../src/api/types.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'
// 整页编译需提供新增预算校验依赖，行操作仍走其真实生产路径。
import { financialBudgetPayload } from '../src/utils/financialBudgetInput.js'

// Optional real database identities let HTTP acceptance replay exactly what these handlers send.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 经 read 准备 source，供后续回归核对使用
const source = read('../src/views/costing/CostManagement.vue')
// 经 process.argv.find 准备 rowsArgument，供后续回归核对使用
const rowsArgument = process.argv.find(value => value.startsWith('--rows='))
// 保存 rows 的阶段状态，供 check-cost-version-targets 后续判断与输出使用
const rows = rowsArgument ? JSON.parse(rowsArgument.slice(7)) : [
  { id: 6001, provider_account_id: 4001, enterprise_id: 1 },
  { id: 6002, provider_account_id: 4002, enterprise_id: 1 }
]
// 固定 wireRequests 的成员与顺序，使后续处理有明确输入范围
const wireRequests = []
// 保存 checked 的阶段状态，供 check-cost-version-targets 后续判断与输出使用
let checked = 0
// 通过 validateComponent 完成 check-cost-version-targets 此阶段的边界操作
validateComponent(source, 'CostManagement.vue')

// Evaluate the real adapter and scope helper with their explicit external imports substituted.
const apiCode = read('../src/api/costing.js').replace(/^import .*$/gm, '').replace('export const costing', 'const costing')
// 经 read('../src/composables/useEnterpriseScope.js').repla… 准备 scopeCode，供后续回归核对使用
const scopeCode = read('../src/composables/useEnterpriseScope.js').replace(/^import .*$/gm, '').replace('export function', 'function')
// 为 deferred 固定可复用的处理边界，调用时再执行函数体
const deferred = () => { let resolve, reject; const promise = new Promise((ok, fail) => { resolve = ok; reject = fail }); return { promise, resolve, reject } }
// 为 ratePath 固定可复用的处理边界，调用时再执行函数体
const ratePath = row => `/provider-accounts/${row.provider_account_id}/cost-versions/${row.id}/rate-lines`
// 为 publishPath 固定可复用的处理边界，调用时再执行函数体
const publishPath = row => ratePath(row).replace('/rate-lines', '/publish')

/** Create an isolated page instance without running unrelated mounted dashboard requests. */
function createPage(language, role = 'enterprise_owner') {
  // Resolve production copy, failing the test if any newly displayed key lacks a translation.
  const messages = JSON.parse(read(`../src/locales/${language}/runtime.json`))
  // 固定 errors 的成员与顺序，使后续处理有明确输入范围；固定 successes 的成员与顺序，使后续处理有明确输入范围；固定 requests 的成员与顺序，使后续处理有明确输入范围；固定 confirmations 的…
  const errors = [], successes = [], requests = [], confirmations = []
  // 为 t 固定可复用的处理边界，调用时再执行函数体
  const t = (key, params = {}) => {
    // 经 key.split('.').reduce 准备 message，供后续回归核对使用
    const message = key.split('.').reduce((value, part) => value?.[part], messages)
    // 核对 message 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(typeof message, 'string', `missing ${language}/${key}`)
    // 将 message、replace、_、name、String 交还调用方，结束本次处理路径
    return message.replace(/\{(\w+)\}/g, (_, name) => String(params[name]))
  }
  // 固定 effects 的成员与顺序，使后续处理有明确输入范围
  const effects = { response: async () => ({ data: { items: [], total: 0 } }), confirm: async () => {} }
  // 为 send 固定可复用的处理边界，调用时再执行函数体
  const send = async (method, path, body, config) => {
    // JSON round-trip preserves null and rejects accidental reliance on mutable payload references.
    const request = JSON.parse(JSON.stringify({ method, path, body, params: config?.params }))
    // 经 requests.push 累积本轮成员，让后续处理使用完整列表
    requests.push(request)
    // 将 effects、response、request 交还调用方，结束本次处理路径
    return effects.response(request)
  }
  // 固定 transport 的成员与顺序，使后续处理有明确输入范围
  const transport = { get: (path, config) => send('GET', path, undefined, config), post: (path, body, config) => send('POST', path, body, config) }
  // 经 new Function('request', 'data', `${apiCode}\nreturn co… 准备 costing，供后续回归核对使用
  const costing = new Function('request', 'data', `${apiCode}\nreturn costing`)(transport, client.data)
  // 固定 ElMessage 的成员与顺序，使后续处理有明确输入范围
  const ElMessage = { error: message => errors.push(message), success: message => successes.push(message) }
  // 经 new Function('ref', 'computed', 'ElMessage', `${scopeC… 准备 useEnterpriseScope，供后续回归核对使用
  const useEnterpriseScope = new Function('ref', 'computed', 'ElMessage', `${scopeCode}\nreturn useEnterpriseScope`)(Vue.ref, Vue.computed, ElMessage)
  // 固定 bindings 的成员与顺序，使后续处理有明确输入范围
  const bindings = {
    ...client, ...options, ...types, costing, useEnterpriseScope, ElMessage, financialBudgetPayload,
    ElMessageBox: { confirm: (...args) => { confirmations.push(args); return effects.confirm() } },
    useI18n: () => ({ t }), useAuthStore: () => ({ role, isAdmin: role === 'admin', enterpriseId: 1, hasCapability: () => true }),
    getErrorMessage: (error, fallback) => error.message || fallback,
    createLookupLoader: () => async () => ({ items: [], total: 0 }), enterpriseLookup: async () => ({}),
    onMounted: () => {}, Plus: {}, AppPagination: {}, DateTimeText: {}, LazyRemoteSelect: {}, PageContainer: {}, StatusTag: {}
  }
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(source, 'CostManagement.vue', bindings)
  // 经 component.setup 准备 page，供后续回归核对使用
  const page = component.setup({}, { expose() {} })
  // 同步 page.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
  page.enterpriseId.value = 1
  // 将 page、requests、errors、successes、confirmations 交还调用方，结束本次处理路径
  return { page, requests, errors, successes, confirmations, effects, t }
}

/** Fill a valid dimension rate without changing the opened version's identity. */
function fillRate(page, dimension = 'input_tokens') {
  // 通过 Object.assign 完成 check-cost-version-targets 此阶段的边界操作
  Object.assign(page.costRateForm, { usage_dimension: dimension, settlement_unit_rate: '1.25' })
}

// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const role of ['enterprise_owner', 'admin']) {
    // Enterprise-wide rows must support detail, two rates and publication with no account filter.
    const context = createPage(language, role)
    // 保存 { page, requests, errors, effects } 的阶段状态，供 check-cost-version-targets 后续判断与输出使用
    const { page, requests, errors, effects } = context
    // 逐项处理 rows，限定本轮处理的输入范围
    for (const row of rows) {
      // 通过 page.openCostVersionDetail 完成 check-cost-version-targets 此阶段的边界操作
      await page.openCostVersionDetail(row)
      // 核对 requests、at 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.deepEqual(requests.at(-1), { method: 'GET', path: ratePath(row), params: { enterprise_id: row.enterprise_id, page: 1, per_page: 20 } })
      // 逐项处理 ，限定本轮处理的输入范围
      for (const dimension of ['input_tokens', 'output_tokens']) {
        // 通过 page.openCostRateDialog 完成 check-cost-version-targets 此阶段的边界操作
        page.openCostRateDialog(row)
        // 通过 fillRate 完成 check-cost-version-targets 此阶段的边界操作
        fillRate(page, dimension)
        // 通过 page.saveCostRate 完成 check-cost-version-targets 此阶段的边界操作
        await page.saveCostRate()
        // 经 requests.filter(item => item.method === 'POST').at 准备 request，供后续回归核对使用
        const request = requests.filter(item => item.method === 'POST').at(-1)
        // 核对 request、path 满足 check-cost-version-targets 的回归契约，失败即停止验收
        assert.equal(request.path, ratePath(row))
        // 核对 request、body、enterprise_id 满足 check-cost-version-targets 的回归契约，失败即停止验收
        assert.equal(request.body.enterprise_id, row.enterprise_id)
        // 核对 request、body、settlement_unit_rate 满足 check-cost-version-targets 的回归契约，失败即停止验收
        assert.equal(request.body.settlement_unit_rate, '1.25')
        // 推进 checked 的累计状态，将本轮处理计入后续判断
        checked++
      }
      // 通过 page.publishCostVersion 完成 check-cost-version-targets 此阶段的边界操作
      await page.publishCostVersion(row)
      // 核对 requests、filter、item、method、at 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.equal(requests.filter(item => item.method === 'POST').at(-1).path, publishPath(row))
      // 核对 page、selectedAccountId、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.equal(page.selectedAccountId.value, null)
      // 同步 checked 的阶段状态，使后续读取反映本次处理结果
      checked += 2
    }
    // 核对 errors 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.deepEqual(errors, [])
    // 根据 language、role 区分处理路径，只推进当前适用的逻辑
    if (language === 'zh-CN' && role === 'enterprise_owner') wireRequests.push(...requests.filter(item => item.path !== '/cost-versions'))

    // Drawer pagination keeps the original account, version and enterprise after filter/row changes.
    const mutableRow = { ...rows[0] }
    // 通过 page.openCostVersionDetail 完成 check-cost-version-targets 此阶段的边界操作
    await page.openCostVersionDetail(mutableRow)
    // 通过 Object.assign 完成 check-cost-version-targets 此阶段的边界操作
    Object.assign(mutableRow, rows[1])
    // 同步 page.selectedAccountId.value 的阶段状态，使后续读取反映本次处理结果
    page.selectedAccountId.value = rows[1].provider_account_id
    // 同步 page.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
    page.enterpriseId.value = 2
    // 同步 page.pages.costRates.page 的阶段状态，使后续读取反映本次处理结果
    page.pages.costRates.page = 2
    // 通过 page.loadCostRateLines 完成 check-cost-version-targets 此阶段的边界操作
    await page.loadCostRateLines()
    // 核对 requests、at、path 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(requests.at(-1).path, ratePath(rows[0]))
    // 核对 requests、at、params、enterprise_id 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(requests.at(-1).params.enterprise_id, rows[0].enterprise_id)
    // 核对 requests、at、params、page 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(requests.at(-1).params.page, 2)
    // 核对 page、selectedVersion、value、id 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(page.selectedVersion.value.id, rows[0].id)
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++

    // An opened rate dialog snapshots identity before any account/enterprise selection changes.
    const rateRow = { ...rows[0] }
    // 通过 page.openCostRateDialog 完成 check-cost-version-targets 此阶段的边界操作
    page.openCostRateDialog(rateRow)
    // 通过 Object.assign 完成 check-cost-version-targets 此阶段的边界操作
    Object.assign(rateRow, rows[1])
    // 同步 page.selectedAccountId.value 的阶段状态，使后续读取反映本次处理结果
    page.selectedAccountId.value = null
    // 通过 fillRate 完成 check-cost-version-targets 此阶段的边界操作
    fillRate(page)
    // 通过 page.saveCostRate 完成 check-cost-version-targets 此阶段的边界操作
    await page.saveCostRate()
    // 经 requests.filter(item => item.method === 'POST').at 准备 rateRequest，供后续回归核对使用
    const rateRequest = requests.filter(item => item.method === 'POST').at(-1)
    // 核对 rateRequest、path 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(rateRequest.path, ratePath(rows[0]))
    // 核对 rateRequest、body、enterprise_id 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(rateRequest.body.enterprise_id, rows[0].enterprise_id)
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++

    // Confirmation may wait while filters and the original row object change; publication stays on A.
    const confirmation = deferred(), publishRow = { ...rows[0] }
    // 同步 effects.confirm 的阶段状态，使后续读取反映本次处理结果
    effects.confirm = () => confirmation.promise
    // 经 page.publishCostVersion 准备 publishing，供后续回归核对使用
    const publishing = page.publishCostVersion(publishRow)
    // 通过 Object.assign 完成 check-cost-version-targets 此阶段的边界操作
    Object.assign(publishRow, rows[1])
    // 同步 page.selectedAccountId.value 的阶段状态，使后续读取反映本次处理结果
    page.selectedAccountId.value = rows[1].provider_account_id
    // 通过 confirmation.resolve 完成 check-cost-version-targets 此阶段的边界操作
    confirmation.resolve()
    // 在 check-cost-version-targets 此阶段完成表达式求值，保留其声明的副作用
    await publishing
    // 核对 requests、filter、item、method、at 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(requests.filter(item => item.method === 'POST').at(-1).path, publishPath(rows[0]))
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++

    // Cancellation is silent and cannot send a publication request.
    const beforeCancel = requests.length
    // 同步 effects.confirm 的阶段状态，使后续读取反映本次处理结果
    effects.confirm = async () => { throw 'cancel' }
    // 通过 page.publishCostVersion 完成 check-cost-version-targets 此阶段的边界操作
    await page.publishCostVersion(rows[0])
    // 核对 requests、length 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.equal(requests.length, beforeCancel)
    // 核对 errors 满足 check-cost-version-targets 的回归契约，失败即停止验收
    assert.deepEqual(errors, [])
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++
  }

  // Missing/invalid API identities must fail locally for all three entry points, without coercion.
  const invalid = [undefined, null, '', '7', true, false, 0, -1, 1.5, NaN, Infinity, Number.MAX_SAFE_INTEGER + 1]
  // 逐项处理 ，限定本轮处理的输入范围
  for (const field of ['id', 'provider_account_id', 'enterprise_id']) {
    // 逐项处理 invalid，限定本轮处理的输入范围
    for (const value of invalid) {
      // 经 createPage 准备 { page, requests, errors, confirmations, t }，供后续回归核对使用
      const { page, requests, errors, confirmations, t } = createPage(language)
      // 固定 row 的成员与顺序，使后续处理有明确输入范围
      const row = { ...rows[0], [field]: value }
      // 通过 page.openCostVersionDetail 完成 check-cost-version-targets 此阶段的边界操作
      await page.openCostVersionDetail(row)
      // 通过 page.openCostRateDialog 完成 check-cost-version-targets 此阶段的边界操作
      page.openCostRateDialog(row)
      // 通过 page.publishCostVersion 完成 check-cost-version-targets 此阶段的边界操作
      await page.publishCostVersion(row)
      // 核对 requests、length 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.equal(requests.length, 0)
      // 核对 confirmations、length 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.equal(confirmations.length, 0)
      // 核对 page、versionDrawer、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.equal(page.versionDrawer.value, false)
      // 核对 page、costRateDialog、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.equal(page.costRateDialog.value, false)
      // 核对 errors 满足 check-cost-version-targets 的回归契约，失败即停止验收
      assert.deepEqual(errors, Array(3).fill(t('costManagement.messages.invalidVersionTarget')))
      // 同步 checked 的阶段状态，使后续读取反映本次处理结果
      checked += 3
    }
  }
  // 经 createPage 准备 empty，供后续回归核对使用
  const empty = createPage(language)
  // 通过 empty.page.openCostVersionDetail 完成 check-cost-version-targets 此阶段的边界操作
  await empty.page.openCostVersionDetail(null)
  // 通过 empty.page.openCostRateDialog 完成 check-cost-version-targets 此阶段的边界操作
  empty.page.openCostRateDialog(undefined)
  // 通过 empty.page.publishCostVersion 完成 check-cost-version-targets 此阶段的边界操作
  await empty.page.publishCostVersion(null)
  // 通过 fillRate 完成 check-cost-version-targets 此阶段的边界操作
  fillRate(empty.page)
  // 通过 empty.page.saveCostRate 完成 check-cost-version-targets 此阶段的边界操作
  await empty.page.saveCostRate()
  // 核对 empty、requests、length 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(empty.requests.length, 0)
  // 核对 empty、errors、length 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(empty.errors.length, 4)
  // 核对 empty、page、saving、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(empty.page.saving.value, false)
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 4
}

// A late detail response or failure cannot overwrite a newly selected version or its pagination.
for (const rejection of [false, true]) {
  // 经 createPage 准备 { page, errors, effects }，供后续回归核对使用
  const { page, errors, effects } = createPage('zh-CN')
  // 经 deferred 准备 first，供后续回归核对使用
  const first = deferred()
  // 同步 effects.response 的阶段状态，使后续读取反映本次处理结果
  effects.response = request => request.path === ratePath(rows[0]) ? first.promise : Promise.resolve({ data: { items: [{ id: 92 }], total: 1 } })
  // 经 page.openCostVersionDetail 准备 loadingA，供后续回归核对使用
  const loadingA = page.openCostVersionDetail(rows[0])
  // 通过 page.openCostVersionDetail 完成 check-cost-version-targets 此阶段的边界操作
  await page.openCostVersionDetail(rows[1])
  // 根据 rejection 区分处理路径，只推进当前适用的逻辑
  if (rejection) first.reject(new Error('old request failed'))
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else first.resolve({ data: { items: [{ id: 91 }], total: 50 } })
  // 在 check-cost-version-targets 此阶段完成表达式求值，保留其声明的副作用
  await loadingA
  // 核对 page、costRateLines、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.deepEqual(page.costRateLines.value, [{ id: 92 }])
  // 核对 page、pages、costRates、total 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(page.pages.costRates.total, 1)
  // 核对 errors 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Page-one results cannot replace a later page; a current failure clears old lines and is visible.
{
  // 经 createPage 准备 { page, errors, effects }，供后续回归核对使用
  const { page, errors, effects } = createPage('en')
  // 经 deferred 准备 first，供后续回归核对使用
  const first = deferred()
  // 同步 effects.response 的阶段状态，使后续读取反映本次处理结果
  effects.response = request => request.params.page === 1 ? first.promise : Promise.resolve({ data: { items: [{ id: 93 }], total: 21 } })
  // 经 page.openCostVersionDetail 准备 loadingFirst，供后续回归核对使用
  const loadingFirst = page.openCostVersionDetail(rows[0])
  // 同步 page.pages.costRates.page 的阶段状态，使后续读取反映本次处理结果
  page.pages.costRates.page = 2
  // 通过 page.loadCostRateLines 完成 check-cost-version-targets 此阶段的边界操作
  await page.loadCostRateLines()
  // 通过 first.resolve 完成 check-cost-version-targets 此阶段的边界操作
  first.resolve({ data: { items: [{ id: 90 }], total: 21 } })
  // 在 check-cost-version-targets 此阶段完成表达式求值，保留其声明的副作用
  await loadingFirst
  // 核对 page、costRateLines、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.deepEqual(page.costRateLines.value, [{ id: 93 }])
  // 同步 effects.response 的阶段状态，使后续读取反映本次处理结果
  effects.response = async () => { throw new Error('current request failed') }
  // 通过 page.loadCostRateLines 完成 check-cost-version-targets 此阶段的边界操作
  await page.loadCostRateLines()
  // 核对 page、costRateLines、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.deepEqual(page.costRateLines.value, [])
  // 核对 page、pages、costRates、total 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(page.pages.costRates.total, 0)
  // 核对 errors 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.deepEqual(errors, ['current request failed'])
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 2
}

// Keep the known total during a page request: Element Plus clamps the page if total becomes zero.
{
  // 经 createPage 准备 { page, effects }，供后续回归核对使用
  const { page, effects } = createPage('en')
  // 同步 effects.response 的阶段状态，使后续读取反映本次处理结果
  effects.response = async () => ({ data: { items: [{ id: 95 }], total: 40 } })
  // 通过 page.openCostVersionDetail 完成 check-cost-version-targets 此阶段的边界操作
  await page.openCostVersionDetail(rows[0])
  // 经 deferred 准备 nextPage，供后续回归核对使用
  const nextPage = deferred()
  // 同步 effects.response 的阶段状态，使后续读取反映本次处理结果
  effects.response = () => nextPage.promise
  // 同步 page.pages.costRates.page 的阶段状态，使后续读取反映本次处理结果
  page.pages.costRates.page = 2
  // 经 page.loadCostRateLines 准备 loading，供后续回归核对使用
  const loading = page.loadCostRateLines()
  // 核对 page、pages、costRates、total 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(page.pages.costRates.total, 40)
  // 通过 nextPage.resolve 完成 check-cost-version-targets 此阶段的边界操作
  nextPage.resolve({ data: { items: [{ id: 96 }], total: 40 } })
  // 在 check-cost-version-targets 此阶段完成表达式求值，保留其声明的副作用
  await loading
  // 核对 page、pages、costRates 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(page.pages.costRates.page, 2)
  // 核对 page、costRateLines、value 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.deepEqual(page.costRateLines.value, [{ id: 96 }])
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Creating a new version still uses the selected account, not a previously opened version row.
{
  // 经 createPage 准备 { page, requests }，供后续回归核对使用
  const { page, requests } = createPage('en')
  // 同步 page.selectedAccountId.value 的阶段状态，使后续读取反映本次处理结果
  page.selectedAccountId.value = rows[1].provider_account_id
  // 通过 page.openCostVersionDialog 完成 check-cost-version-targets 此阶段的边界操作
  page.openCostVersionDialog()
  // 通过 page.saveCostVersion 完成 check-cost-version-targets 此阶段的边界操作
  await page.saveCostVersion()
  // 核对 requests、find、item、method、path 满足 check-cost-version-targets 的回归契约，失败即停止验收
  assert.equal(requests.find(item => item.method === 'POST').path, `/provider-accounts/${rows[1].provider_account_id}/cost-versions`)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Machine-readable requests feed the independent real-MySQL acceptance test.
if (process.argv.includes('--wire-json')) console.log(JSON.stringify({ checked, rows, requests: wireRequests }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else console.log(`Cost version target checks passed: ${checked} scenarios`)

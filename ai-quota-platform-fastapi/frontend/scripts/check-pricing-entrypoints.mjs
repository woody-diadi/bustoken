/** Exercise the real billing workspace and calendar with controlled API completions. */
// 使用真实 Vue 响应式与 SFC 编译结果验证状态，不以字符串存在代替交互行为。
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, nextTick, reactive } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'
// 固定解析相对源码路径，测试不依赖调用者工作目录。
const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8')
// 清空有限轮微任务再等待 Vue 更新，使异步回包与同步 watcher 的断言稳定。
const settle = async () => { for (let n = 0; n < 20; n++) await Promise.resolve(); await nextTick() }
// 手动控制回包完成时机，用于复现重复保存和切换企业期间的竞争。
const deferred = () => { let resolve; const promise = new Promise(yes => { resolve = yes }); return { promise, resolve } }
// 记录写请求、查询作用域和提示；测试数据完全在内存，不调用业务接口。
const writes = [], lookups = [], messages = []
// 固定 rules 的成员与顺序，使后续处理有明确输入范围；预留 nextCreate 的阶段状态，由实际命中的处理路径决定其内容；预留 nextCatalog 的阶段状态，由实际命中的处理路径决定其内容；预留 nextImport…
let rules = [], nextCreate, nextCatalog, nextImport, nextPrices, importResult, importFailure
// 最小 API 替身保留企业和规则身份，同时允许指定请求延迟完成。
const api = {
  // 定义方法 rateCatalogs，由调用方按声明参数触发
  async rateCatalogs(owner) { if (nextCatalog) { const value = nextCatalog; nextCatalog = null; return value.promise }; return { items: [{ id: owner * 10, status: 'published', version_no: 1 }] } },
  // 定义方法 quotaEqSettings，由调用方按声明参数触发
  async quotaEqSettings() { return { quota_eq_currency: 'CNY' } },
  // 定义方法 catalogRates，由调用方按声明参数触发
  async catalogRates() { if (nextPrices) { const value = nextPrices; nextPrices = null; return value.promise }; return { items: [], total: 0 } },
  // 定义方法 pricingRules，由调用方按声明参数触发
  async pricingRules(owner, query) { return { items: rules.filter(row => row.enterprise_id === owner && row.provider_id === query.provider_id) } },
  // 定义方法 createPricingRule，由调用方按声明参数触发
  async createPricingRule(owner, body) {
    // 提交体先深拷贝，避免后续编辑表单掩盖实际发出的值。
    writes.push({ owner, body: JSON.parse(JSON.stringify(body)) })
    // 按需挂起创建请求，观察忙碌锁是否拦截第二次点击。
    if (nextCreate) { const value = nextCreate; nextCreate = null; return value.promise }
    // 正常创建返回独立草稿对象，模拟服务端分配版本身份。
    const row = { ...JSON.parse(JSON.stringify(body)), id: 80 + writes.length, enterprise_id: owner, status: 'draft', version_no: 2 }
    // 经 rules.push 累积本轮成员，让后续处理使用完整列表
    rules.push(row); return row
  },
  // 定义方法 simulatePricingRule，由调用方按声明参数触发
  async simulatePricingRule() { return { valuation: { quota_eq_amount: '1' } } },
  // 发布预览只返回快照；确认必须再调用单一组合写入入口。
  async previewPricingPublication(owner, body) { return { preview_key: 'reviewed', rule: rules.find(row => row.id === body.rule_id) || null, catalog: null } },
  // 定义方法 publishPricingPublication，由调用方按声明参数触发
  async publishPricingPublication(owner, body) { assert.equal(body.preview_key, 'reviewed'); const row = rules.find(row => row.id === body.rule_id); return { rule: { ...row, status: 'published' }, catalog: null, published_at: '2026-10-19T10:00:00Z' } },
  // 控制画像和导入完成时机，复现弹窗关闭后或目标变化后的迟到响应。
  async importCatalogPrices() { if (nextImport) { const value = nextImport; nextImport = null; return value.promise }; if (importResult) return importResult; throw importFailure || new Error('atomic-import-rejected') },
}
// 父级权限和企业是响应式输入，后续直接切换以触发真实组件 watcher。
const props = reactive({ enterpriseId: 7, canDraft: true, canPublish: true, initialProviderId: null })
// 固定 bindings 的成员与顺序，使后续处理有明确输入范围
const bindings = {
  api, useRouter: () => ({ push() {} }), PricingRuleEditor: {}, PricingRuleReview: {}, ElMessage: { success: value => messages.push(value), error: value => messages.push(value) },
  toUtcIsoString: value => value.toISOString(), errorMessage: error => error.message,
  useAuthStore: () => ({ isAdmin: false }), useI18n: () => ({ t: key => key }),
  // 记录账号查询的企业/供应商参数，防止只在界面做不完整的前端过滤。
  createLookupLoader: (type, params = {}) => async query => {
    // 经 lookups.push 累积本轮成员，让后续处理使用完整列表
    lookups.push({ type, ...(typeof params === 'function' ? params() : params), ...query })
    // 将 items、total 交还调用方，结束本次处理路径
    return { items: [], total: 0 }
  },
  LazyRemoteSelect: {}, AppPagination: {}, PaygScheduleEditor: {}, TierPricingEditor: {}, PriceImportChanges: {}, ModelsDevImport: {}, PriceExplanation: {}, ElMessageBox: { confirm: async () => {} },
}
// 在可清理的 effect scope 内启动真实组件，验证立即加载和计算状态。
const source = read('src/components/catalog/PaygBillingWorkspace.vue')
// 经 effectScope 准备 scope，供后续回归核对使用
const scope = effectScope()
// 经 scope.run 准备 vm，供后续回归核对使用
const vm = scope.run(() => compileSetup(source, 'PaygBillingWorkspace.vue', bindings).setup(props, { expose() {}, emit() {} }))
// 通过 settle 完成 check-pricing-entrypoints 此阶段的边界操作
await settle()
// 无供应商时不查询账号、不保存规则；默认目录仍属于当前企业。
assert.equal(vm.catalogId.value, 70)
// 核对 vm、accountLookup 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.deepEqual(await vm.accountLookup(), { items: [], total: 0 })
// 核对 lookups、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(lookups.length, 0)
// 通过 vm.saveRule 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.saveRule()
// 核对 writes、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(writes.length, 0)
// 选择供应商后查询必须携带同一企业和供应商身份。
vm.providerId.value = 31
// 通过 vm.changeProvider 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.changeProvider()
// 通过 vm.accountLookup 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.accountLookup({ keyword: 'A' })
// 核对 lookups、at 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.deepEqual(lookups.at(-1), { type: 'providerAccounts', enterprise_id: 7, provider_id: 31, keyword: 'A' })
// 保存倍率后直接进入试算步骤，提交体不得夹带旧供应商基础单价。
vm.ruleForm.upstream_billing_multiplier = '0.8'
// 通过 vm.saveRule 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.saveRule()
// 核对 vm、step、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.step.value, 'preview')
// 核对 vm、ruleDirty、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.ruleDirty.value, false)
// 核对 writes、body、upstream_billing_multiplier 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(writes[0].body.upstream_billing_multiplier, '0.8')
// 核对 writes、body 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal('rate_lines' in writes[0].body, false)
// 编辑后未保存时不能发布上一个版本，重开已保存版本才允许发布。
vm.ruleForm.upstream_billing_multiplier = '0.7'
// 核对 vm、ruleDirty、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.ruleDirty.value, true)
// 通过 vm.publishRule 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.publishRule()
// 核对 vm、selectedRule、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.selectedRule.value.status, 'draft', 'Unsaved edits cannot publish previous values')
// 通过 vm.openRule 完成 check-pricing-entrypoints 此阶段的边界操作
vm.openRule()
// 通过 vm.publishRule 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.publishRule()
// 核对 vm、selectedRule、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.selectedRule.value.status, 'draft', 'Preview cannot publish a draft')
// 通过 vm.confirmPublication 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.confirmPublication()
// 核对 vm、selectedRule、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.selectedRule.value.status, 'published')
// Account contracts only override M and inherit the supplier calendar.
vm.accountId.value = 102
// 通过 vm.changeScope 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.changeScope()
// 经 vm.ruleForm.payg_schedule.models.push 累积本轮成员，让后续处理使用完整列表
vm.ruleForm.payg_schedule.models.push({ temporary: true })
// 通过 vm.saveRule 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.saveRule()
// 核对 writes、at、body、provider_account_id 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(writes.at(-1).body.provider_account_id, 102)
// 核对 writes、at、body、payg_schedule、models 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.deepEqual(writes.at(-1).body.payg_schedule.models, [])
// 原子导入被拒绝后仍留在原对话框，让用户修正输入而非丢失文本。
vm.importOpen.value = true
// 同步 vm.jsonText.value 的阶段状态，使后续读取反映本次处理结果
vm.jsonText.value = '{"format_version":1,"models":[]}'
// 同步 vm.importResult.value 的阶段状态，使后续读取反映本次处理结果
vm.importResult.value = { added: 0, updated: 0, skipped: 0, target: { catalog_id: null, version: null } }
// 通过 vm.applyImport 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.applyImport()
// 核对 vm、importOpen、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.importOpen.value, true)
// Duplicate saves share one request; late success cannot populate another enterprise.
const pending = deferred(); nextCreate = pending
// 保存 originalCount 的阶段状态，供 check-pricing-entrypoints 后续判断与输出使用
const originalCount = writes.length
// 经 vm.saveRule 准备 saving，供后续回归核对使用
const saving = vm.saveRule(); await vm.saveRule()
// 核对 writes、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(writes.length, originalCount + 1)
// 切换企业先清空旧上下文，再分别完成旧写入和新目录读取。
const delayedList = deferred(); nextCatalog = delayedList
// 同步 props.enterpriseId 的阶段状态，使后续读取反映本次处理结果
props.enterpriseId = 8
// 核对 vm、ruleId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.ruleId.value, null)
// 核对 vm、importOpen、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.importOpen.value, false)
// 旧企业迟到的成功回包不得恢复旧规则选择。
pending.resolve({ id: 999, enterprise_id: 7, status: 'draft' })
// 在 check-pricing-entrypoints 此阶段完成表达式求值，保留其声明的副作用
await saving
// 核对 vm、ruleId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.ruleId.value, null)
// 新企业目录回包才可以填入页面，并正确释放本轮忙碌状态。
delayedList.resolve({ items: [{ id: 80, status: 'published', version_no: 1 }] })
// 通过 settle 完成 check-pricing-entrypoints 此阶段的边界操作
await settle()
// 核对 vm、catalogId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.catalogId.value, 80)
// 核对 vm、busy、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.busy.value, false)
// 浏览器复现：清空目标曾留下旧行，迟到画像也不得恢复已关闭/切换目标的价格。
vm.priceOpen.value = true; vm.priceForm.modelId = 7
// 通过 vm.loadPriceEditor 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.loadPriceEditor()
// 核对 vm、priceForm、rows、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.priceForm.rows.length, 7)
// 同步 vm.priceForm.modelId 的阶段状态，使后续读取反映本次处理结果
vm.priceForm.modelId = null
// 核对 vm、priceForm、rows、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.priceForm.rows.length, 0)
// 同步 vm.priceForm.modelId 的阶段状态，使后续读取反映本次处理结果
vm.priceForm.modelId = 7
// 经 deferred 准备 delayedDimensions，供后续回归核对使用
const delayedDimensions = deferred(); nextPrices = delayedDimensions
// 经 vm.loadPriceEditor 准备 loadingEditor，供后续回归核对使用
const loadingEditor = vm.loadPriceEditor(); await settle()
// 同步 vm.priceForm.modelId 的阶段状态，使后续读取反映本次处理结果
vm.priceForm.modelId = 8
// 核对 vm、priceForm、rows、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.priceForm.rows.length, 0)
// 通过 delayedDimensions.resolve 完成 check-pricing-entrypoints 此阶段的边界操作
delayedDimensions.resolve({ items: [{ usage_dimension: 'input_tokens', quantity_unit: 'token' }] })
// 在 check-pricing-entrypoints 此阶段完成表达式求值，保留其声明的副作用
await loadingEditor
// 核对 vm、priceForm、rows、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.priceForm.rows.length, 0, 'Old model dimensions cannot populate new model')
// 原价文件契约只有三档，运行时倍率支持的档位不能冒充可导入的独立原价。
assert.deepEqual(vm.priceTiers, ['default', 'priority', 'batch'])
// 关闭后保留文本，但重开、目标版本改变和重新校验失败都必须撤销旧确认。
vm.importOpen.value = true; vm.jsonText.value = '{"format_version":1,"models":[]}'
// 同步 importResult 的阶段状态，使后续读取反映本次处理结果
importResult = { added: 1, updated: 0, skipped: 0, items: [], target: { catalog_id: 70, version: 2 } }
// 通过 vm.previewImport 完成 check-pricing-entrypoints 此阶段的边界操作
const validPreview = importResult
importResult = { items: [] }
await vm.previewImport()
assert.equal(vm.importResult.value, null, 'A response without a target cannot authorize a write')
importResult = validPreview
await vm.previewImport(); assert.ok(vm.importResult.value)
// 同步 vm.importOpen.value 的阶段状态，使后续读取反映本次处理结果
vm.importOpen.value = false; assert.equal(vm.importResult.value, null)
// 同步 vm.importOpen.value 的阶段状态，使后续读取反映本次处理结果
vm.importOpen.value = true; await vm.previewImport()
// 同步 vm.catalogs.value[0].version 的阶段状态，使后续读取反映本次处理结果
vm.catalogs.value[0].version = 2
// 核对 vm、importResult、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.importResult.value, null)
// 通过 vm.previewImport 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.previewImport(); importResult = null
// 通过 vm.previewImport 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.previewImport()
// 核对 vm、importResult、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.importResult.value, null, 'Failed revalidation cannot retain prior approval')
// 服务端目录冲突与普通网络错误不同，旧确认必须失效，原文继续保留。
importResult = { added: 1, updated: 0, skipped: 0, items: [], target: { catalog_id: 70, version: 2 } }; await vm.previewImport()
// 同步 importResult 的阶段状态，使后续读取反映本次处理结果
importResult = null; importFailure = Object.assign(new Error('target-conflict'), { response: { status: 409 } })
// 通过 vm.applyImport 完成 check-pricing-entrypoints 此阶段的边界操作
await vm.applyImport(); assert.equal(vm.importResult.value, null); assert.ok(vm.jsonText.value)
// 同步 importFailure 的阶段状态，使后续读取反映本次处理结果
importFailure = null
// 经 deferred 准备 delayedPreview，供后续回归核对使用
const delayedPreview = deferred(); nextImport = delayedPreview
// 经 vm.previewImport 准备 previewing，供后续回归核对使用
const previewing = vm.previewImport(); vm.importOpen.value = false
// 通过 delayedPreview.resolve 完成 check-pricing-entrypoints 此阶段的边界操作
delayedPreview.resolve({ added: 1, updated: 0, skipped: 0, items: [] }); await previewing
// 核对 vm、importResult、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(vm.importResult.value, null, 'Closed dialog rejects late preview confirmation')
// 停止作用域以移除 watcher，防止与后续日历测试相互干扰。
scope.stop()
// Account entry carries its explicit pricing scope and restores the current saved rule.
rules = [{ id: 501, enterprise_id: 7, provider_id: 31, provider_account_id: 41, pricing_mode: 'payg', status: 'published', version_no: 3, upstream_billing_multiplier: '0.65', payg_schedule: { timezone: 'UTC', models: [] } }, { id: 502, enterprise_id: 7, provider_id: 31, provider_account_id: null, pricing_mode: 'payg', status: 'published', version_no: 4, upstream_billing_multiplier: '0.9', payg_schedule: { timezone: 'UTC', models: [] } }]
// 将 entryProps 纳入响应式状态，使界面跟随其变化更新
const entryProps = reactive({ enterpriseId: 7, canDraft: true, canPublish: true, initialProviderId: 31, initialAccountId: 41, initialScope: 'account_contract', initialTab: 'supplier' })
// 经 effectScope 准备 entryScope，供后续回归核对使用
const entryScope = effectScope()
// 经 entryScope.run 准备 entry，供后续回归核对使用
const entry = entryScope.run(() => compileSetup(source, 'PaygBillingWorkspace.vue', bindings).setup(entryProps, { expose() {}, emit() {} }))
// 通过 settle 完成 check-pricing-entrypoints 此阶段的边界操作
await settle()
// 核对 entry、accountId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.accountId.value, 41)
// 核对 entry、step、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.step.value, 'supplier')
// 核对 entry、ruleId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.ruleId.value, 501)
// 核对 entry、ruleForm、upstream_billing_multiplier 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.ruleForm.upstream_billing_multiplier, '0.65')
// 同步 entryProps.initialScope 的阶段状态，使后续读取反映本次处理结果
entryProps.initialScope = 'provider_default'
// 通过 settle 完成 check-pricing-entrypoints 此阶段的边界操作
await settle()
// 核对 entry、accountId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.accountId.value, null, 'A source account must not leak into provider-default pricing')
// 核对 entry、ruleId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.ruleId.value, 502)
// 核对 entry、ruleForm、upstream_billing_multiplier 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.ruleForm.upstream_billing_multiplier, '0.9')
// 同步 entry.result.value 的阶段状态，使后续读取反映本次处理结果
entry.result.value = { quota_eq_amount: '1' }
// 同步 entry.simulation.quantities.input_tokens 的阶段状态，使后续读取反映本次处理结果
entry.simulation.quantities.input_tokens = '100'
// 核对 entry、result、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(entry.result.value, null, 'Changing simulation inputs invalidates displayed evidence')
// 通过 entryScope.stop 完成 check-pricing-entrypoints 此阶段的边界操作
entryScope.stop()
// Editing a published catalog previews first, then delegates full-copy draft creation to import.
const manualCalls = [], publicationEvents = []
// 固定 manualCatalog 的成员与顺序，使后续处理有明确输入范围
let manualCatalog = { id: 70, version_no: 1, status: 'published' }
// 固定 manualApi 的成员与顺序，使后续处理有明确输入范围
const manualApi = { ...api,
 // 定义方法 rateCatalogs，由调用方按声明参数触发
 async rateCatalogs() { return { items: [manualCatalog] } },
 // 定义方法 importCatalogPrices，由调用方按声明参数触发
 async importCatalogPrices(owner, body) { manualCalls.push(structuredClone(body)); if (!body.preview) manualCatalog = { id: 71, version_no: 2, status: 'draft' }; return { catalog_id: body.preview ? null : 71, target: { catalog_id: 70, version: 3 }, items: [{ model: 'model-a', dimension: 'input_tokens', old: { price_amount: '1' }, new: { price_amount: '2' } }] } },
 // 原价单项无需供应商，预览与确认分别观察同一目录快照。
 async previewPricingPublication(owner, body) { assert.equal(body.provider_id, null); return { preview_key: 'reviewed', catalog: manualCatalog, rule: null } },
 // 定义方法 publishPricingPublication，由调用方按声明参数触发
 async publishPricingPublication(owner, body) { assert.equal(body.rule_id, null); manualCatalog = { ...manualCatalog, status: 'published' }; return { catalog: manualCatalog, rule: null, published_at: '2026-10-19T10:00:00Z' } }
}
// 经 effectScope 准备 manualScope，供后续回归核对使用
const manualScope = effectScope()
// 经 manualScope.run 准备 manual，供后续回归核对使用
const manual = manualScope.run(() => compileSetup(source, 'PaygBillingWorkspace.vue', { ...bindings, api: manualApi }).setup(reactive({ enterpriseId: 7, canDraft: true, canPublish: true }), { expose() {}, emit: (...args) => publicationEvents.push(args) }))
// 通过 settle 完成 check-pricing-entrypoints 此阶段的边界操作
await settle()
// 通过 manual.modelCache.set 完成 check-pricing-entrypoints 此阶段的边界操作
manual.modelCache.set(7, { value: 7, code: 'model-a' })
// 同步 manual.priceOpen.value 的阶段状态，使后续读取反映本次处理结果
manual.priceOpen.value = true
// 同步 manual.priceForm.modelId 的阶段状态，使后续读取反映本次处理结果
manual.priceForm.modelId = 7
// 同步 manual.priceForm.rows 的阶段状态，使后续读取反映本次处理结果
manual.priceForm.rows = [{ dimension: 'input_tokens', price: '2', unit_size: '1000000' }]
// 通过 manual.savePrice 完成 check-pricing-entrypoints 此阶段的边界操作
await manual.savePrice()
// 核对 manualCalls、at、preview 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manualCalls.at(-1).preview, true)
// 核对 manualCalls、at、catalog_id 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manualCalls.at(-1).catalog_id, null)
// 核对 manual、catalogId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manual.catalogId.value, 70, 'Preview cannot create or switch to a draft')
// 核对 manual、pricePreview、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.ok(manual.pricePreview.value)
// 通过 manual.savePrice 完成 check-pricing-entrypoints 此阶段的边界操作
await manual.savePrice()
// 核对 manualCalls、at、preview 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manualCalls.at(-1).preview, false)
// 核对 manualCalls、at、expected_target 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.deepEqual(manualCalls.at(-1).expected_target, { catalog_id: 70, version: 3 })
// 核对 manual、catalogId、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manual.catalogId.value, 71)
// 核对 manual、selectedCatalog、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manual.selectedCatalog.value.status, 'draft')
// 核对 publicationEvents、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(publicationEvents.length, 0)
// 通过 manual.publishCatalog 完成 check-pricing-entrypoints 此阶段的边界操作
await manual.publishCatalog()
// 核对 publicationEvents、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(publicationEvents.length, 0, 'Opening confirmation cannot publish')
// 通过 manual.confirmPublication 完成 check-pricing-entrypoints 此阶段的边界操作
await manual.confirmPublication()
// 核对 publicationEvents 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(publicationEvents[0][0], 'published')
// 核对 publicationEvents、kind 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(publicationEvents[0][1].kind, 'catalog')
// 核对 manual、publication、catalog 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.ok(manual.publication.catalog)
// 核对 manual、publication、rule 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(manual.publication.rule, '', 'Catalog publication cannot claim a rule was published')
// 通过 manualScope.stop 完成 check-pricing-entrypoints 此阶段的边界操作
manualScope.stop()
// 双草稿默认一个请求；失败保留两项草稿，重试必须重新预览并携带摘要。
let jointFailure = true, jointWrites = [], jointPreviewCount = 0
// 固定 jointCatalog 的成员与顺序，使后续处理有明确输入范围
const jointCatalog = { id: 71, version_no: 2, status: 'draft' }
// 固定 jointRule 的成员与顺序，使后续处理有明确输入范围
const jointRule = { id: 81, version_no: 3, status: 'draft', pricing_mode: 'payg', provider_id: 31, provider_account_id: null, upstream_billing_multiplier: '1', tier_pricing: {}, payg_schedule: { timezone: 'UTC', models: [] } }
// 经 effectScope 准备 jointScope，供后续回归核对使用
const jointScope = effectScope()
// 经 jointScope.run 准备 joint，供后续回归核对使用
const joint = jointScope.run(() => compileSetup(source, 'PaygBillingWorkspace.vue', { ...bindings, api: { ...api,
  // 定义方法 rateCatalogs，由调用方按声明参数触发
  async rateCatalogs() { return { items: [jointCatalog] } },
  // 定义方法 pricingRules，由调用方按声明参数触发
  async pricingRules() { return { items: [jointRule] } },
  // 定义方法 previewPricingPublication，由调用方按声明参数触发
  async previewPricingPublication(owner, body) { jointPreviewCount++; assert.deepEqual(body, { provider_id: 31, provider_account_id: null, catalog_id: 71, rule_id: 81 }); return { preview_key: 'joint-' + jointPreviewCount, catalog: jointCatalog, rule: jointRule } },
  // 定义方法 publishPricingPublication，由调用方按声明参数触发
  async publishPricingPublication(owner, body) { jointWrites.push(body); if (jointFailure) throw Object.assign(new Error('stale'), { response: { status: 409 } }); return { catalog: { ...jointCatalog, status: 'published' }, rule: { ...jointRule, status: 'published' }, published_at: '2026-10-19T10:00:00Z' } },
} }).setup(reactive({ enterpriseId: 7, initialProviderId: 31, canDraft: true, canPublish: true }), { expose() {}, emit() {} }))
// 通过 settle 完成 check-pricing-entrypoints 此阶段的边界操作
await settle()
// 同步 joint.ruleId.value 的阶段状态，使后续读取反映本次处理结果
joint.ruleId.value = 81; joint.openRule()
// 通过 joint.preparePublication 完成 check-pricing-entrypoints 此阶段的边界操作
await joint.preparePublication()
// 核对 jointWrites、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(jointWrites.length, 0)
// 通过 joint.confirmPublication 完成 check-pricing-entrypoints 此阶段的边界操作
await joint.confirmPublication()
// 核对 jointWrites、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(jointWrites.length, 1)
// 核对 joint、selectedCatalog、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.selectedCatalog.value.status, 'draft')
// 核对 joint、selectedRule、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.selectedRule.value.status, 'draft')
// 核对 joint、publication、catalog 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.publication.catalog, 'payg.publicationRejected')
// 核对 joint、publication、rule 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.publication.rule, 'payg.publicationRejected')
// 核对 joint、publicationPreview、value 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.publicationPreview.value, null)
// 通过 joint.confirmPublication 完成 check-pricing-entrypoints 此阶段的边界操作
await joint.confirmPublication()
// 核对 jointWrites、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(jointWrites.length, 1, 'Failed confirmation cannot reuse a stale preview')
// 同步 jointFailure 的阶段状态，使后续读取反映本次处理结果
jointFailure = false
// 通过 joint.preparePublication 完成 check-pricing-entrypoints 此阶段的边界操作
await joint.preparePublication()
// 通过 joint.confirmPublication 完成 check-pricing-entrypoints 此阶段的边界操作
await joint.confirmPublication()
// 核对 jointWrites、length 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(jointWrites.length, 2)
// 核对 jointWrites、preview_key 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(jointWrites[1].preview_key, 'joint-2')
// 核对 joint、selectedCatalog、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.selectedCatalog.value.status, 'published')
// 核对 joint、selectedRule、value、status 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.selectedRule.value.status, 'published')
// 核对 joint、publication、catalog 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.publication.catalog, 'payg.publishedVersionAt')
// 核对 joint、publication、rule 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(joint.publication.rule, 'payg.publishedVersionAt')
// 通过 jointScope.stop 完成 check-pricing-entrypoints 此阶段的边界操作
jointScope.stop()
// Helpers preserve exact decimal strings across weekly and dated windows.
const scheduleSource = read('src/components/catalog/PaygScheduleEditor.vue')
// 将 schedule 纳入响应式状态，使界面跟随其变化更新
const schedule = reactive({ timezone: 'Australia/Sydney', models: [] })
// 经 effectScope 准备 calendarScope，供后续回归核对使用
const calendarScope = effectScope()
// 经 calendarScope.run 准备 calendar，供后续回归核对使用
const calendar = calendarScope.run(() => compileSetup(scheduleSource, 'PaygScheduleEditor.vue', {
  useI18n: bindings.useI18n, createLookupLoader: bindings.createLookupLoader, LazyRemoteSelect: {},
}).setup({ value: schedule, disabled: false }, { expose() {}, emit() {} }))
// 高精度倍率经过复制仍保留原字符串，周历与豁免不得发生浮点舍入。
calendar.addModel()
// 保存 model 的阶段状态，供 check-pricing-entrypoints 后续判断与输出使用
const model = schedule.models[0]
// 同步 model.default_multipliers.input_tokens 的阶段状态，使后续读取反映本次处理结果
model.default_multipliers.input_tokens = '0.123456789123'
// 通过 calendar.addWeekly 完成 check-pricing-entrypoints 此阶段的边界操作
calendar.addWeekly(model); calendar.addException(model)
// 核对 model、weekly、weekdays 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.deepEqual(model.weekly[0].weekdays, [1, 2, 3, 4, 5])
// 核对 model、weekly、multipliers、input_tokens 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(model.weekly[0].multipliers.input_tokens, '0.123456789123')
// 核对 model、exceptions、all_day 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.equal(model.exceptions[0].all_day, true)
// 退出全天模式必须恢复非空时段，避免生成后端必然拒绝的相等端点。
calendar.resetDay(model.exceptions[0], false)
// 核对 model、exceptions、start、end 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
assert.deepEqual([model.exceptions[0].start, model.exceptions[0].end], ['09:00', '16:00'])
// 通过 calendarScope.stop 完成 check-pricing-entrypoints 此阶段的边界操作
calendarScope.stop()
// 真实编译全部计费入口，模板注释或绑定变化也必须保持合法。
for (const file of ['components/catalog/PaygBillingWorkspace.vue', 'components/catalog/PaygScheduleEditor.vue', 'components/catalog/PriceExplanation.vue', 'components/catalog/PricingRuleEditor.vue', 'components/catalog/PricingRuleReview.vue', 'components/supply/workspace/WorkspacePrices.vue']) validateComponent(read('src/' + file), file)
// 两种语言都必须提供未来豁免、快照和未保存修改提示。
for (const language of ['zh-CN', 'en']) {
  // 保存 text 的阶段状态，供 check-pricing-entrypoints 后续判断与输出使用
  const text = JSON.parse(read(`src/locales/${language}/payg.json`)).payg
  // 核对 text、futureHelp、snapshotHelp、saveChangesFirst 满足 check-pricing-entrypoints 的回归契约，失败即停止验收
  assert.ok(text.futureHelp && text.snapshotHelp && text.saveChangesFirst)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Pricing flow passed: scoped contexts, exact factors, calendars, import errors, duplicate saves and tenant races.')

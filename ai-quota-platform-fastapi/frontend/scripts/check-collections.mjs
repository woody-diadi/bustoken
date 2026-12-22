/** Execute actual collection editor: decimal precision, zero prices, identity and scope. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup } from './helpers/vue.mjs'
// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync(new URL('../src/views/catalog/QuotaEqCatalogManagement.vue', import.meta.url), 'utf8')
// 固定 writes 的成员与顺序，使后续处理有明确输入范围
const writes = []
// 固定 collection 的成员与顺序，使后续处理有明确输入范围
const collection = { id: 19, version: 3, display_name: 'Sol', aliases: ['sol', 'sol-fast'], status: 'active', sources: [{ account_model_binding_id: 51, status: 'active' }, { account_model_binding_id: 52, status: 'disabled' }], route_targets: [{ pool_id: 4, provider_id: 6, priority: 100, weight: 1 }], price_plan: { currency: 'USD', prices: { input_tokens: { price: '0.123456789012', unit_size: '1000000' } } } }
// 定义函数 setup，接收 admin = false
function setup(admin = false) {
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(source, 'Collections.vue', {
    // 定义方法 onMounted，由调用方按声明参数触发
    onMounted() {}, useAuthStore: () => ({ isAdmin: admin, enterpriseId: 7, hasCapability: () => true }), useI18n: () => ({ t: key => key }),
    useRoute: () => ({ query: { enterprise_id: '99' } }), useRouter: () => ({ push() {}, replace() {} }), ElMessageBox: { confirm: async () => true },
    rates: { modelCollections: async () => [], modelCollection: async () => structuredClone(collection), collectionSources: async () => [{ id: 51, is_active: true, identity_current: true }], createModelCollection: async body => writes.push(body), updateModelCollection: async (id, body) => writes.push({ id, ...body }) },
    supply: { accountPools: async () => [{ id: 4, provider_id: 6 }] }, normalizePage: value => ({ items: value.items || value, total: value.length || 0 }), enterpriseLookup: () => {}, errorMessage: e => e.message,
    PageContainer: {}, LazyRemoteSelect: {}, AppPagination: {}, PaygBillingWorkspace: {}
  })
  // 将 component、setup、metadataOnly、expose 交还调用方，结束本次处理路径
  return component.setup({ metadataOnly: false }, { expose() {} })
}
// 经 setup 准备 owner，供后续回归核对使用
const owner = setup()
// 核对 owner、enterpriseId、value 满足 check-collections 的回归契约，失败即停止验收
assert.equal(owner.enterpriseId.value, 7)
// 通过 owner.edit 完成 check-collections 此阶段的边界操作
await owner.edit(collection)
// 核对 owner、form、prices、input_tokens、price 满足 check-collections 的回归契约，失败即停止验收
assert.equal(owner.form.prices.input_tokens.price, '0.123456789012')
// 核对 owner、form、currency 满足 check-collections 的回归契约，失败即停止验收
assert.equal(owner.form.currency, 'USD')
// 核对 owner、form、enable 满足 check-collections 的回归契约，失败即停止验收
assert.equal(owner.form.enable, true)
// 同步 owner.form.aliases 的阶段状态，使后续读取反映本次处理结果
owner.form.aliases = ['renamed']
// 同步 owner.form.prices.input_tokens.price 的阶段状态，使后续读取反映本次处理结果
owner.form.prices.input_tokens.price = ''
// 通过 owner.save 完成 check-collections 此阶段的边界操作
await owner.save()
// 核对 writes、id 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes[0].id, 19, 'Rename preserves collection identity')
// 核对 writes、expected_version 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes[0].expected_version, 3, 'Edits send concurrency revision')
// 核对 writes、prices、input_tokens、price 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes[0].prices.input_tokens.price, null, 'Explicit clearing sets zero rather than omitting the dimension')
// 核对 writes、prices、cache_read_tokens、price 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes[0].prices.cache_read_tokens.price, null)
// 核对 writes、prices、input_tokens、unit_size 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes[0].prices.input_tokens.unit_size, '1000000')
// 核对 writes、source_binding_ids 满足 check-collections 的回归契约，失败即停止验收
assert.deepEqual(writes[0].source_binding_ids, [51])
// 核对 writes、route_targets、pool_id 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes[0].route_targets[0].pool_id, 4)
// 经 setup 准备 admin，供后续回归核对使用
const admin = setup(true)
// 通过 admin.edit 完成 check-collections 此阶段的边界操作
await admin.edit(collection)
// 核对 admin、canWrite、value 满足 check-collections 的回归契约，失败即停止验收
assert.equal(admin.canWrite.value, false, 'Wildcard capability cannot grant platform mutation')
// 通过 admin.save 完成 check-collections 此阶段的边界操作
await admin.save()
// 核对 writes、length 满足 check-collections 的回归契约，失败即停止验收
assert.equal(writes.length, 1)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Collections: alias identity, exact decimal round-trip, explicit empty=zero, route/source preservation, optimistic concurrency and admin read-only passed.')

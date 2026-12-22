/** Execute collection routing with real component state and isolated API fixtures. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup } from './helpers/vue.mjs'
// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync(new URL('../src/views/supply/RoutingManagement.vue', import.meta.url), 'utf8')
// 固定 calls 的成员与顺序，使后续处理有明确输入范围
const calls = []
// 定义函数 setup，接收 admin = false
function setup(admin = false) {
  // 固定 auth 的成员与顺序，使后续处理有明确输入范围
  const auth = { isAdmin: admin, isEnterpriseOwner: !admin, enterpriseId: 7 }
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(source, 'RoutingManagement.vue', {
    // 定义方法 onMounted，由调用方按声明参数触发
    onMounted() {}, useAuthStore: () => auth, useI18n: () => ({ t: key => key }),
    useRoute: () => ({ query: admin ? { enterprise_id: '8' } : { enterprise_id: '99' } }), useRouter: () => ({ replace() {} }),
    routing: { policies: async params => { calls.push(['read', params]); return [] }, createPolicy: async body => calls.push(['write', body]), updatePolicy: async (id, body) => calls.push(['update', id, body]), simulate: async body => { calls.push(['simulate', body]); return {} } },
    supply: { accountPools: async () => [] }, governance: { accessKeys: async () => [] },
    createLookupLoader: () => async () => ({ items: [] }), enterpriseLookup: () => {}, normalizePage: value => ({ items: value.items || value }), errorMessage: e => e.message, PageContainer: {}, LazyRemoteSelect: {}
  })
  // 将 component、setup、expose 交还调用方，结束本次处理路径
  return component.setup({}, { expose() {} })
}
// 经 setup 准备 owner，供后续回归核对使用
const owner = setup()
// 通过 owner.load 完成 check-routing-scope 此阶段的边界操作
await owner.load()
// 核对 calls、enterprise_id 满足 check-routing-scope 的回归契约，失败即停止验收
assert.equal(calls[0][1].enterprise_id, 7, 'Owner deep links cannot select another enterprise')
// 通过 owner.edit 完成 check-routing-scope 此阶段的边界操作
owner.edit()
// 通过 Object.assign 完成 check-routing-scope 此阶段的边界操作
Object.assign(owner.form, { collection_id: 12, name: 'Explicit route', targets: [{ pool_id: 1, provider_id: 2, priority: 10, weight: 1 }, { pool_id: 3, provider_id: 4, priority: 20, weight: 2 }], traffic_percent: 50 })
// 通过 owner.save 完成 check-routing-scope 此阶段的边界操作
await owner.save()
// 核对 calls、find、c、targets、length 满足 check-routing-scope 的回归契约，失败即停止验收
assert.equal(calls.find(c => c[0] === 'write')[1].targets.length, 2)
// 核对 calls、find、c、collection_id 满足 check-routing-scope 的回归契约，失败即停止验收
assert.equal(calls.find(c => c[0] === 'write')[1].collection_id, 12)
// 经 setup 准备 admin，供后续回归核对使用
const admin = setup(true)
// 核对 admin、canWrite、value 满足 check-routing-scope 的回归契约，失败即停止验收
assert.equal(admin.canWrite.value, false)
// 通过 admin.load 完成 check-routing-scope 此阶段的边界操作
await admin.load()
// 保存 before 的阶段状态，供 check-routing-scope 后续判断与输出使用
const before = calls.length
// 通过 admin.save 完成 check-routing-scope 此阶段的边界操作
await admin.save(); await admin.simulate()
// 核对 calls、length 满足 check-routing-scope 的回归契约，失败即停止验收
assert.equal(calls.length, before, 'Admin cannot execute writes or simulations')
// 核对 admin、enterpriseId、value 满足 check-routing-scope 的回归契约，失败即停止验收
assert.equal(admin.enterpriseId.value, 8)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Routing scope: owner context, multiple explicit targets, stable collection identity and admin read-only execution passed.')

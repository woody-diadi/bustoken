/** Cache diagnostics retain exact remote identity and reset tenant-owned selections. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { reactive } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup } from './helpers/vue.mjs'
// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync(new URL('../src/components/catalog/CacheAnalyticsPanel.vue', import.meta.url), 'utf8')
// 固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 lookups 的成员与顺序，使后续处理有明确输入范围
const calls = [], lookups = {}
// 经 compileSetup 准备 component，供后续回归核对使用
const component = compileSetup(source, 'CacheAnalyticsPanel.vue', {
  // 定义方法 onBeforeUnmount，由调用方按声明参数触发
  onBeforeUnmount() {}, useI18n: () => ({ t: key => key }),
  accounting: { cacheSummary: async params => { calls.push(params); return {} } },
  createLookupLoader: (type, scope) => { lookups[type] = scope; return async () => ({ items: [] }) },
  cacheRatio: value => value, formatDateTime: value => value, errorMessage: error => error.message,
  InlineError: {}, LazyRemoteSelect: {}
})
// 将 scope 纳入响应式状态，使界面跟随其变化更新
const scope = reactive({ enterprise_id: 7, provider_id: 11, start_at: '2026-10-01T00:00:00Z', end_at: '2026-10-02T00:00:00Z' })
// 经 component.setup 准备 state，供后续回归核对使用
const state = component.setup({ scope }, { expose() {} })
// 通过 Object.assign 完成 check-cache-collection-filters 此阶段的边界操作
Object.assign(state.filters, { collection_id: 19, target_pool_id: 23, remote_model_id: 'Sol ' })
// 通过 state.load 完成 check-cache-collection-filters 此阶段的边界操作
await state.load()
// 核对 calls、collection_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(calls[0].collection_id, 19)
// 核对 calls、target_pool_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(calls[0].target_pool_id, 23)
// 核对 calls、remote_model_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(calls[0].remote_model_id, 'Sol ', 'Remote names preserve case and trailing spaces')
// 核对 calls 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal('model' in calls[0], false)
// 核对 lookups、modelCollections、enterprise_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(lookups.modelCollections().enterprise_id, 7)
// 核对 lookups、accountPools、provider_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(lookups.accountPools().provider_id, 11)
// 同步 scope.provider_id 的阶段状态，使后续读取反映本次处理结果
scope.provider_id = 12
// 核对 state、filters、target_pool_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(state.filters.target_pool_id, null)
// 核对 state、filters、collection_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(state.filters.collection_id, 19)
// 同步 scope.enterprise_id 的阶段状态，使后续读取反映本次处理结果
scope.enterprise_id = 8
// 核对 state、filters、collection_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(state.filters.collection_id, null)
// 核对 state、filters、remote_model_id 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(state.filters.remote_model_id, '')
// 核对 state、result、value 满足 check-cache-collection-filters 的回归契约，失败即停止验收
assert.equal(state.result.value, null, 'Old scope results are invalidated')
// 通过 console.log 输出此处的诊断或检查结果
console.log('Cache collection filters: stable collection, actual pool, exact remote identity and tenant reset passed.')

/** Exercise source/target/tenant invalidation using actual Vue setup and controlled async responses. */
import assert from 'node:assert/strict'
// 复用 ../src/utils/priceImportSession.js 的正式接口，避免在本模块复制其实现
import { readPriceImportSession, savePriceImportSession } from '../src/utils/priceImportSession.js'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, nextTick, reactive } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'
// 为 read 固定可复用的处理边界，调用时再执行函数体
const read = name => readFileSync(new URL('../src/components/catalog/' + name, import.meta.url), 'utf8')
// 为 settle 固定可复用的处理边界，调用时再执行函数体
const settle = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); await nextTick() }
// 为 deferred 固定可复用的处理边界，调用时再执行函数体
const deferred = () => { let resolve; return { promise: new Promise(done => { resolve = done }), resolve: value => resolve(value) } }
// 固定 requests 的成员与顺序，使后续处理有明确输入范围；固定 emits 的成员与顺序，使后续处理有明确输入范围；固定 snapshots 的成员与顺序，使后续处理有明确输入范围
const requests = [], emits = [], snapshots = ['a'.repeat(64), 'b'.repeat(64)]
// 预留 pending 的阶段状态，由实际命中的处理路径决定其内容；保存 refreshed 的阶段状态，供 check-fast-pricing 后续判断与输出使用；保存 rejectPreview 的阶段状态，供 check-f…
let pending, refreshed = false, rejectPreview = false, rejectStatus = null
// 固定 rates 的成员与顺序，使后续处理有明确输入范围
const rates = {
 // 定义方法 modelsDevProviders，由调用方按声明参数触发
 async modelsDevProviders(owner, params) { if (params.refresh) refreshed = true; return { snapshot_id: snapshots[Number(refreshed)], fetched_at: '2026-10-19', items: [{ id: 'provider', name: 'Provider' }] } },
 // 定义方法 modelsDevModels，由调用方按声明参数触发
 async modelsDevModels(owner, params) { requests.push({ owner, params }); return { snapshot_id: snapshots[0], fetched_at: '2026-10-19', items: [], total: 0 } },
 // 定义方法 importModelsDev，由调用方按声明参数触发
 async importModelsDev(owner, body) { if (rejectPreview) throw Object.assign(new Error('revalidation-failed'), { response: { status: rejectStatus } }); requests.push({ owner, body: structuredClone(body) }); if (pending) { const next = pending; pending = null; return next.promise }; return { blocked: false, preview_token: 'c'.repeat(64), catalog_id: 100, items: [] } },
}
// 将 props 纳入响应式状态，使界面跟随其变化更新
const props = reactive({ enterpriseId: 7, catalogId: 70, catalogStatus: 'draft', canDraft: true, canManageMetadata: true })
// 经 effectScope 准备 scope，供后续回归核对使用
const scope = effectScope()
// 经 scope.run 准备 vm，供后续回归核对使用
const vm = scope.run(() => compileSetup(read('ModelsDevImport.vue'), 'ModelsDevImport.vue', { readPriceImportSession, savePriceImportSession, rates, createLookupLoader: () => async () => ({ items: [], total: 0 }), useI18n: () => ({ t: key => key }), errorMessage: error => error.message, LazyRemoteSelect: {}, PriceImportChanges: {} }).setup(props, { expose() {}, emit: (...args) => emits.push(args) }))
// 通过 settle 完成 check-fast-pricing 此阶段的边界操作
await settle()
// 通过 vm.fetchRows 完成 check-fast-pricing 此阶段的边界操作
await vm.fetchRows()
// 核对 requests、length 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(requests.length, 0, 'No source models are requested without a provider')
// 同步 vm.provider.value 的阶段状态，使后续读取反映本次处理结果
vm.provider.value = 'provider'
// 固定 first 的成员与顺序，使后续处理有明确输入范围
const first = { model_id: 'vendor/model-a', service_tier: 'default', target_model: 'local', prices: { input_tokens: { price: '0', unit_size: '1000000' }, output_tokens: { price: '2', unit_size: '1000000' } } }
// 通过 vm.toggle 完成 check-fast-pricing 此阶段的边界操作
vm.toggle(first, true)
// 同步 vm.rows.value 的阶段状态，使后续读取反映本次处理结果
vm.rows.value = [{ ...first, model_id: 'vendor/model-b' }]
// 通过 vm.selectPage 完成 check-fast-pricing 此阶段的边界操作
vm.selectPage()
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 2)
// 通过 vm.previewImport 完成 check-fast-pricing 此阶段的边界操作
await vm.previewImport()
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.ok(vm.preview.value)
// 用户重新预览遇到失败时，已选数据保留，但旧成功确认不能继续用于应用。
rejectPreview = true; await vm.previewImport()
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null); assert.equal(vm.selected.size, 2)
// 同步 rejectPreview 的阶段状态，使后续读取反映本次处理结果
rejectPreview = false; await vm.previewImport()
// 核对 requests、at、body、selections、length 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(requests.at(-1).body.selections.length, 2)
// 同步 vm.selected.get(vm.key(first)).dimensions 的阶段状态，使后续读取反映本次处理结果
vm.selected.get(vm.key(first)).dimensions = ['input_tokens']
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null, 'Dimension selection invalidates preview immediately')
// 通过 vm.previewImport 完成 check-fast-pricing 此阶段的边界操作
await vm.previewImport()
// 同步 props.catalogId 的阶段状态，使后续读取反映本次处理结果
props.catalogId = 71
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null, 'Target draft change invalidates preview')
// 通过 vm.previewImport 完成 check-fast-pricing 此阶段的边界操作
await vm.previewImport()
// 通过 vm.loadProviders 完成 check-fast-pricing 此阶段的边界操作
await vm.loadProviders(true)
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null, 'Source refresh invalidates preview')
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 2, 'Manual refresh preserves explicit choices')
// 经 deferred 准备 late，供后续回归核对使用
const late = deferred(); pending = late
// 经 vm.previewImport 准备 previewing，供后续回归核对使用
const previewing = vm.previewImport()
// 同步 vm.selected.get(vm.key(first)).target_model 的阶段状态，使后续读取反映本次处理结果
vm.selected.get(vm.key(first)).target_model = 'other-local'
// 通过 late.resolve 完成 check-fast-pricing 此阶段的边界操作
late.resolve({ blocked: false, preview_token: 'stale' })
// 在 check-fast-pricing 此阶段完成表达式求值，保留其声明的副作用
await previewing
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null, 'Late preview cannot restore obsolete target approval')
// 同步 props.catalogStatus 的阶段状态，使后续读取反映本次处理结果
props.catalogStatus = 'published'
// 通过 vm.previewImport 完成 check-fast-pricing 此阶段的边界操作
await vm.previewImport()
// 核对 requests、at、body、catalog_id 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(requests.at(-1).body.catalog_id, null, 'Published catalogs use full-copy draft import')
// 服务端返回来源/目标冲突后不能继续使用旧 token；重做预览后才可应用。
rejectPreview = true; rejectStatus = 409; await vm.applyImport()
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null); assert.equal(vm.selected.size, 2)
// 同步 rejectPreview 的阶段状态，使后续读取反映本次处理结果
rejectPreview = false; rejectStatus = null; await vm.previewImport()
// 通过 vm.applyImport 完成 check-fast-pricing 此阶段的边界操作
await vm.applyImport()
// 核对 requests、at、body、preview 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(requests.at(-1).body.preview, false)
// 核对 requests、at、body、preview_token 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(requests.at(-1).body.preview_token, 'c'.repeat(64))
// 核对 emits、at 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(emits.at(-1)[0], 'imported')
// Closing retains selections but revokes preview authorization; reopening requires a fresh preview.
await vm.previewImport()
// 同步 props.active 的阶段状态，使后续读取反映本次处理结果
props.active = false
// 通过 settle 完成 check-fast-pricing 此阶段的边界操作
await settle()
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null)
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 2)
// 同步 props.active 的阶段状态，使后续读取反映本次处理结果
props.active = true
// 通过 vm.changeProvider 完成 check-fast-pricing 此阶段的边界操作
vm.changeProvider()
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 0)
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null)
// 通过 vm.toggle 完成 check-fast-pricing 此阶段的边界操作
vm.toggle(first, true)
// 同步 props.enterpriseId 的阶段状态，使后续读取反映本次处理结果
props.enterpriseId = 8
// 通过 settle 完成 check-fast-pricing 此阶段的边界操作
await settle()
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 0)
// 核对 vm、provider、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.provider.value, '')
// 同步 props.sessionKey 的阶段状态，使后续读取反映本次处理结果
props.sessionKey = 'user-a:8'; await settle()
// 同步 vm.provider.value 的阶段状态，使后续读取反映本次处理结果
vm.provider.value = 'provider'; vm.changeProvider(); vm.toggle(first, true)
// 同步 props.active 的阶段状态，使后续读取反映本次处理结果
props.active = false; await settle()
// 经 readPriceImportSession 准备 remembered，供后续回归核对使用
const remembered = readPriceImportSession('user-a:8')
// 核对 remembered、selections、length 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(remembered.selections.length, 1)
// 核对 remembered 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal('preview_token' in remembered, false)
// 核对 remembered 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal('preview' in remembered, false)
// 同步 props.sessionKey 的阶段状态，使后续读取反映本次处理结果
props.sessionKey = 'user-b:8'; await settle()
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 0, 'Import intentions are isolated by user as well as enterprise')
// 同步 props.sessionKey 的阶段状态，使后续读取反映本次处理结果
props.sessionKey = 'user-a:8'; await settle()
// 核对 vm、selected、size 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.selected.size, 1)
// 核对 vm、preview、value 满足 check-fast-pricing 的回归契约，失败即停止验收
assert.equal(vm.preview.value, null, 'Restored intent must never restore an apply authorization')
// 通过 scope.stop 完成 check-fast-pricing 此阶段的边界操作
scope.stop()
// 逐项处理 ，限定本轮处理的输入范围
for (const name of ['ModelsDevImport.vue', 'ServiceTierPolicy.vue', 'ServiceTierAudit.vue', 'PriceImportChanges.vue', 'TierPricingEditor.vue']) validateComponent(read(name), name)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Fast pricing regressions passed: provider gate, cross-page selection, partial dimensions, source/target changes, stale completion, published-copy target, explicit apply, provider and enterprise isolation.')

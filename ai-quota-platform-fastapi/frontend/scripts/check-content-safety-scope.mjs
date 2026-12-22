/** Exercise the real workspace setup with delayed responses and enterprise changes. */
import assert from 'node:assert/strict'
// F10 提交门禁使用实际校验器，保留原有权限和竞态验收。
import { validateNumericFields } from '../src/utils/numericInput.js'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, reactive } from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 ../src/composables/useEnterpriseScope.js 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../src/composables/useEnterpriseScope.js'
// 复用 ../src/utils/requestLifecycle.js 的正式接口，避免在本模块复制其实现
import { createRequestLifecycle } from '../src/utils/requestLifecycle.js'
// 复用 ../src/utils/display.js 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../src/utils/display.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, compileSetup, createLocalizedApp, validateComponent } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/platform/ContentSafetyOperations.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const source = readFileSync(filename, 'utf8')
// 通过 validateComponent 完成 check-content-safety-scope 此阶段的边界操作
validateComponent(source, filename)

/** Manually settle requests without network calls, timers, or business data. */
function deferred() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let resolve, reject
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  // 结束当前分支并向调用方传递结果或错误。
  return { promise, resolve, reject }
}

/** Give nested page callbacks a chance to complete after explicit promise settlement. */
async function flush() { for (let index = 0; index < 20; index++) await Promise.resolve() }

/** Build a distinct enterprise workspace, keeping revisions identical to expose misrouting. */
function workspace(enterprise, version = 1) {
  // 结束当前分支并向调用方传递结果或错误。
  return {
    enterprise_id: enterprise, active_version: version, cache_version: version,
    draft_revision: 1, has_draft: version > 0, cache: { consistent: true }, history: [],
    // 与实际工作区保持相同数值默认值，保存校验不可由缺字段夹具绕过。
    draft: { policy: { marker: enterprise, max_content_chars: 10000, llm_timeout_ms: 30000, llm_temperature: 0, llm_max_tokens: 512 }, detection_rules: [], masking_rules: [], cel_rules: [], providers: [] },
  }
}

/** Instantiate the actual Vue setup; replace only external dependencies and lifecycle hooks. */
function setup({ isAdmin = true, enterpriseId = null, contentSafetyAllowed = true } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const calls = [], dialogs = [], messages = [], unmount = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const auth = reactive({ isAdmin, enterpriseId })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const api = Object.fromEntries([
    'workspace', 'events', 'statistics', 'saveWorkspace', 'publish', 'rollback', 'refreshCache',
    'previewText', 'previewFile', 'diagnoseProvider', 'updateProviderCredential',
  ].map(method => [method, (...args) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const pending = deferred()
    // 经 calls.push 累积本轮成员，让后续处理使用完整列表
    calls.push({ method, args, ...pending })
    // 结束当前分支并向调用方传递结果或错误。
    return pending.promise
  }]))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const bindings = {
    validateNumericFields, useEnterpriseScope, createRequestLifecycle, translatedValue, formatPercent: value => `${value}%`,
    useAuthStore: () => auth, useI18n: () => ({ t: key => key }), contentSafety: api,
    // Each operation receives the same independently replaceable capability as production.
    // 每次操作读取当前测试权益，保留撤权负例而非固定放行。
    useLicensingCapabilities: () => ({ allowed: () => contentSafetyAllowed, reason: action => `denied:${action}`, refresh: async () => {}, ensure: async () => contentSafetyAllowed }),
    // 定义方法 enterpriseLookup，由调用方按声明参数触发
    enterpriseLookup() {}, lookupLoaders: { accountPools() {}, modelCollections() {} },
    ElMessage: { warning: message => messages.push(message), success: message => messages.push(message) },
    ElMessageBox: { confirm: () => { const dialog = deferred(); dialogs.push(dialog); return dialog.promise } },
    // 定义方法 onMounted，由调用方按声明参数触发
    onMounted() {}, onBeforeUnmount: callback => unmount.push(callback),
  }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const name of [
    'ContentSafetyRuleAction', 'ContentIntegrity', 'ContentSafetyReviewUsage', 'Delete', 'Plus', 'Refresh',
    'LazyRemoteSelect', 'PageContainer', 'AppPagination', 'NumericInput', 'LineChart',
    'ContentSafetyCoverage', 'ContentSafetyProviderStatistics',
  ]) bindings[name] = {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const component = compileSetup(source, filename, bindings)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = effectScope()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const view = scope.run(() => component.setup({}, { expose() {} }))
  // 结束当前分支并向调用方传递结果或错误。
  return { view, auth, calls, dialogs, messages, close: () => { unmount.forEach(callback => callback()); scope.stop() } }
}

/** Resolve a complete enterprise load with identifiable events and statistics. */
async function finishLoad(calls, enterprise, version = 1) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const call of calls) {
    // 根据当前状态选择对应的界面或交互分支。
    if (call.method === 'workspace') call.resolve(workspace(enterprise, version))
    // 根据当前状态选择对应的界面或交互分支。
    if (call.method === 'events') call.resolve({ items: [{ enterprise }], total: enterprise })
    // 根据当前状态选择对应的界面或交互分支。
    if (call.method === 'statistics') call.resolve({ summary: { total: enterprise }, trend: [] })
  }
  // 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
  await flush()
}

// No enterprise: no requests or writes; empty state never reports a mismatch.
const page = setup()
// 初始化或更新当前状态，供后续渲染和交互使用。
const view = page.view
// 通过 view.loadAll 完成 check-content-safety-scope 此阶段的边界操作
await view.loadAll()
// 通过 view.saveDraft 完成 check-content-safety-scope 此阶段的边界操作
await view.saveDraft()
// 通过 view.publishDraft 完成 check-content-safety-scope 此阶段的边界操作
await view.publishDraft()
// 通过 view.refreshCache 完成 check-content-safety-scope 此阶段的边界操作
await view.refreshCache()
// 同步 view.previewFile.value 的阶段状态，使后续读取反映本次处理结果
view.previewFile.value = new Blob(['synthetic'])
// 通过 view.runFilePreview 完成 check-content-safety-scope 此阶段的边界操作
await view.runFilePreview()
// 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(page.calls.length, 0)
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, false)
// 核对 view、cacheStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.cacheStatus.value, 'contentSafety.selectEnterprise')

// B completes before A; the late A workspace, events, and statistics must all be ignored.
view.enterpriseId.value = 1
// 初始化或更新当前状态，供后续渲染和交互使用。
const first = page.calls.splice(0)
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, false)
// 通过 view.saveDraft 完成 check-content-safety-scope 此阶段的边界操作
await view.saveDraft()
// 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(page.calls.length, 0)
// 同步 view.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
view.enterpriseId.value = 2
// 初始化或更新当前状态，供后续渲染和交互使用。
const second = page.calls.splice(0)
// 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
await finishLoad(second, 2)
// 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
await finishLoad(first, 1)
// 核对 view、state、enterprise_id 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.state.enterprise_id, 2)
// 核对 view、workspace、policy、marker 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspace.policy.marker, 2)
// 核对 view、events、items、enterprise 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.events.items[0].enterprise, 2)
// 核对 view、statistics、summary、total 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.statistics.summary.total, 2)
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, true)
// A platform overview never runs writes or external model tests.
await view.saveDraft(); await view.publishDraft(); await view.runTextPreview(); await view.runFilePreview(); await view.refreshCache()
// 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(page.calls.length, 0)
// Subsequent write races use an authenticated enterprise operator.
page.auth.isAdmin = false
// 经 view.saveDraft 准备 save，供后续回归核对使用
const save = view.saveDraft()
// 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
await flush()
// 初始化或更新当前状态，供后续渲染和交互使用。
const saved = page.calls.shift()
// 核对 saved、method 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(saved.method, 'saveWorkspace')
// 核对 saved、args、enterprise_id 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(saved.args[0].enterprise_id, undefined)
// 核对 saved、args、workspace、policy、marker 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(saved.args[0].workspace.policy.marker, 2)
// 核对 saved、args、expected_draft_revision 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(saved.args[0].expected_draft_revision, 1)

// A successful old save must not reload or clear the loading state of the next enterprise.
view.enterpriseId.value = 3
// 初始化或更新当前状态，供后续渲染和交互使用。
const third = page.calls.splice(0)
// 通过 saved.resolve 完成 check-content-safety-scope 此阶段的边界操作
saved.resolve({})
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await save
// 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(page.calls.length, 0)
// 核对 view、loading、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.loading.value, true)
// 核对 view、saving、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.saving.value, false)
// 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
await finishLoad(third, 3, 0)
// 核对 view、draftStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.draftStatus.value, 'contentSafety.unpublished')
// 核对 view、cacheStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.cacheStatus.value, 'contentSafety.notApplicable')
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, true)

// Same-enterprise refreshes also accept only the newest response, including errors.
const older = view.loadWorkspace(), newer = view.loadWorkspace()
// 初始化或更新当前状态，供后续渲染和交互使用。
const oldRead = page.calls.shift(), newRead = page.calls.shift()
// 通过 newRead.resolve 完成 check-content-safety-scope 此阶段的边界操作
newRead.resolve(workspace(3, 4)); await newer
// 通过 oldRead.reject 完成 check-content-safety-scope 此阶段的边界操作
oldRead.reject(new Error('stale failure')); await older
// 核对 view、state、active_version 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.state.active_version, 4)
// 核对 view、workspaceStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceStatus.value, 'ready')
// 核对 view、errorMessage、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.errorMessage.value, '')
// 同步 view.state.cache.consistent 的阶段状态，使后续读取反映本次处理结果
view.state.cache.consistent = false
// 核对 view、cacheStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.cacheStatus.value, 'contentSafety.inconsistent')
// 同步 view.state.cache 的阶段状态，使后续读取反映本次处理结果
view.state.cache = {}
// 核对 view、cacheStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.cacheStatus.value, 'contentSafety.statusUnknown')
// 同步 view.state.cache.consistent 的阶段状态，使后续读取反映本次处理结果
view.state.cache.consistent = true
// 核对 view、cacheStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.cacheStatus.value, 'contentSafety.invalidationSent')

// A returned enterprise mismatch must fail closed, even if versions/revisions match.
const mismatched = view.loadWorkspace()
// 通过 page.calls.shift().resolve 完成 check-content-safety-scope 此阶段的边界操作
page.calls.shift().resolve(workspace(99))
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await mismatched
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, false)
// 核对 view、workspaceStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceStatus.value, 'error')
// 通过 view.saveDraft 完成 check-content-safety-scope 此阶段的边界操作
await view.saveDraft()
// 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(page.calls.length, 0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const retry = view.loadWorkspace()
// 通过 page.calls.shift().resolve 完成 check-content-safety-scope 此阶段的边界操作
page.calls.shift().resolve(workspace(3))
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await retry
// 核对 view、errorMessage、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.errorMessage.value, '')

// Changing enterprise while a publish/rollback confirmation is open prevents submission.
for (const action of ['publishDraft', 'rollback']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = action === 'rollback' ? view.rollback({ version: 1 }) : view.publishDraft()
  // 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
  await flush()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const dialog = page.dialogs.shift()
  // 同步 view.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
  view.enterpriseId.value += 1
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reads = page.calls.splice(0)
  // 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
  await finishLoad(reads, view.enterpriseId.value)
  // 通过 dialog.resolve 完成 check-content-safety-scope 此阶段的边界操作
  dialog.resolve()
  // 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
  await result
  // 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
  assert.equal(page.calls.length, 0)
}

// An explicit cancellation is not a load error and leaves the current workspace usable.
const canceled = view.publishDraft()
// 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
await flush()
// 通过 page.dialogs.shift().reject 完成 check-content-safety-scope 此阶段的边界操作
page.dialogs.shift().reject('cancel')
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await canceled
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, true)
// 核对 view、publishing、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.publishing.value, false)
// 核对 view、errorMessage、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.errorMessage.value, '')

// Text and file previews share a result channel; a late text result cannot replace the file result.
view.previewForm.content = 'synthetic preview'
// 初始化或更新当前状态，供后续渲染和交互使用。
const textPreview = view.runTextPreview()
// 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
await flush()
// 初始化或更新当前状态，供后续渲染和交互使用。
const textCall = page.calls.shift()
// 同步 view.previewFile.value 的阶段状态，使后续读取反映本次处理结果
view.previewFile.value = new Blob(['synthetic file'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const filePreview = view.runFilePreview()
// 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
await flush()
// 初始化或更新当前状态，供后续渲染和交互使用。
const fileCall = page.calls.shift()
// 通过 fileCall.resolve 完成 check-content-safety-scope 此阶段的边界操作
fileCall.resolve({ marker: 'file' }); await filePreview
// 通过 textCall.resolve 完成 check-content-safety-scope 此阶段的边界操作
textCall.resolve({ marker: 'text' }); await textPreview
// 核对 view、previewResult、value、marker 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.previewResult.value.marker, 'file')
// 核对 view、previewing、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.previewing.value, false)

// Clearing the enterprise invalidates all pending work and removes preview input/results.
const pendingPreview = view.runTextPreview()
// 通过 flush 完成 check-content-safety-scope 此阶段的边界操作
await flush()
// 初始化或更新当前状态，供后续渲染和交互使用。
const previewCall = page.calls.shift()
// 同步 view.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
view.enterpriseId.value = null
// 通过 previewCall.reject 完成 check-content-safety-scope 此阶段的边界操作
previewCall.reject({ response: { data: { data: { marker: 'old private result' } } } })
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await pendingPreview
// 核对 view、previewForm、content 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.previewForm.content, '')
// 核对 view、previewFile、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.previewFile.value, null)
// 核对 view、previewResult、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.previewResult.value, null)
// 核对 view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.workspaceReady.value, false)
// 核对 view、loading、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.loading.value, false)
// 核对 view、previewing、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.previewing.value, false)
// 核对 view、cacheStatus、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.cacheStatus.value, 'contentSafety.selectEnterprise')
// 核对 page、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(page.calls.length, 0)

// Unmount invalidates a pending response; a different component cannot inherit its state.
view.enterpriseId.value = 7
// 初始化或更新当前状态，供后续渲染和交互使用。
const last = page.calls.splice(0)
// 通过 page.close 完成 check-content-safety-scope 此阶段的边界操作
page.close()
// 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
await finishLoad(last, 7)
// 核对 view、state、enterprise_id 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(view.state.enterprise_id, null)

// Losing the component prevents new policy writes and external previews while history remains readable.
const restricted = setup({ isAdmin: false, enterpriseId: 8, contentSafetyAllowed: false })
// 经 restricted.view.loadAll 准备 restrictedLoad，供后续回归核对使用
const restrictedLoad = restricted.view.loadAll()
// 经 restricted.calls.splice 准备 restrictedReads，供后续回归核对使用
const restrictedReads = restricted.calls.splice(0)
// 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
await finishLoad(restrictedReads, 8)
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await restrictedLoad
// 通过 restricted.calls.splice 完成 check-content-safety-scope 此阶段的边界操作
restricted.calls.splice(0)
// 通过 restricted.messages.splice 完成 check-content-safety-scope 此阶段的边界操作
restricted.messages.splice(0)
// 通过 restricted.view.saveDraft 完成 check-content-safety-scope 此阶段的边界操作
await restricted.view.saveDraft()
// 核对 restricted、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(restricted.calls.length, 0)
// 核对 restricted、messages、includes 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.ok(restricted.messages.includes('denied:security.content_safety'))
// 通过 restricted.view.runTextPreview 完成 check-content-safety-scope 此阶段的边界操作
await restricted.view.runTextPreview()
// 核对 restricted、calls、length 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(restricted.calls.length, 0)
// 核对 restricted、messages、at 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(restricted.messages.at(-1), 'denied:security.content_safety')
// 通过 restricted.close 完成 check-content-safety-scope 此阶段的边界操作
restricted.close()

// Enterprise owners retain their authenticated scope without administrator query/body fields.
const owner = setup({ isAdmin: false, enterpriseId: 8 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const ownerLoad = owner.view.loadAll()
// 初始化或更新当前状态，供后续渲染和交互使用。
const ownerReads = owner.calls.splice(0)
// 核对 ownerReads、args 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.deepEqual(ownerReads[0].args[0], {})
// 通过 finishLoad 完成 check-content-safety-scope 此阶段的边界操作
await finishLoad(ownerReads, 8)
// 在 check-content-safety-scope 此阶段完成表达式求值，保留其声明的副作用
await ownerLoad
// 核对 owner、view、workspaceReady、value 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(owner.view.workspaceReady.value, true)
// 核对 owner、view、scopedBody、comment、enterprise_id 满足 check-content-safety-scope 的回归契约，失败即停止验收
assert.equal(owner.view.scopedBody({ comment: 'synthetic' }).enterprise_id, undefined)
// 通过 owner.close 完成 check-content-safety-scope 此阶段的边界操作
owner.close()

// Render the real status cards in both languages; unloaded state must not resemble a version error.
const statusTemplate = source.match(/<div class="status-grid">[\s\S]*?<\/div>/)[0]
// 初始化或更新当前状态，供后续渲染和交互使用。
const Status = compileComponent(`<template>${statusTemplate}</template><script setup>
  // 引入当前页面所需依赖，保持模块边界清晰。
  import { useI18n } from 'vue-i18n'
  defineProps(['workspaceReady', 'state', 'draftStatus', 'cacheStatus'])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { t } = useI18n()
</script>`, 'ContentSafetyStatusRegression.vue')
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const catalog = JSON.parse(readFileSync(`src/locales/${locale}/content_safety.json`, 'utf8'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = catalog.contentSafety
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const key of ['loadingWorkspace', 'unpublished', 'unpublishedHelp', 'notApplicable', 'statusUnknown', 'invalidationSent', 'workspaceScopeMismatch']) assert.ok(messages[key])
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const [ready, version, consistent, draft, cache] of [
    [false, 0, undefined, 'selectEnterprise', 'selectEnterprise'],
    [false, 0, undefined, 'loadingWorkspace', 'loadingWorkspace'],
    [false, 0, undefined, 'loadFailed', 'loadFailed'],
    [true, 0, true, 'unpublished', 'notApplicable'],
    [true, 1, true, 'synced', 'invalidationSent'],
    [true, 2, false, 'synced', 'inconsistent'],
  ]) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const app = createLocalizedApp(Status, {
      workspaceReady: ready, state: { active_version: version, cache_version: version, cache: { consistent } },
      draftStatus: messages[draft], cacheStatus: messages[cache],
    }, locale, catalog)
    // 通过 app.component 完成 check-content-safety-scope 此阶段的边界操作
    app.component('ElCard', { template: '<div><slot /></div>' })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const html = await renderToString(app)
    // 核对 html、includes、messages、cache 满足 check-content-safety-scope 的回归契约，失败即停止验收
    assert.ok(html.includes(messages[cache]))
    // 核对 html、includes 满足 check-content-safety-scope 的回归契约，失败即停止验收
    assert.equal(html.includes('class="danger"'), ready && consistent === false)
    // 根据当前状态选择对应的界面或交互分支。
    if (!ready) { assert.ok(!html.includes('v0')); assert.ok(!html.includes(messages.inconsistent)) }
  }
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Content safety empty state, tenant races, guarded writes, confirmations, previews, and teardown passed.')

/** Compile/render the real panel and execute the real page's isolated status channel. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, compileSetup, createLocalizedApp, validateComponent } from './helpers/vue.mjs'
// 复用 ../src/utils/requestLifecycle.js 的正式接口，避免在本模块复制其实现
import { createRequestLifecycle } from '../src/utils/requestLifecycle.js'
// 复用 ../src/utils/requestAuditRecording.js 的正式接口，避免在本模块复制其实现
import { recordingSummary } from '../src/utils/requestAuditRecording.js'
// 为 read 固定可复用的处理边界，调用时再执行函数体
const read = path => fs.readFileSync(path, 'utf8')
// 保存 panelName 的阶段状态，供 check-request-audit-recording 后续判断与输出使用
const panelName = 'src/views/platform/RequestAuditRecording.vue'
// 保存 pageName 的阶段状态，供 check-request-audit-recording 后续判断与输出使用
const pageName = 'src/views/platform/RequestAudit.vue'
// 保存 detailName 的阶段状态，供 check-request-audit-recording 后续判断与输出使用
const detailName = 'src/views/platform/RequestAuditDetail.vue'
// 经 compileComponent 准备 panel，供后续回归核对使用
const panel = compileComponent(read(panelName), panelName, { bindings: { recordingSummary } })
// 固定 value 的成员与顺序，使后续处理有明确输入范围
const value = {
  instance_id: 'audit-consumer', recording: 'unknown',
  database_backlog: { pending: 42, oldest_age_seconds: 65 }, spool: { files: 8 },
  instances: [
    { instance_id: 'gateway-1', recording: 'unavailable', counts: { gaps: 3 }, observed_at: '2026-10-23T12:00:00Z' },
    { instance_id: 'gateway-2', recording: 'spool', counts: { gaps: 0 }, observed_at: '2026-10-23T12:00:01Z' }
  ]
}
// 核对 Object、values、recordingSummary、value、slice 满足 check-request-audit-recording 的回归契约，失败即停止验收
assert.deepEqual(Object.values(recordingSummary(value)).slice(0, 7), [1, 1, 3, 42, 8, 65, 'error'])
// 核对 recordingSummary、value、instances、gaps 满足 check-request-audit-recording 的回归契约，失败即停止验收
assert.equal(recordingSummary({ ...value, ...value.instances[0] }).gaps, 3, 'Do not double count the same process')
// 核对 recordingSummary、database_backlog、state、pending 满足 check-request-audit-recording 的回归契约，失败即停止验收
assert.equal(recordingSummary({ database_backlog: { state: 'unavailable' } }).pending, null)
// 固定 passThrough 的成员与顺序，使后续处理有明确输入范围
const passThrough = { setup: (_, { slots }) => () => Vue.h('div', slots.default?.()) }
// 逐项处理 ，限定本轮处理的输入范围
for (const locale of ['zh-CN', 'en']) {
  // 经 JSON.parse 准备 messages，供后续回归核对使用
  const messages = JSON.parse(read(`src/locales/${locale}/content_safety.json`))
  // 同步 messages.common 的阶段状态，使后续读取反映本次处理结果
  messages.common = { refresh: locale === 'en' ? 'Refresh' : '刷新' }
  // 保存 labels 的阶段状态，供 check-request-audit-recording 后续判断与输出使用
  const labels = messages.contentSafety.requestAudit.recording
  // 逐项处理 ，限定本轮处理的输入范围
  for (const failed of [false, true]) {
    // 经 createLocalizedApp 准备 app，供后续回归核对使用
    const app = createLocalizedApp(panel, { value, failed }, locale, messages)
    // 通过 app.component 完成 check-request-audit-recording 此阶段的边界操作
    app.component('ElAlert', { props: ['title', 'description'], setup: props => () => Vue.h('div', [props.title, props.description]) })
    // 通过 app.component 完成 check-request-audit-recording 此阶段的边界操作
    app.component('ElButton', passThrough)
    // 经 renderToString 准备 html，供后续回归核对使用
    const html = await renderToString(app)
    // 核对 html、includes、labels、headerNote 满足 check-request-audit-recording 的回归契约，失败即停止验收
    assert.ok(html.includes(labels.headerNote))
    // 核对 html、includes、failed、labels、fetchFailed 满足 check-request-audit-recording 的回归契约，失败即停止验收
    assert.ok(html.includes(failed ? labels.fetchFailed : labels.snapshotNote))
    // 根据 failed 区分处理路径，只推进当前适用的逻辑
    if (!failed) {
      // 逐项处理 ，限定本轮处理的输入范围
      for (const label of ['unavailable', 'degraded', 'gaps', 'pending', 'oldest', 'spool']) assert.ok(html.includes(labels[label]))
      // 逐项处理 labels、states、unavailable、spool，限定本轮处理的输入范围
      for (const text of ['gateway-1', '42', labels.states.unavailable, labels.states.spool]) assert.ok(html.includes(text))
    }
    // 核对 html、includes 满足 check-request-audit-recording 的回归契约，失败即停止验收
    assert.ok(!html.includes('contentSafety.'))
  }
}
// Render the real detail state rather than equating a completed HTTP response with complete audit history.
for (const locale of ['zh-CN', 'en']) {
  // 经 JSON.parse 准备 messages，供后续回归核对使用
  const messages = JSON.parse(read(`src/locales/${locale}/content_safety.json`))
  // 同步 messages.common 的阶段状态，使后续读取反映本次处理结果
  messages.common = { yes: 'yes', no: 'no' }
  // 经 compileComponent 准备 detail，供后续回归核对使用
  const detail = compileComponent(read(detailName), detailName, { bindings: {
    ServiceTierAudit: passThrough, ContentIntegrity: passThrough,
    RequestResponseDetail: passThrough, ContentSafetyCoverage: passThrough
  } })
  // 经 createLocalizedApp 准备 app，供后续回归核对使用
  const app = createLocalizedApp(detail, { value: {
    entry: { id: 'arrival', status: 'completed' }, final_recording: 'not_confirmed',
    truncated: {}, timeline: [], content_events: [], review_calls: [], attempts: [], usage_facts: []
  } }, locale, messages)
  // 通过 app.component 完成 check-request-audit-recording 此阶段的边界操作
  app.component('ElAlert', { props: ['title', 'description'], setup: props => () => Vue.h('div', [props.title, props.description]) })
  // 逐项处理 ，限定本轮处理的输入范围
  for (const name of ['ElDescriptions', 'ElDescriptionsItem']) app.component(name, passThrough)
  // 通过 app.component 完成 check-request-audit-recording 此阶段的边界操作
  app.component('ElTable', { setup: () => () => Vue.h('div') })
  // 通过 app.component 完成 check-request-audit-recording 此阶段的边界操作
  app.component('ElTableColumn', passThrough)
  // 经 renderToString 准备 html，供后续回归核对使用
  const html = await renderToString(app)
  // 保存 labels 的阶段状态，供 check-request-audit-recording 后续判断与输出使用
  const labels = messages.contentSafety.requestAudit.recording
  // 核对 html、includes、labels、finalStates、not_confirmed 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.ok(html.includes(labels.finalStates.not_confirmed))
  // 核对 html、includes、labels、finalNote 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.ok(html.includes(labels.finalNote))
  // 核对 html、includes、labels、headerNote 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.ok(html.includes(labels.headerNote))
}
// 通过 validateComponent 完成 check-request-audit-recording 此阶段的边界操作
validateComponent(read(pageName), pageName)
// 通过 validateComponent 完成 check-request-audit-recording 此阶段的边界操作
validateComponent(read(detailName), detailName)
// 核对 read、pageName、includes 满足 check-request-audit-recording 的回归契约，失败即停止验收
assert.ok(read(pageName).includes('<RequestAuditRecording v-if="auth.isAdmin"'), 'Never mount monitoring for tenant roles')
// 核对 read、detailName、includes 满足 check-request-audit-recording 的回归契约，失败即停止验收
assert.ok(read(detailName).includes("'not_confirmed'"))
// 固定 empty 的成员与顺序，使后续处理有明确输入范围
const empty = {}
// 逐项处理 ，限定本轮处理的输入范围
for (const isAdmin of [true, false]) {
  // 保存 calls 的阶段状态，供 check-request-audit-recording 后续判断与输出使用
  let calls = 0
  // 固定 requestAudit 的成员与顺序，使后续处理有明确输入范围
  const requestAudit = {
    recordingStatus: async () => { calls++; throw new Error('audit offline') },
    list: async () => ({ items: [{ id: 'request-still-queryable' }], total: 1 })
  }
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(read(pageName), pageName, {
    createRequestLifecycle, translatedValue: (_, __, value) => value,
    // 定义方法 onMounted，由调用方按声明参数触发
    onMounted() {}, onBeforeUnmount() {},
    requestAudit, enterpriseLookup() {}, useI18n: () => ({ t: key => key }),
    useAuthStore: () => ({ isAdmin, enterpriseId: 7 }),
    LazyRemoteSelect: empty, PageContainer: empty, AppPagination: empty,
    RequestAuditDetail: empty, RequestAuditRecording: empty
  })
  // 经 component.setup 准备 state，供后续回归核对使用
  const state = component.setup({}, { expose() {} })
  // 通过 Promise.all 完成 check-request-audit-recording 此阶段的边界操作
  await Promise.all([state.load(), state.loadRecording()])
  // 核对 calls 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.equal(calls, isAdmin ? 1 : 0)
  // 核对 state、recordingFailed、value 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.equal(state.recordingFailed.value, isAdmin)
  // 核对 state、recordingLoading、value 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.equal(state.recordingLoading.value, false)
  // 核对 state、result、value、items、id 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.equal(state.result.value.items[0].id, 'request-still-queryable', 'Monitor failure must not erase investigation data')
  // 核对 state、loading、value 满足 check-request-audit-recording 的回归契约，失败即停止验收
  assert.equal(state.loading.value, false)
}
// 核对 read、includes 满足 check-request-audit-recording 的回归契约，失败即停止验收
assert.ok(read('src/api/requestAudit.js').includes('skipErrorMessage: true'))
// 通过 console.log 输出此处的诊断或检查结果
console.log('Audit recording: bilingual degradation/backlog renders, admin-only request, failed-panel isolation and exact snapshot deduplication passed.')

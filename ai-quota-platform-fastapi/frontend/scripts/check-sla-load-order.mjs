/** Verify normal SLA page loading fits the configurable server budget, including one slot. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'

// Execute the real page loader with controlled service promises.
const source = fs.readFileSync('src/views/analytics/SlaOperations.vue', 'utf8')
// 保存 declaration 的阶段状态，供 check-sla-load-order 后续判断与输出使用
const declaration = source.match(/async function loadAll\(\) \{[\s\S]*?\n\}/)?.[0]
// 核对 declaration 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.ok(declaration, 'SLA page must expose its asynchronous loader')
// 固定 loading 的成员与顺序，使后续处理有明确输入范围
const loading = { value: false }
// 固定 error 的成员与顺序，使后续处理有明确输入范围
const error = { value: 'old' }
// 固定 calls 的成员与顺序，使后续处理有明确输入范围
const calls = []
// 预留 release 的阶段状态，由实际命中的处理路径决定其内容
let release
// 经 Promise 准备 aggregate，供后续回归核对使用
const aggregate = new Promise(resolve => { release = resolve })
// 已授权页面的顺序测试使用明确权益；失败/未购买情形另行验证历史加载。
const licenseGate = { refresh: async () => {}, ensure: async () => true, allowed: () => true }
// 经 new Function( 'loading', 'error', 'loadSummaryAndTrend… 准备 loadAll，供后续回归核对使用
const loadAll = new Function(
  'loading', 'error', 'loadSummaryAndTrends', 'loadHealth', 'loadEvents', 'loadReports', 't', 'licenseGate',
  declaration + '\nreturn loadAll'
)(
  loading, error,
  async () => { calls.push('aggregate'); await aggregate },
  async () => { calls.push('health') },
  async () => { calls.push('events') },
  async () => { calls.push('reports') },
  key => key, licenseGate
)
// 经 loadAll 准备 pending，供后续回归核对使用
const pending = loadAll()
// 权益观察先完成，再进入与既有一槽预算相同的顺序读取。
await Promise.resolve()
// 核对 loading、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(loading.value, true)
// 核对 error、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(error.value, '')
// Account health must wait until the summary/trends sequence has returned its slots.
assert.deepEqual(calls, ['aggregate'])
// 通过 release 完成 check-sla-load-order 此阶段的边界操作
release()
// 在 check-sla-load-order 此阶段完成表达式求值，保留其声明的副作用
await pending
// 核对 calls 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(calls, ['aggregate', 'health', 'events', 'reports'])
// 核对 loading、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(loading.value, false)
// 通过 console.log 输出此处的诊断或检查结果
console.log('SLA page loading passed: summary/trends finish before starting account health.')


// Exercise the real aggregate loader with a one-slot server double and changing filters.
const aggregateDeclaration = source.match(/async function loadSummaryAndTrends\(\) \{[\s\S]*?\n\}/)?.[0]
// 核对 aggregateDeclaration 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.ok(aggregateDeclaration)
// 固定 params 的成员与顺序，使后续处理有明确输入范围
const params = { value: { enterprise_id: 7, start_at: 'first-window' } }
// 固定 summary 的成员与顺序，使后续处理有明确输入范围
const summary = {}
// 固定 trendRows 的成员与顺序，使后续处理有明确输入范围
const trendRows = { value: [] }
// 固定 observed 的成员与顺序，使后续处理有明确输入范围
const observed = []
// 预留 finishSummary 的阶段状态，由实际命中的处理路径决定其内容
let finishSummary
// 经 Promise 准备 waitingSummary，供后续回归核对使用
const waitingSummary = new Promise(resolve => { finishSummary = resolve })
// 经 new Function('params', 'slaOperations', 'summary', 'tr… 准备 loadAggregates，供后续回归核对使用
const loadAggregates = new Function('params', 'slaOperations', 'summary', 'trendRows', 'licenseGate',
  'let slaGeneration = 0;\n' + aggregateDeclaration + '\nreturn loadSummaryAndTrends'
)(params, {
  summary: async query => { observed.push(['summary', { ...query }]); await waitingSummary; return { requests: 5 } },
  trends: async query => { observed.push(['trends', { ...query }]); return { points: [{ requests: 5 }] } }
}, summary, trendRows, licenseGate)
// 经 loadAggregates 准备 aggregates，供后续回归核对使用
const aggregates = loadAggregates()
// 核对 observed、length 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(observed.length, 1)
// 同步 params.value 的阶段状态，使后续读取反映本次处理结果
params.value = { enterprise_id: 8, start_at: 'new-window' }
// 通过 finishSummary 完成 check-sla-load-order 此阶段的边界操作
finishSummary()
// 在 check-sla-load-order 此阶段完成表达式求值，保留其声明的副作用
await aggregates
// 核对 observed 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(observed, [
  ['summary', { enterprise_id: 7, start_at: 'first-window' }],
  ['trends', { enterprise_id: 7, start_at: 'first-window' }]
])
// 核对 summary、requests 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(summary.requests, 5)
// 核对 trendRows、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(trendRows.value, [{ requests: 5 }])
// 通过 console.log 输出此处的诊断或检查结果
console.log('SLA aggregation passed: one active bulk request and one filter snapshot per load.')

// 授权失败时不发起分析请求，历史事件和已生成报告仍继续加载。
const historyCalls = []
// 经 new Function('loading', 'error', 'loadSummaryAndTrends… 准备 historyLoader，供后续回归核对使用
const historyLoader = new Function('loading', 'error', 'loadSummaryAndTrends', 'loadHealth', 'loadEvents', 'loadReports', 't', 'licenseGate',
  declaration + '\nreturn loadAll'
)({ value: false }, { value: '' },
  async () => historyCalls.push('aggregate'), async () => historyCalls.push('health'),
  async () => historyCalls.push('events'), async () => historyCalls.push('reports'), key => key,
  { ensure: async () => false, allowed: () => false })
// 通过 historyLoader 完成 check-sla-load-order 此阶段的边界操作
await historyLoader()
// 核对 historyCalls 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(historyCalls, ['events', 'reports'])

// 分析等待期间身份/权益变化，旧响应不能继续读取趋势或恢复已撤回数据。
let releaseOldSummary
// 经 Promise 准备 oldSummary，供后续回归核对使用
const oldSummary = new Promise(resolve => { releaseOldSummary = resolve })
// 固定 staleCalls 的成员与顺序，使后续处理有明确输入范围
const staleCalls = []
// 固定 staleSummary 的成员与顺序，使后续处理有明确输入范围
const staleSummary = {}
// 固定 staleTrends 的成员与顺序，使后续处理有明确输入范围
const staleTrends = { value: [] }
// 经 new Function('params', 'slaOperations', 'summary', 'tr… 准备 staleLoader，供后续回归核对使用
const staleLoader = new Function('params', 'slaOperations', 'summary', 'trendRows', 'licenseGate',
  'let slaGeneration = 0;\n' + aggregateDeclaration + '\nreturn { load: loadSummaryAndTrends, invalidate: () => { slaGeneration += 1 } }'
)({ value: {} }, { summary: async () => { staleCalls.push('summary'); await oldSummary; return { requests: 9 } },
  trends: async () => { staleCalls.push('trends'); return { points: [9] } } }, staleSummary, staleTrends, licenseGate)
// 经 staleLoader.load 准备 stalePending，供后续回归核对使用
const stalePending = staleLoader.load()
// 通过 staleLoader.invalidate 完成 check-sla-load-order 此阶段的边界操作
staleLoader.invalidate()
// 通过 releaseOldSummary 完成 check-sla-load-order 此阶段的边界操作
releaseOldSummary()
// 在 check-sla-load-order 此阶段完成表达式求值，保留其声明的副作用
await stalePending
// 核对 staleCalls 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(staleCalls, ['summary'])
// 核对 staleSummary 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(staleSummary, {})
// 核对 staleTrends、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(staleTrends.value, [])
// 通过 console.log 输出此处的诊断或检查结果
console.log('SLA licensing passed: history remains available and stale analysis responses are discarded.')

// 执行真实总览加载函数，验证可选 SLA 拒绝和网络错误不阻断社区基础事实。
const overviewSource = fs.readFileSync('src/views/accounting/AccountingOverview.vue', 'utf8')
// 经 ['clearSla', 'loadSla', 'load'].map(name => { const ma… 准备 overviewDeclarations，供后续回归核对使用
const overviewDeclarations = ['clearSla', 'loadSla', 'load'].map(name => {
  // 保存 match 的阶段状态，供 check-sla-load-order 后续判断与输出使用
  const match = overviewSource.match(new RegExp(`(?:async )?function ${name}\\([^)]*\\) \\{[\\s\\S]*?\\n\\}`))?.[0]
  // 核对 match 满足 check-sla-load-order 的回归契约，失败即停止验收
  assert.ok(match, `Accounting overview must expose ${name}`)
  // 将 match 交还调用方，结束本次处理路径
  return match
}).join('\n')
// 定义函数 overviewLoader，接收 gate, optionalRequest
function overviewLoader(gate, optionalRequest) {
  // 注入网络边界和响应状态，原页面的赋值、错误分支与序号检查保持原样执行。
  const state = { loading: { value: false }, initialLoading: { value: true }, errorMessage: { value: '' },
    params: { value: { enterprise_id: 7 } }, granularity: { value: 'day' }, overview: {},
    sla: {}, slaReady: { value: false }, slaError: { value: '' }, trend: { value: [] }, previousTrend: { value: [] } }
  // 固定 api 的成员与顺序，使后续处理有明确输入范围
  const api = {
    overview: async () => ({ governance_usage: { requests: 4 }, actual_cost: { marker: 'cost' } }),
    trend: async () => ({ items: [4], previous_items: [3] }),
    sla: optionalRequest
  }
  // 经 new Function('state', 'accounting', 'licenseGate', 'en… 准备 loader，供后续回归核对使用
  const loader = new Function('state', 'accounting', 'licenseGate', 'ensureBusinessRange', 'getErrorMessage', 'errorStatus', 't',
    'const { loading, initialLoading, errorMessage, params, granularity, overview, sla, slaReady, slaError, trend, previousTrend } = state;\n' +
    'let slaGeneration = 0;\n' + overviewDeclarations + '\nreturn { load, invalidate: () => { slaGeneration += 1; clearSla() } }'
  )(state, api, gate, async () => true, error => error.message, error => error.response?.status || 0, key => key)
  // 将 loader、state 交还调用方，结束本次处理路径
  return { ...loader, state }
}

// 无 SLA 权益时不会请求商业接口，用量、成本、趋势均可正常完成首次显示。
const basicOverview = overviewLoader({ ensure: async () => false, allowed: () => false }, async () => {
  // 核对 满足 check-sla-load-order 的回归契约，失败即停止验收
  assert.fail('Unlicensed accounting overview must not query SLA')
})
// 通过 basicOverview.load 完成 check-sla-load-order 此阶段的边界操作
await basicOverview.load()
// 核对 basicOverview、state、overview、governance_usage、requests 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(basicOverview.state.overview.governance_usage.requests, 4)
// 核对 basicOverview、state、overview、actual_cost、marker 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(basicOverview.state.overview.actual_cost.marker, 'cost')
// 核对 basicOverview、state、trend、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(basicOverview.state.trend.value, [4])
// 核对 basicOverview、state、errorMessage、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(basicOverview.state.errorMessage.value, '')
// 核对 basicOverview、state、initialLoading、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(basicOverview.state.initialLoading.value, false)
// 核对 basicOverview、state、slaReady、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(basicOverview.state.slaReady.value, false)

// 商业接口返回错误也只提示 SLA 局部错误，不触发全页重试态。
const partialOverview = overviewLoader(licenseGate, async () => { throw new Error('SLA temporarily unavailable') })
// 通过 partialOverview.load 完成 check-sla-load-order 此阶段的边界操作
await partialOverview.load()
// 核对 partialOverview、state、overview、governance_usage、requests 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(partialOverview.state.overview.governance_usage.requests, 4)
// 核对 partialOverview、state、trend、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(partialOverview.state.trend.value, [4])
// 核对 partialOverview、state、errorMessage、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(partialOverview.state.errorMessage.value, '')
// 核对 partialOverview、state、slaError、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(partialOverview.state.slaError.value, 'SLA temporarily unavailable')

// SLA 请求开始后切换账号或撤回权益，晚到的成功响应必须被丢弃。
let finishOverviewSla
// 预留 overviewSlaStarted 的阶段状态，由实际命中的处理路径决定其内容
let overviewSlaStarted
// 经 Promise 准备 overviewStarted，供后续回归核对使用
const overviewStarted = new Promise(resolve => { overviewSlaStarted = resolve })
// 经 Promise 准备 pendingOverviewSla，供后续回归核对使用
const pendingOverviewSla = new Promise(resolve => { finishOverviewSla = resolve })
// 经 overviewLoader 准备 staleOverview，供后续回归核对使用
const staleOverview = overviewLoader(licenseGate, async () => { overviewSlaStarted(); return pendingOverviewSla })
// 经 staleOverview.load 准备 loadingOverview，供后续回归核对使用
const loadingOverview = staleOverview.load()
// 在 check-sla-load-order 此阶段完成表达式求值，保留其声明的副作用
await overviewStarted
// 通过 staleOverview.invalidate 完成 check-sla-load-order 此阶段的边界操作
staleOverview.invalidate()
// 通过 finishOverviewSla 完成 check-sla-load-order 此阶段的边界操作
finishOverviewSla({ success_rate: 1 })
// 在 check-sla-load-order 此阶段完成表达式求值，保留其声明的副作用
await loadingOverview
// 核对 staleOverview、state、sla 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.deepEqual(staleOverview.state.sla, {})
// 核对 staleOverview、state、slaReady、value 满足 check-sla-load-order 的回归契约，失败即停止验收
assert.equal(staleOverview.state.slaReady.value, false)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Accounting overview licensing passed: basic data survives SLA denial/errors and stale SLA responses are discarded.')

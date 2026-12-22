/** F09: verify local calendar-day boundaries and actual page/API timestamps without hidden conversion. */
// Keep production date helpers, Vue reactivity and API adapters; replace only the clock and transport.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, reactive, ref, toValue } from 'vue'
// 复用 ../src/api/client.js 的正式接口，避免在本模块复制其实现
import { data } from '../src/api/client.js'
// 复用 ../src/utils/dateTime.js 的正式接口，避免在本模块复制其实现
import { createTodayDateTimeRange, createDateTimeRangeDefaultTime, inclusiveDateTimeParams } from '../src/utils/dateTime.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { validateComponent } from './helpers/vue.mjs'

// Explicit expected calendar dates avoid testing a second copy of the production date arithmetic.
const dates = [
  ['2026-09-28', '2026-09-29'], ['2026-01-31', '2026-02-01'],
  ['2026-12-31', '2027-01-01'], ['2028-02-28', '2028-02-29'], ['2028-02-29', '2028-03-01'],
  ['2026-03-08', '2026-03-09'], ['2026-11-01', '2026-11-02'],
  ['2026-10-04', '2026-10-05'], ['2026-04-05', '2026-04-06']
]
// 保存 NativeDate 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
const NativeDate = Date
// 保存 originalTimezone 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
const originalTimezone = process.env.TZ
// 为 read 固定可复用的处理边界，调用时再执行函数体
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 保存 checked 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
let checked = 0

/** Freeze only today's source clock, preserving real local timezone and calendar operations. */
async function onDate(day, action) {
  // 经 new NativeDate(`${day}T12:34:56`).getTime 准备 now，供后续回归核对使用
  const now = new NativeDate(`${day}T12:34:56`).getTime()
  // 同步 globalThis.Date 的阶段状态，使后续读取反映本次处理结果
  globalThis.Date = class extends NativeDate {
    // 定义方法 constructor，由调用方按声明参数触发
    constructor(...args) { super(...(args.length ? args : [now])) }
    // 定义方法 now，由调用方按声明参数触发
    static now() { return now }
  }
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { return await action() } finally { globalThis.Date = NativeDate }
}

// Execute the real composable, substituting only its authenticated HTTP transport.
const rangeSource = read('../src/composables/useBusinessRange.js')
// 经 rangeSource.replace(/^import .*$/gm, '').replace 准备 rangeCode，供后续回归核对使用
const rangeCode = rangeSource.replace(/^import .*$/gm, '').replace('export function', 'function')
// 经 new Function('ref', 'toValue', 'getBusinessTime', `${r… 准备 useBusinessRange，供后续回归核对使用
const useBusinessRange = new Function('ref', 'toValue', 'getBusinessTime', `${rangeCode}\nreturn useBusinessRange`)(ref, toValue, async () => ({
  timezone: 'Asia/Shanghai', periods: { today: { start_at: '2026-09-27T16:00:00+00:00', end_at: '2026-09-28T16:00:00+00:00' } }
}))

/** Evaluate each real page's initialization, reset and computed query parameters. */
function pageState(name) {
  // 经 read 准备 source，供后续回归核对使用
  const source = read(`../src/views/${name}.vue`)
  // 通过 validateComponent 完成 check-day-range-boundaries 此阶段的边界操作
  validateComponent(source, name)
  // 保存 script 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
  const script = parse(source).descriptor.scriptSetup.content
  // 固定 variables 的成员与顺序，使后续处理有明确输入范围
  const variables = ['range', 'dateTimeRangeDefaultTime', 'params']
  // 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 nodes，供后续回归核对使用
  const nodes = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
    (node.type === 'VariableDeclaration' && node.declarations.some(item => (variables.includes(item.id.name) || item.id.properties?.some(property => property.key.name === 'range'))))
    || (node.type === 'FunctionDeclaration' && node.id.name === 'resetFilters'))
  // 核对 nodes、length 满足 check-day-range-boundaries 的回归契约，失败即停止验收
  assert.equal(nodes.length, 4)
  // 固定 bindings 的成员与顺序，使后续处理有明确输入范围
  const bindings = {
    ref, computed, createTodayDateTimeRange, createDateTimeRangeDefaultTime, useBusinessRange,
    auth: { isAdmin: true, enterpriseId: 1 }, enterpriseId: ref(1), canViewActualCost: ref(true),
    filters: reactive({ enterprise_id: 1, request_id: '' }), pagination: { page: 1 },
    // 定义方法 resetEnterprise，由调用方按声明参数触发
    resetEnterprise() {}, load() {}
  }
  // 经 nodes.map(node => script.slice(node.start, node.end)).… 准备 code，供后续回归核对使用
  const code = nodes.map(node => script.slice(node.start, node.end)).join('\n')
  // 经 new Function(...Object.keys(bindings), `${code}\nretur… 准备 page，供后续回归核对使用
  const page = new Function(...Object.keys(bindings), `${code}\nreturn {${variables.join(',')},resetFilters,ensureBusinessRange}`)(...Object.values(bindings))
  // 核对 source、includes 满足 check-day-range-boundaries 的回归契约，失败即停止验收
  assert.ok(source.includes("t('common.endTimeExclusive')"))
  // 核对 source、includes 满足 check-day-range-boundaries 的回归契约，失败即停止验收
  assert.ok(source.includes("t('common.dateTimeRangeExclusiveHint')"))
  // 将 page 交还调用方，结束本次处理路径
  return page
}

// Requests are produced by the actual adapter; JSON serialization also checks omitted empty filters.
const apiSource = read('../src/api/accounting.js')
// 经 babelParse(apiSource, { sourceType: 'module' }).progra… 准备 imports，供后续回归核对使用
const imports = babelParse(apiSource, { sourceType: 'module' }).program.body.filter(node => node.type === 'ImportDeclaration')
// 保存 apiCode 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
let apiCode = apiSource
// 逐项处理 imports、toReversed，限定本轮处理的输入范围
for (const node of imports.toReversed()) apiCode = apiCode.slice(0, node.start) + apiCode.slice(node.end)
// 固定 requests 的成员与顺序，使后续处理有明确输入范围
const requests = []
// 固定 request 的成员与顺序，使后续处理有明确输入范围
const request = { get: async (path, config) => { requests.push(JSON.parse(JSON.stringify({ path, params: config.params }))); return { data: {} } } }
// 经 new Function('request', 'data', 'downloadBlob', `${api… 准备 accounting，供后续回归核对使用
const accounting = new Function('request', 'data', 'downloadBlob', `${apiCode.replace('export const accounting', 'const accounting')}\nreturn accounting`)(request, data, (path, params) => request.get(path, { params }))
// 固定 wire 的成员与顺序，使后续处理有明确输入范围
let wire = []

// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const timezone of ['UTC', 'Asia/Shanghai', 'America/New_York', 'Australia/Lord_Howe']) {
    // 同步 process.env.TZ 的阶段状态，使后续读取反映本次处理结果
    process.env.TZ = timezone
    // 逐项处理 dates，限定本轮处理的输入范围
    for (const [day, nextDay] of dates) await onDate(day, () => {
      // 逐项处理 ，限定本轮处理的输入范围
      for (const includeOffset of [true, false]) {
        // 经 createTodayDateTimeRange 准备 range，供后续回归核对使用
        const range = createTodayDateTimeRange({ endExclusive: true, includeOffset })
        // 核对 range、startsWith、day 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.ok(range[0].startsWith(`${day}T00:00:00`))
        // 核对 range、startsWith、nextDay 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.ok(range[1].startsWith(`${nextDay}T00:00:00`))
        // 根据 includeOffset 区分处理路径，只推进当前适用的逻辑
        if (!includeOffset) assert.equal(range[1], `${nextDay}T00:00:00`)
        // Test the microsecond predicate, including both endpoints and the whole final second.
        const start = BigInt(new NativeDate(range[0]).getTime()) * 1000n
        // 保存 end 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
        const end = BigInt(new NativeDate(range[1]).getTime()) * 1000n
        // 逐项处理 start、end，限定本轮处理的输入范围
        for (const [at, included] of [[start - 1n, false], [start, true], [end - 1000000n, true], [end - 500000n, true], [end - 1n, true], [end, false], [end + 1n, false]]) {
          // 核对 at、start、end 满足 check-day-range-boundaries 的回归契约，失败即停止验收
          assert.equal(at >= start && at < end, included)
        }
        // Calendar days can be 23/25 hours, or change by only half an hour; fixed 24h arithmetic fails.
        const expectedHours = timezone === 'America/New_York' && day === '2026-03-08' ? 23
          : timezone === 'America/New_York' && day === '2026-11-01' ? 25
            : timezone === 'Australia/Lord_Howe' && day === '2026-10-04' ? 23.5
              : timezone === 'Australia/Lord_Howe' && day === '2026-04-05' ? 24.5 : 24
        // 核对 Number、end、start 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.equal(Number(end - start) / 3600000000, expectedHours)
        // 推进 checked 的累计状态，将本轮处理计入后续判断
        checked++
      }
      // Existing inclusive-end APIs retain their exact legacy request values until migrated separately.
      assert.ok(createTodayDateTimeRange()[1].startsWith(`${day}T23:59:59`))
      // 核对 createTodayDateTimeRange、includeOffset 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.equal(createTodayDateTimeRange({ includeOffset: false })[1], `${day}T23:59:59`)
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    })
  }

  // 同步 process.env.TZ 的阶段状态，使后续读取反映本次处理结果
  process.env.TZ = 'Asia/Shanghai'
  // 通过 onDate 完成 check-day-range-boundaries 此阶段的边界操作
  await onDate('2026-09-28', async () => {
    // 逐项处理 ，限定本轮处理的输入范围
    for (const name of ['analytics/UsageExplorer', 'accounting/AccountingOverview']) {
      // 经 pageState 准备 page，供后续回归核对使用
      const page = pageState(name)
      // The owner's UTC interval is unchanged by the viewer's local display timezone.
      const expected = ['2026-09-27T16:00:00+00:00', '2026-09-28T16:00:00+00:00']
      // 核对 page、range、value 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.deepEqual(page.range.value, [])
      // 通过 page.ensureBusinessRange 完成 check-day-range-boundaries 此阶段的边界操作
      await page.ensureBusinessRange()
      // 核对 page、range、value 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.deepEqual(page.range.value, expected)
      // 核对 page、dateTimeRangeDefaultTime、map、date、getHours 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.deepEqual(page.dateTimeRangeDefaultTime.map(date => [date.getHours(), date.getMinutes(), date.getSeconds()]), [[0, 0, 0], [0, 0, 0]])
      // 保存 methods 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
      const methods = name.includes('UsageExplorer') ? ['usage', 'usageExport'] : ['overview', 'trend', 'sla']
      // 逐项处理 methods，限定本轮处理的输入范围
      for (const method of methods) {
        // 通过 accounting[method] 完成 check-day-range-boundaries 此阶段的边界操作
        await accounting[method](page.params.value)
        // 核对 requests、at、params、start_at 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.equal(requests.at(-1).params.start_at, page.range.value[0])
        // 核对 requests、at、params、end_at 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.equal(requests.at(-1).params.end_at, page.range.value[1])
      }
      // 经 wire.push 累积本轮成员，让后续处理使用完整列表
      wire.push(...requests.slice(-methods.length))
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
      // Reset restores next midnight; repeated requests keep custom exact timestamps unmodified.
      page.range.value = ['2026-09-27T10:20:30+08:00', '2026-09-27T11:22:33+08:00']
      // 固定 custom 的成员与顺序，使后续处理有明确输入范围
      const custom = [...page.range.value]
      // 按 count 的循环边界推进，逐轮完成本阶段处理
      for (let count = 0; count < 2; count++) {
        // 通过 accounting[methods[0]] 完成 check-day-range-boundaries 此阶段的边界操作
        await accounting[methods[0]](page.params.value)
        // 核对 requests、at、params、start_at、end_at 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.deepEqual([requests.at(-1).params.start_at, requests.at(-1).params.end_at], custom)
        // 核对 page、range、value 满足 check-day-range-boundaries 的回归契约，失败即停止验收
        assert.deepEqual(page.range.value, custom)
      }
      // 通过 page.resetFilters 完成 check-day-range-boundaries 此阶段的边界操作
      page.resetFilters()
      // 通过 page.ensureBusinessRange 完成 check-day-range-boundaries 此阶段的边界操作
      await page.ensureBusinessRange()
      // 核对 page、range、value 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.deepEqual(page.range.value, expected)
      // 核对 page、params、value、start_at、end_at 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.deepEqual([page.params.value.start_at, page.params.value.end_at], expected)
      // 同步 page.range.value 的阶段状态，使后续读取反映本次处理结果
      page.range.value = null
      // 通过 accounting[methods[0]] 完成 check-day-range-boundaries 此阶段的边界操作
      await accounting[methods[0]](page.params.value)
      // 核对 Object、hasOwn、requests、at、params 满足 check-day-range-boundaries 的回归契约，失败即停止验收
      assert.ok(!Object.hasOwn(requests.at(-1).params, 'end_at'))
      // 同步 checked 的阶段状态，使后续读取反映本次处理结果
      checked += 3
    }
  })
  assert.deepEqual(inclusiveDateTimeParams(null), {})
  for (const offset of ['+08:00', 'Z', '-04:00']) {
    const start = '2026-08-10T00:00:00' + offset
    const end = '2026-08-10T23:59:59' + offset
    const exact = '2026-08-10T23:59:59.500000' + offset
    assert.deepEqual(inclusiveDateTimeParams([start, end]), {
      start_date: start, end_date: '2026-08-10T23:59:59.999999' + offset
    })
    assert.equal(inclusiveDateTimeParams([start, exact]).end_date, exact)
  }
  // Inclusive callers keep their old picker defaults; no next-day instant leaks into their requests.
  assert.deepEqual(createDateTimeRangeDefaultTime().map(date => [date.getHours(), date.getMinutes(), date.getSeconds()]), [[0, 0, 0], [23, 59, 59]])
  // 逐项处理 ，限定本轮处理的输入范围
  for (const name of ['platform/AuditLogs', 'platform/OperationHistory', 'platform/RecordQuery', 'alerting/ReconciliationAlerts']) {
    // 核对 read、name、includes 满足 check-day-range-boundaries 的回归契约，失败即停止验收
    assert.ok(!read(`../src/views/${name}.vue`).includes('endExclusive: true'))
  }
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 保存 messages 的阶段状态，供 check-day-range-boundaries 后续判断与输出使用
    const messages = JSON.parse(read(`../src/locales/${language}/common.json`)).common
    // 核对 messages、endTimeExclusive 满足 check-day-range-boundaries 的回归契约，失败即停止验收
    assert.ok(messages.endTimeExclusive)
    // 核对 messages、dateTimeRangeExclusiveHint 满足 check-day-range-boundaries 的回归契约，失败即停止验收
    assert.ok(messages.dateTimeRangeExclusiveHint)
  }
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 3
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // Restore process-local test state even if a date assertion fails.
  if (originalTimezone === undefined) delete process.env.TZ
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else process.env.TZ = originalTimezone
}

// The MySQL acceptance suite replays these exact page-generated parameters through real routes.
if (process.argv.includes('--wire-json')) console.log(JSON.stringify({ checked, requests: wire }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else console.log(`Day range boundary checks passed: ${checked} scenarios`)

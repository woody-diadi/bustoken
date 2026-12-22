/** Business-day defaults must be identical across browsers and safe across enterprise races. */
// Run the production composable with real Vue refs and a controlled HTTP transport.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref, toValue } from 'vue'
// 复用 ../src/utils/dateTime.js 的正式接口，避免在本模块复制其实现
import { formatTimeBucket } from '../src/utils/dateTime.js'
// 复用 ../src/api/client.js 的正式接口，避免在本模块复制其实现
import { toUtcIsoString } from '../src/api/client.js'

// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync(new URL('../src/composables/useBusinessRange.js', import.meta.url), 'utf8')
// 经 source.replace(/^import .*$/gm, '').replace 准备 code，供后续回归核对使用
const code = source.replace(/^import .*$/gm, '').replace('export function', 'function')
// 为 factory 固定可复用的处理边界，调用时再执行函数体
const factory = transport => new Function('ref', 'toValue', 'getBusinessTime', `${code}\nreturn useBusinessRange`)(ref, toValue, transport)
// 为 context 固定可复用的处理边界，调用时再执行函数体
const context = (timezone, start, end) => ({ timezone, periods: { today: { start_at: start, end_at: end } } })
// 经 context 准备 shanghai，供后续回归核对使用
const shanghai = context('Asia/Shanghai', '2026-09-27T16:00:00+00:00', '2026-09-28T16:00:00+00:00')
// 经 context 准备 newYork，供后续回归核对使用
const newYork = context('America/New_York', '2026-09-28T04:00:00+00:00', '2026-09-29T04:00:00+00:00')
// 保存 originalTimezone 的阶段状态，供 check-business-timezones 后续判断与输出使用
const originalTimezone = process.env.TZ
// 保存 scenarios 的阶段状态，供 check-business-timezones 后续判断与输出使用
let scenarios = 0
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // Every viewer receives the enterprise's exact UTC boundaries; manual instant ranges stay untouched.
  for (const timezone of ['UTC', 'Asia/Shanghai', 'America/New_York', 'Asia/Kathmandu']) {
    // 同步 process.env.TZ 的阶段状态，使后续读取反映本次处理结果
    process.env.TZ = timezone
    // 经 factory(async () => shanghai) 准备 calendar，供后续回归核对使用
    const calendar = factory(async () => shanghai)(ref(7))
    // 核对 calendar、ensureBusinessRange 满足 check-business-timezones 的回归契约，失败即停止验收
    assert.equal(await calendar.ensureBusinessRange(), true)
    // 核对 calendar、range、value 满足 check-business-timezones 的回归契约，失败即停止验收
    assert.deepEqual(calendar.range.value, [shanghai.periods.today.start_at, shanghai.periods.today.end_at])
    // 同步 calendar.range.value 的阶段状态，使后续读取反映本次处理结果
    calendar.range.value = ['2026-09-28T10:00:00+08:00', '2026-09-28T11:00:00+08:00']
    // 通过 calendar.ensureBusinessRange 完成 check-business-timezones 此阶段的边界操作
    await calendar.ensureBusinessRange()
    // 核对 toUtcIsoString、calendar、range、value 满足 check-business-timezones 的回归契约，失败即停止验收
    assert.equal(toUtcIsoString(calendar.range.value[0]), '2026-09-28T02:00:00.000000Z')
    // 推进 scenarios 的累计状态，将本轮处理计入后续判断
    scenarios++
  }
  // Date-only buckets retain business ownership; repeated browser-local hours retain distinct offsets.
  process.env.TZ = 'America/New_York'
  // 核对 formatTimeBucket 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(formatTimeBucket('2026-09-28'), '2026-09-28')
  // 核对 formatTimeBucket 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(formatTimeBucket('2026-11-01T05:00:00+00:00'), '2026-11-01 01:00:00-04:00')
  // 核对 formatTimeBucket 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(formatTimeBucket('2026-11-01T06:00:00+00:00'), '2026-11-01 01:00:00-05:00')
  // 推进 scenarios 的累计状态，将本轮处理计入后续判断
  scenarios++
  // Resolve the later enterprise first and ensure a slow former enterprise cannot overwrite it.
  const pending = new Map()
  // 将 enterprise 纳入响应式状态，使界面跟随其变化更新
  const enterprise = ref(7)
  // 经 factory(id => new Promise(resolve => pending.set(id, r… 准备 calendar，供后续回归核对使用
  const calendar = factory(id => new Promise(resolve => pending.set(id, resolve)))(enterprise)
  // 经 calendar.ensureBusinessRange 准备 first，供后续回归核对使用
  const first = calendar.ensureBusinessRange()
  // 同步 enterprise.value 的阶段状态，使后续读取反映本次处理结果
  enterprise.value = 8
  // 经 calendar.ensureBusinessRange 准备 second，供后续回归核对使用
  const second = calendar.ensureBusinessRange()
  // 通过 pending.get(8) 完成 check-business-timezones 此阶段的边界操作
  pending.get(8)(newYork)
  // 核对 second 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(await second, true)
  // 通过 pending.get(7) 完成 check-business-timezones 此阶段的边界操作
  pending.get(7)(shanghai)
  // 核对 first 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(await first, false)
  // 核对 calendar、businessTimezone、value 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(calendar.businessTimezone.value, 'America/New_York')
  // 核对 calendar、range、value 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.deepEqual(calendar.range.value, [newYork.periods.today.start_at, newYork.periods.today.end_at])
  // 推进 scenarios 的累计状态，将本轮处理计入后续判断
  scenarios++
  // A reset invalidates an in-flight response, including a same-enterprise refresh.
  calendar.resetBusinessRange()
  // 经 calendar.ensureBusinessRange 准备 stale，供后续回归核对使用
  const stale = calendar.ensureBusinessRange()
  // 通过 calendar.resetBusinessRange 完成 check-business-timezones 此阶段的边界操作
  calendar.resetBusinessRange()
  // 通过 pending.get(8) 完成 check-business-timezones 此阶段的边界操作
  pending.get(8)(newYork)
  // 核对 stale 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.equal(await stale, false)
  // 核对 calendar、range、value 满足 check-business-timezones 的回归契约，失败即停止验收
  assert.deepEqual(calendar.range.value, [])
  // 推进 scenarios 的累计状态，将本轮处理计入后续判断
  scenarios++
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // Restore the test process environment even after assertion failure.
  if (originalTimezone === undefined) delete process.env.TZ
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else process.env.TZ = originalTimezone
}
// 通过 console.log 输出此处的诊断或检查结果
console.log(`Business timezone checks passed: ${scenarios} scenarios`)

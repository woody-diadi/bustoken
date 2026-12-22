/** Exercise the actual account capacity panel in both locales, including versioned writes and late responses. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, nextTick, reactive } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { createI18n } from 'vue-i18n'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// Compile the entire real template so a removed binding cannot hide behind a test-only view.
const filename = 'src/components/supply/SubscriptionCapacityPanel.vue'
// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync(new URL(`../${filename}`, import.meta.url), 'utf8')
// 通过 validateComponent 完成 check-subscription-capacity 此阶段的边界操作
validateComponent(source, filename)
// 逐项处理 ，限定本轮处理的输入范围
for (const locale of ['zh-CN', 'en']) {
  // Resource names deliberately contain colons; splitting must preserve the whole supplier identifier.
  const detail = { account: { id: 31, version: 4, enterprise_id: 7, subscription_product_id: 8 },
    windows: [
      { window_type: 'balance', native_resource_code: 'credits:package', limit_value: '1000', remaining_value: '400', unit: 'points' },
      { window_type: 'five_hour', native_resource_code: 'short', limit_value: '100', remaining_value: '40', unit: 'requests' },
      { window_type: 'monthly', native_resource_code: 'percent-only', utilization: '0.5' }
    ], capacity: { config: { enabled: false }, cycles: [{ id: 1, highest_band: 50, estimates: [
      { threshold_percent: 50, status: 'ready', estimated_total_quota_eq: '125.2' }
    ] }] } }
  // 将 props 纳入响应式状态，使界面跟随其变化更新
  const props = reactive({ detail, enterpriseId: 7, canManage: true })
  // 经 Object.assign 准备 messages，供后续回归核对使用
  const messages = Object.assign({}, ...['runtime', 'common'].map(name => JSON.parse(readFileSync(
    new URL(`../src/locales/${locale}/${name}.json`, import.meta.url), 'utf8'))))
  // 经 createI18n 准备 i18n，供后续回归核对使用
  const i18n = createI18n({ legacy: false, locale, messages: { [locale]: messages } })
  // 固定 requests 的成员与顺序，使后续处理有明确输入范围；固定 events 的成员与顺序，使后续处理有明确输入范围
  const requests = [], events = []
  // 预留 resolveRequest 的阶段状态，由实际命中的处理路径决定其内容
  let resolveRequest
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(source, filename, { useI18n: () => i18n.global, DateTimeText: {},
    errorMessage: error => error.message,
    supply: { configureCapacity: (...args) => { requests.push(args); return new Promise(resolve => { resolveRequest = resolve }) } } })
  // 经 effectScope 准备 scope，供后续回归核对使用
  const scope = effectScope()
  // 经 scope.run 准备 view，供后续回归核对使用
  const view = scope.run(() => component.setup(props, { expose() {}, emit: (...args) => events.push(args) }))
  // Only one complete package resource is selectable, and absent crossed bands stay absent.
  assert.equal(view.resources.value.length, 1)
  // 核对 view、estimate、cycles、value 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(view.estimate(view.cycles.value[0], 25), undefined)
  // 核对 view、estimate、cycles、value、estimated_total_quota_eq 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(view.estimate(view.cycles.value[0], 50).estimated_total_quota_eq, '125.2')
  // 逐项处理 ，限定本轮处理的输入范围
  for (const status of ['pending', 'insufficient']) {
    // 核对 i18n、global、te、status 满足 check-subscription-capacity 的回归契约，失败即停止验收
    assert.equal(i18n.global.te(`supply.capacity.resultStatus.${status}`), true)
  }
  // Save uses the account's current version and never sends a native pricing or conversion parameter.
  view.enabled.value = true
  // 同步 view.resource.value 的阶段状态，使后续读取反映本次处理结果
  view.resource.value = 'balance:credits:package'
  // 经 view.save 准备 pending，供后续回归核对使用
  const pending = view.save()
  // 通过 view.save 完成 check-subscription-capacity 此阶段的边界操作
  await view.save()
  // 核对 requests、length 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(requests.length, 1)
  // 核对 requests 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.deepEqual(requests[0], [31, { enabled: true, version: 4, window_type: 'balance',
    native_resource_code: 'credits:package' }, { enterprise_id: 7 }])
  // 通过 resolveRequest 完成 check-subscription-capacity 此阶段的边界操作
  resolveRequest({ account: { ...detail.account, version: 5 }, capacity: detail.capacity })
  // 在 check-subscription-capacity 此阶段完成表达式求值，保留其声明的副作用
  await pending
  // 核对 events 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(events[0][0], 'saved')
  // 核对 events、account、version 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(events[0][1].account.version, 5)
  // An outstanding save must never overwrite another account after the user switches drawers.
  const late = view.save()
  // 同步 props.detail 的阶段状态，使后续读取反映本次处理结果
  props.detail = { ...detail, account: { ...detail.account, id: 32 }, capacity: { config: { enabled: false }, cycles: [] } }
  // 通过 nextTick 完成 check-subscription-capacity 此阶段的边界操作
  await nextTick()
  // 通过 resolveRequest 完成 check-subscription-capacity 此阶段的边界操作
  resolveRequest({ account: { id: 31 } })
  // 在 check-subscription-capacity 此阶段完成表达式求值，保留其声明的副作用
  await late
  // 核对 events、length 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(events.length, 1)
  // 核对 view、enabled、value 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(view.enabled.value, false)
  // 同步 props.canManage 的阶段状态，使后续读取反映本次处理结果
  props.canManage = false
  // 通过 view.save 完成 check-subscription-capacity 此阶段的边界操作
  await view.save()
  // 核对 requests、length 满足 check-subscription-capacity 的回归契约，失败即停止验收
  assert.equal(requests.length, 2)
  // 通过 scope.stop 完成 check-subscription-capacity 此阶段的边界操作
  scope.stop()
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Subscription capacity passed: bilingual panel, package resources, versioned saves, duplicate and stale response guards.')

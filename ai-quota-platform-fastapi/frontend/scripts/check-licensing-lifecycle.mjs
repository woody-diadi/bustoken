/** 执行真实提醒逻辑，覆盖期限边界、管理员隔离、迟到请求和离线恢复。 */
// 不调用部署服务；只替换可控传输与时钟，保留真实 Vue 响应式及 SFC 模板。
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as vue from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 ../src/utils/licensingLifecycle.js 的正式接口，避免在本模块复制其实现
import { licensingLifecycleNotice } from '../src/utils/licensingLifecycle.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, compileSetup, createLocalizedApp } from './helpers/vue.mjs'

// 从独立固定 UTC 截止点检验包含边界，展示天数不能延长准入期限。
const DAY = 86400000
// 保存 expiry 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用
const expiry = 2000000000
// 保存 deadline 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用
const deadline = expiry * 1000
// 固定 signed 的成员与顺序，使后续处理有明确输入范围
const signed = { license_verification: 'verified', expires_at: expiry, user_limit_exceeded: false }
// 核对 licensingLifecycleNotice、signed、deadline、DAY 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(licensingLifecycleNotice(signed, deadline - 30 * DAY - 1), null)
// 核对 licensingLifecycleNotice、signed、deadline、DAY 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.deepEqual(licensingLifecycleNotice(signed, deadline - 30 * DAY), {
  type: 'info', messageKey: 'licensing.lifecycle.expiring', days: 30
})
// 核对 licensingLifecycleNotice、signed、deadline、DAY、type 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(licensingLifecycleNotice(signed, deadline - 7 * DAY - 1).type, 'info')
// 核对 licensingLifecycleNotice、signed、deadline、DAY 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.deepEqual(licensingLifecycleNotice(signed, deadline - 7 * DAY), {
  type: 'warning', messageKey: 'licensing.lifecycle.urgent', days: 7
})
// 核对 licensingLifecycleNotice、signed、deadline、days 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(licensingLifecycleNotice(signed, deadline - 1).days, 1)
// 逐项处理 deadline，限定本轮处理的输入范围
for (const now of [deadline, deadline + 1]) {
  // 核对 licensingLifecycleNotice、signed、now 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.deepEqual(licensingLifecycleNotice(signed, now), { type: 'error', reasonCode: 'LICENSE_EXPIRED' })
}
// 核对 licensingLifecycleNotice、signed、expires_at、deadline 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(licensingLifecycleNotice({ ...signed, expires_at: null }, deadline), null)
// 核对 licensingLifecycleNotice、deadline 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(licensingLifecycleNotice(null, deadline), null)
// 逐项处理 undefined、NaN，限定本轮处理的输入范围
for (const value of [undefined, '2000000000', -1, NaN, 1.5]) {
  // 核对 licensingLifecycleNotice、signed、expires_at、value、deadline 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(licensingLifecycleNotice({ ...signed, expires_at: value }, deadline).reasonCode, 'LICENSE_CHECK_UNAVAILABLE')
}
// 核对 licensingLifecycleNotice、signed、user_limit_exceeded、deadline、DAY 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(licensingLifecycleNotice({ ...signed, user_limit_exceeded: true }, deadline - DAY).type, 'error')
// 核对 licensingLifecycleNotice、signed、license_verification、verification_error… 满足 check-licensing-lifecycle 的回归契约，失败即停…
assert.equal(licensingLifecycleNotice({ ...signed, license_verification: 'expired',
  verification_error_code: 'LICENSE_EXPIRED', user_limit_exceeded: true }, deadline).reasonCode, 'LICENSE_EXPIRED')

// 定义函数 deferred，接收 无显式参数
function deferred() {
  // 让不同账号的真实异步响应按测试指定顺序完成。
  let resolve, reject
  // 经 Promise 准备 promise，供后续回归核对使用
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  // 将 promise、resolve、reject 交还调用方，结束本次处理路径
  return { promise, resolve, reject }
}

// 捕获观察器的计时器与监听器，确保普通用户和已卸载布局不会继续查询。
const previous = { setInterval, clearInterval, document: globalThis.document, now: Date.now }
// 经 Map 准备 timers，供后续回归核对使用；经 Map 准备 listeners，供后续回归核对使用；固定 requests 的成员与顺序，使后续处理有明确输入范围
const timers = new Map(), listeners = new Map(), requests = []
// 保存 timerId 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用；保存 currentTime 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用
let timerId = 0, currentTime = deadline - DAY
// 同步 globalThis.setInterval 的阶段状态，使后续读取反映本次处理结果
globalThis.setInterval = (callback, delay) => { timers.set(++timerId, { callback, delay }); return timerId }
// 同步 globalThis.clearInterval 的阶段状态，使后续读取反映本次处理结果
globalThis.clearInterval = (id) => { timers.delete(id) }
// 同步 globalThis.document 的阶段状态，使后续读取反映本次处理结果
globalThis.document = { visibilityState: 'visible',
  addEventListener: (name, handler) => listeners.set(name, handler),
  removeEventListener: (name, handler) => { if (listeners.get(name) === handler) listeners.delete(name) } }
// 同步 Date.now 的阶段状态，使后续读取反映本次处理结果
Date.now = () => currentTime
// 经 vue.reactive 准备 auth，供后续回归核对使用
const auth = vue.reactive({ token: 'employee-token', user: { id: 1 }, isAdmin: false })
// 同步 globalThis.lifecycleTest 的阶段状态，使后续读取反映本次处理结果
globalThis.lifecycleTest = { vue, auth, api: { status: (config) => {
  // 经 deferred 准备 request，供后续回归核对使用
  const request = deferred()
  // 经 requests.push 累积本轮成员，让后续处理使用完整列表
  requests.push({ ...request, config })
  // 将 request、promise 交还调用方，结束本次处理路径
  return request.promise
} } }
// 预留 scope 的阶段状态，由实际命中的处理路径决定其内容
let scope
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 模块仅替换导入边界，账号监听、撤销和刷新函数均执行生产源码。
  let source = readFileSync('src/composables/useLicensingLifecycle.js', 'utf8')
  // 固定 replacements 的成员与顺序，使后续处理有明确输入范围
  const replacements = [
    ["import { onScopeDispose, ref, watch } from 'vue'", 'const { onScopeDispose, ref, watch } = globalThis.lifecycleTest.vue'],
    ["import { useAuthStore } from '../stores/auth'", 'const useAuthStore = () => globalThis.lifecycleTest.auth'],
    ["import { licensingApi } from '../api/licensing'", 'const licensingApi = globalThis.lifecycleTest.api']
  ]
  // 逐项处理 replacements，限定本轮处理的输入范围
  for (const [original, replacement] of replacements) {
    // 核对 source、includes、original 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
    assert.ok(source.includes(original))
    // 同步 source 的阶段状态，使后续读取反映本次处理结果
    source = source.replace(original, replacement)
  }
  // 经 import 准备 module，供后续回归核对使用
  const module = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
  // 同步 scope 的阶段状态，使后续读取反映本次处理结果
  scope = vue.effectScope()
  // 经 scope.run 准备 observation，供后续回归核对使用
  const observation = scope.run(() => module.useLicensingLifecycle())
  // 通过 observation.refresh 完成 check-licensing-lifecycle 此阶段的边界操作
  await observation.refresh()
  // 核对 requests、length 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests.length, 0, 'Ordinary accounts must never request deployment status')
  // 核对 timers、size 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(timers.size, 0)

  // 成为管理员后开始观察；时钟变化触发截止错误而无需等待下一次网络轮询。
  auth.isAdmin = true
  // 通过 requests[0].resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests[0].resolve(signed)
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await requests[0].promise
  // 核对 observation、status、value、expires_at 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value.expires_at, expiry)
  // 核对 timers、size 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(timers.size, 2)
  // 核对 requests、config、skipErrorMessage 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests[0].config.skipErrorMessage, true)
  // 同步 currentTime 的阶段状态，使后续读取反映本次处理结果
  currentTime = deadline
  // 通过 Array.from(timers.values()).find(timer => timer.delay === 1000).callb… 完成 check-licensing-lifecycle 此阶段的边界操作
  Array.from(timers.values()).find(timer => timer.delay === 1000).callback()
  // 核对 licensingLifecycleNotice、observation、status、value、now 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(licensingLifecycleNotice(observation.status.value, observation.now.value).reasonCode, 'LICENSE_EXPIRED')

  // 迟到响应不能替换新刷新；账号切换同步清除先前人数，不能等到下一帧。
  const olderRefresh = observation.refresh()
  // 经 observation.refresh 准备 newestRefresh，供后续回归核对使用
  const newestRefresh = observation.refresh()
  // 核对 requests、config、signal、aborted 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests[1].config.signal.aborted, true)
  // 通过 requests[2].resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests[2].resolve({ ...signed, expires_at: null })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await newestRefresh
  // 通过 requests[1].resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests[1].resolve({ ...signed, user_limit_exceeded: true })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await olderRefresh
  // 核对 observation、status、value、user_limit_exceeded 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value.user_limit_exceeded, false)
  // 经 observation.refresh 准备 priorAccount，供后续回归核对使用
  const priorAccount = observation.refresh()
  // 同步 auth.user 的阶段状态，使后续读取反映本次处理结果
  auth.user = { id: 2 }
  // 核对 observation、status、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value, null)
  // 核对 requests、config、signal、aborted 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests[3].config.signal.aborted, true)
  // 通过 requests[4].resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests[4].resolve(signed)
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await requests[4].promise
  // 通过 requests[3].resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests[3].resolve({ ...signed, user_limit_exceeded: true })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await priorAccount
  // 核对 observation、status、value、user_limit_exceeded 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value.user_limit_exceeded, false)

  // 失败撤销旧快照，恢复后清除错误；管理员变普通用户即停止全部轮询。
  const failed = observation.refresh()
  // 通过 requests.at(-1).reject 完成 check-licensing-lifecycle 此阶段的边界操作
  requests.at(-1).reject(new Error('synthetic offline'))
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await failed
  // 核对 observation、status、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value, null)
  // 核对 observation、unavailable、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.unavailable.value, true)
  // 经 observation.refresh 准备 recovery，供后续回归核对使用
  const recovery = observation.refresh()
  // 通过 requests.at(-1).resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests.at(-1).resolve({ ...signed, expires_at: null })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await recovery
  // 核对 observation、unavailable、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.unavailable.value, false)
  // 人数变化由实际轮询读取；重新显示后台或轮换令牌也重新观察，不依赖缓存。
  Array.from(timers.values()).find(timer => timer.delay === 60000).callback()
  // 通过 requests.at(-1).resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests.at(-1).resolve({ ...signed, user_limit_exceeded: true })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await requests.at(-1).promise
  // 核对 observation、status、value、user_limit_exceeded 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value.user_limit_exceeded, true)
  // 同步 document.visibilityState 的阶段状态，使后续读取反映本次处理结果
  document.visibilityState = 'hidden'
  // 保存 hiddenRequests 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用
  const hiddenRequests = requests.length
  // 通过 listeners.get('visibilitychange') 完成 check-licensing-lifecycle 此阶段的边界操作
  listeners.get('visibilitychange')()
  // 核对 requests、length 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests.length, hiddenRequests)
  // 同步 document.visibilityState 的阶段状态，使后续读取反映本次处理结果
  document.visibilityState = 'visible'
  // 通过 listeners.get('visibilitychange') 完成 check-licensing-lifecycle 此阶段的边界操作
  listeners.get('visibilitychange')()
  // 通过 requests.at(-1).resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests.at(-1).resolve({ ...signed, expires_at: null })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await requests.at(-1).promise
  // 核对 observation、status、value、user_limit_exceeded 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value.user_limit_exceeded, false)
  // 同步 auth.token 的阶段状态，使后续读取反映本次处理结果
  auth.token = 'rotated-admin-token'
  // 核对 observation、status、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value, null)
  // 通过 requests.at(-1).resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  requests.at(-1).resolve({ ...signed, expires_at: null })
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await requests.at(-1).promise
  // 同步 auth.isAdmin 的阶段状态，使后续读取反映本次处理结果
  auth.isAdmin = false
  // 核对 observation、status、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value, null)
  // 核对 timers、size 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(timers.size, 0)
  // 保存 ordinaryRequests 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用
  const ordinaryRequests = requests.length
  // 通过 listeners.get('visibilitychange') 完成 check-licensing-lifecycle 此阶段的边界操作
  listeners.get('visibilitychange')()
  // 通过 observation.refresh 完成 check-licensing-lifecycle 此阶段的边界操作
  await observation.refresh()
  // 核对 requests、length 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests.length, ordinaryRequests)

  // 卸载时撤销在途请求并移除 DOM 监听器，迟到响应不会写回已离开的布局。
  auth.isAdmin = true
  // 经 requests.at 准备 outstanding，供后续回归核对使用
  const outstanding = requests.at(-1)
  // 通过 scope.stop 完成 check-licensing-lifecycle 此阶段的边界操作
  scope.stop()
  // 核对 outstanding、config、signal、aborted 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(outstanding.config.signal.aborted, true)
  // 通过 outstanding.resolve 完成 check-licensing-lifecycle 此阶段的边界操作
  outstanding.resolve(signed)
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  await outstanding.promise
  // 核对 observation、status、value 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(observation.status.value, null)
  // 核对 timers、size 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(timers.size, 0)
  // 核对 listeners、size 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(listeners.size, 0)
  // 保存 stoppedRequests 的阶段状态，供 check-licensing-lifecycle 后续判断与输出使用
  const stoppedRequests = requests.length
  // 通过 observation.refresh 完成 check-licensing-lifecycle 此阶段的边界操作
  await observation.refresh()
  // 核对 requests、length 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.equal(requests.length, stoppedRequests)
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // 通过 scope?.stop 完成 check-licensing-lifecycle 此阶段的边界操作
  scope?.stop()
  // 同步 globalThis.setInterval 的阶段状态，使后续读取反映本次处理结果
  globalThis.setInterval = previous.setInterval
  // 同步 globalThis.clearInterval 的阶段状态，使后续读取反映本次处理结果
  globalThis.clearInterval = previous.clearInterval
  // 根据 previous、document、undefined 区分处理路径，只推进当前适用的逻辑
  if (previous.document === undefined) delete globalThis.document
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else globalThis.document = previous.document
  // 同步 Date.now 的阶段状态，使后续读取反映本次处理结果
  Date.now = previous.now
  // 在 check-licensing-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  delete globalThis.lifecycleTest
}

// 双语实际模板要提供管理入口、通用联系文案和读取失败重试；永久授权不显示提醒。
const licensingContact = compileComponent(readFileSync('src/components/LicensingContact.vue', 'utf8'), 'LicensingContact.vue')
const notice = compileComponent(readFileSync('src/components/LicensingLifecycleNotice.vue', 'utf8'),
  'LicensingLifecycleNotice.vue', { bindings: { licensingLifecycleNotice, LicensingContact: licensingContact } })
// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 固定 messages 的成员与顺序，使后续处理有明确输入范围
  const messages = { ...JSON.parse(readFileSync(`src/locales/${language}/licensing.json`, 'utf8')),
    ...JSON.parse(readFileSync(`src/locales/${language}/common.json`, 'utf8')) }
  // 逐项处理 status、signed、now、deadline、DAY，限定本轮处理的输入范围
  for (const props of [{ status: signed, now: deadline - 7 * DAY },
    { status: { ...signed, user_limit_exceeded: true }, now: deadline - DAY }, { unavailable: true }]) {
    // 经 createLocalizedApp 准备 app，供后续回归核对使用
    const app = createLocalizedApp(notice, props, language, messages)
    // 通过 app.component 完成 check-licensing-lifecycle 此阶段的边界操作
    app.component('el-alert', { setup: (_, { slots }) => () => vue.h('aside', [slots.title?.(), slots.default?.()]) })
    // 通过 app.component 完成 check-licensing-lifecycle 此阶段的边界操作
    app.component('router-link', { props: ['to'], setup: (props, { slots }) => () => vue.h('a', { href: props.to }, slots.default?.()) })
    // 通过 app.component 完成 check-licensing-lifecycle 此阶段的边界操作
    app.component('el-button', { setup: (_, { slots }) => () => vue.h('button', slots.default?.()) })
    // 经 renderToString 准备 html，供后续回归核对使用
    const html = await renderToString(app)
    // 核对 html、includes 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
    assert.ok(html.includes('href="/licensing"'))
    // 核对 html、includes、messages、licensing、lifecycle 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
    assert.ok(html.includes(messages.licensing.lifecycle.contact))
    assert.ok(html.includes(`href="https://bustoken-license-requests-woody.bloomy-rat-8008.chatgpt.site/?lang=${language === 'en' ? 'en' : 'zh'}"`))
    assert.ok(html.includes(messages.licensing.lifecycle.contactAction))
    assert.ok(html.includes(messages.licensing.lifecycle.contactPrivacy))
    // 根据 props、unavailable 区分处理路径，只推进当前适用的逻辑
    if (props.unavailable) assert.ok(html.includes(messages.common.retry))
    // 核对 html、includes 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
    assert.ok(!html.includes('licensing.lifecycle.'))
  }
  // 经 createLocalizedApp 准备 app，供后续回归核对使用
  const app = createLocalizedApp(notice, { status: { ...signed, expires_at: null } }, language, messages)
  // 逐项处理 ，限定本轮处理的输入范围
  for (const name of ['el-alert', 'el-button', 'router-link']) app.component(name, { render: () => null })
  // 核对 renderToString、app、includes、messages、licensing 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
  assert.ok(!(await renderToString(app)).includes(messages.licensing.lifecycle.contact), 'No reminder for perpetual grants')
}

// 导入成功调用管理页的实际恢复函数，保证页面与全局提醒同时重读最新授权。
let pageReads = 0, reminderReads = 0
// 经 compileSetup 准备 management，供后续回归核对使用
const management = compileSetup(readFileSync('src/views/platform/LicensingManagement.vue', 'utf8'),
  'LicensingManagement.vue', { useI18n: () => ({ t: key => key }),
    inject: () => async () => { reminderReads += 1 }, onMounted: () => {},
    licensingApi: { status: async () => { pageReads += 1; return signed },
      components: async () => ({ components: [] }), capabilities: async () => ({ actions: {} }), initialize: async () => {} },
    formatDateTime: value => value, errorMessage: () => 'synthetic failure', LicensingImport: {}, LicensingContact: licensingContact })
// 经 management.setup 准备 setup，供后续回归核对使用
const setup = management.setup({}, { expose: () => {} })
// 通过 setup.refreshAfterChange 完成 check-licensing-lifecycle 此阶段的边界操作
await setup.refreshAfterChange()
// 核对 pageReads 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(pageReads, 1)
// 核对 reminderReads 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(reminderReads, 1)
// 通过 setup.initialize 完成 check-licensing-lifecycle 此阶段的边界操作
await setup.initialize()
// 核对 pageReads 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(pageReads, 2)
// 核对 reminderReads 满足 check-licensing-lifecycle 的回归契约，失败即停止验收
assert.equal(reminderReads, 2)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Licensing lifecycle passed: UTC 30/7/0 boundaries, admin isolation, stale requests, recovery, disposal, bilingual rendering and import refresh.')

/** Exercise shared download transport, cancellation, single flight and cleanup. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref } from 'vue'

// Load the real small modules with explicit browser/dependency doubles.
const transportSource = fs.readFileSync('src/utils/download.js', 'utf8')
// 固定 requests 的成员与顺序，使后续处理有明确输入范围
const requests = []
// 固定 request 的成员与顺序，使后续处理有明确输入范围
const request = { get: async (url, options) => { requests.push({ url, options }); return new Blob(['ok']) } }
// 经 new Function('request', transportSource.replace(/^impo… 准备 transport，供后续回归核对使用
const transport = new Function('request', transportSource.replace(/^import .*$/mg, '').replace(/^export /mg, '') + '\nreturn { downloadBlob, saveBlob }')(request)
// 经 AbortController 准备 controller，供后续回归核对使用
const controller = new AbortController()
// 通过 transport.downloadBlob 完成 check-download-lifecycle 此阶段的边界操作
await transport.downloadBlob('/usage/export', { user_id: 7 }, controller.signal)
// 核对 requests 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.deepEqual(requests[0], { url: '/usage/export', options: { params: { user_id: 7 }, signal: controller.signal, responseType: 'blob', timeout: 75000 } })

// A click exception must still release both the anchor and its object URL.
let removed = 0
// 保存 revoked 的阶段状态，供 check-download-lifecycle 后续判断与输出使用
let revoked = 0
// 保存 clicked 的阶段状态，供 check-download-lifecycle 后续判断与输出使用
let clicked = 0
// 同步 globalThis.document 的阶段状态，使后续读取反映本次处理结果
globalThis.document = {
  body: { appendChild() {} },
  createElement: () => ({ remove() { removed++ }, click() { clicked++; throw new Error('click failed') } })
}
// 保存 originalCreate 的阶段状态，供 check-download-lifecycle 后续判断与输出使用
const originalCreate = URL.createObjectURL
// 保存 originalRevoke 的阶段状态，供 check-download-lifecycle 后续判断与输出使用
const originalRevoke = URL.revokeObjectURL
// 同步 URL.createObjectURL 的阶段状态，使后续读取反映本次处理结果
URL.createObjectURL = () => 'blob:test'
// 同步 URL.revokeObjectURL 的阶段状态，使后续读取反映本次处理结果
URL.revokeObjectURL = () => { revoked++ }
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 核对 transport、saveBlob、Blob 满足 check-download-lifecycle 的回归契约，失败即停止验收
  assert.throws(() => transport.saveBlob(new Blob(['complete']), 'report.csv'), /click failed/)
  // 核对 removed 满足 check-download-lifecycle 的回归契约，失败即停止验收
  assert.equal(removed, 1)
  // 核对 revoked 满足 check-download-lifecycle 的回归契约，失败即停止验收
  assert.equal(revoked, 1)
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // 同步 URL.createObjectURL 的阶段状态，使后续读取反映本次处理结果
  URL.createObjectURL = originalCreate
  // 同步 URL.revokeObjectURL 的阶段状态，使后续读取反映本次处理结果
  URL.revokeObjectURL = originalRevoke
  // 在 check-download-lifecycle 此阶段完成表达式求值，保留其声明的副作用
  delete globalThis.document
}

// The actual composable is evaluated with Vue refs and a captured unmount hook.
let unmount
// 固定 saved 的成员与顺序，使后续处理有明确输入范围
const saved = []
// 经 fs.readFileSync 准备 source，供后续回归核对使用
const source = fs.readFileSync('src/composables/useDownload.js', 'utf8')
// 经 new Function('onBeforeUnmount', 'ref', 'saveBlob', sou… 准备 useDownload，供后续回归核对使用
const useDownload = new Function('onBeforeUnmount', 'ref', 'saveBlob',
  source.replace(/^import .*$/mg, '').replace(/^export /mg, '') + '\nreturn useDownload'
)((fn) => { unmount = fn }, ref, (...args) => saved.push(args))
// 预留 resolve 的阶段状态，由实际命中的处理路径决定其内容
let resolve
// 预留 observedSignal 的阶段状态，由实际命中的处理路径决定其内容
let observedSignal
// 经 useDownload 准备 { downloading, runDownload }，供后续回归核对使用
const { downloading, runDownload, deliveryJob } = useDownload()
// 经 runDownload 准备 first，供后续回归核对使用
const queuedId = 'a'.repeat(32)
await runDownload(async () => ({ delivery: 'email', job_id: queuedId }), 'queued.csv')
assert.equal(deliveryJob.value, queuedId)
assert.equal(saved.length, 0, 'HTTP 202 must never create a file')
const first = runDownload((signal) => {
  // 同步 observedSignal 的阶段状态，使后续读取反映本次处理结果
  observedSignal = signal
  // 将 Promise、accept、resolve 交还调用方，结束本次处理路径
  return new Promise((accept) => { resolve = accept })
}, 'first.csv')
// 通过 runDownload 完成 check-download-lifecycle 此阶段的边界操作
await runDownload(() => { throw new Error('duplicate must not run') }, 'duplicate.csv')
// 核对 downloading、value 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(downloading.value, true)
// 通过 unmount 完成 check-download-lifecycle 此阶段的边界操作
unmount()
// 核对 observedSignal、aborted 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(observedSignal.aborted, true)
// 通过 resolve 完成 check-download-lifecycle 此阶段的边界操作
resolve(new Blob(['late']))
// 在 check-download-lifecycle 此阶段完成表达式求值，保留其声明的副作用
await first
// 核对 saved、length 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(saved.length, 0)
// 核对 downloading、value 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(downloading.value, false)

// Successful files save once; genuine errors propagate and leave the action reusable.
await runDownload(async () => new Blob(['success']), 'success.csv')
// 核对 saved、length 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(saved.length, 1)
// 核对 runDownload、Error 满足 check-download-lifecycle 的回归契约，失败即停止验收
await assert.rejects(runDownload(async () => { throw new Error('real error') }, 'failure.csv'), /real error/)
// 核对 downloading、value 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(downloading.value, false)
// 通过 runDownload 完成 check-download-lifecycle 此阶段的边界操作
await runDownload(async () => { throw Object.assign(new Error('cancelled'), { code: 'ERR_CANCELED' }) }, 'cancelled.csv')
// 核对 saved、length 满足 check-download-lifecycle 的回归契约，失败即停止验收
assert.equal(saved.length, 1)
// 通过 console.log 输出此处的诊断或检查结果
console.log('Shared downloads passed: transport, single flight, unmount races, errors and object-URL cleanup.')

/** Verify Blob error decoding without depending on DOM or Axios mocks. */
import assert from 'node:assert/strict'
// Exercise the same function wired into the production interceptor.
import { decodeDownloadError } from '../src/utils/downloadError.js'

// Both auth failures and export limits must preserve their translated envelope.
for (const status of [401, 413, 429, 504]) {
  // 固定 payload 的成员与顺序，使后续处理有明确输入范围
  const payload = { message: '请缩小时间范围', data: { error_code: 'USAGE_EXPORT_TOO_LARGE' } }
  // 固定 error 的成员与顺序，使后续处理有明确输入范围
  const error = { message: 'HTTP failure', response: { status, data: new Blob([JSON.stringify(payload)], { type: 'application/json' }) } }
  // 通过 decodeDownloadError 完成 check-download-errors 此阶段的边界操作
  await decodeDownloadError(error)
  // 核对 error、response、data 满足 check-download-errors 的回归契约，失败即停止验收
  assert.deepEqual(error.response.data, payload)
  // 核对 error、message 满足 check-download-errors 的回归契约，失败即停止验收
  assert.equal(error.message, payload.message)
}
// Binary files, oversized bodies and broken proxy responses keep the original failure.
for (const blob of [
  new Blob(['id,value\n1,2'], { type: 'text/csv' }),
  new Blob(['invalid'], { type: 'application/json' }),
  new Blob(['x'.repeat(65537)], { type: 'application/json' })
]) {
  // 固定 error 的成员与顺序，使后续处理有明确输入范围
  const error = { message: 'original', response: { data: blob } }
  // 通过 decodeDownloadError 完成 check-download-errors 此阶段的边界操作
  await decodeDownloadError(error)
  // 核对 error、response、data 满足 check-download-errors 的回归契约，失败即停止验收
  assert.equal(error.response.data, blob)
  // 核对 error、message 满足 check-download-errors 的回归契约，失败即停止验收
  assert.equal(error.message, 'original')
}
// Network/cancellation failures have no HTTP body and remain unchanged.
await decodeDownloadError({ message: 'network' })
// 通过 console.log 输出此处的诊断或检查结果
console.log('download Blob error checks passed')

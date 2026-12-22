/** Shared Blob request and object-URL cleanup for authenticated exports. */
import request from './request'

/** Allow the server's bounded bulk operation to return its own timeout response. */
export function downloadBlob(url, params, signal) {
  // One timeout and cancellation contract applies to all generated downloads.
  return request.get(url, { params, signal, responseType: 'blob', timeout: 75000 })
}

/** Save a fully received Blob and always release temporary DOM/browser resources. */
export function saveBlob(payload, filename) {
  // 保存 blob 的阶段状态，供 download 后续判断与输出使用
  const blob = payload instanceof Blob ? payload : new Blob([payload])
  // 经 URL.createObjectURL 准备 url，供后续状态判断或输出复用
  const url = URL.createObjectURL(blob)
  // 经 document.createElement 准备 anchor，供后续状态判断或输出复用
  const anchor = document.createElement('a')
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // Append for browsers that require a connected download anchor.
    anchor.href = url
    // 同步 anchor.download 的阶段状态，使后续读取反映本次处理结果
    anchor.download = filename
    // 通过 document.body.appendChild 完成 download 此阶段的边界操作
    document.body.appendChild(anchor)
    // 通过 anchor.click 完成 download 此阶段的边界操作
    anchor.click()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // Exceptions during click cannot leave a DOM node or object URL behind.
    anchor.remove()
    // 通过 URL.revokeObjectURL 完成 download 此阶段的边界操作
    URL.revokeObjectURL(url)
  }
}

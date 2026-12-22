/** Decode small JSON error envelopes returned to Blob download requests. */
export async function decodeDownloadError(error) {
  // Successful files and oversized/non-JSON error pages must not be read as text.
  const data = error.response?.data
  // 根据 data、Blob、size、type、toLowerCase 区分处理路径，只推进当前适用的逻辑
  if (!(data instanceof Blob) || data.size > 65536 || !data.type.toLowerCase().includes('json')) return
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // Preserve the original error if a proxy returned malformed JSON.
    const payload = JSON.parse(await data.text())
    // 根据 payload、Array、isArray 区分处理路径，只推进当前适用的逻辑
    if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return
    // 同步 error.response.data 的阶段状态，使后续读取反映本次处理结果
    error.response.data = payload
    // Both shared notifications and inline page errors use the backend's translated message.
    if (typeof payload.message === 'string') error.message = payload.message
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // Keep the original HTTP error available to the normal interceptor.
  }
}

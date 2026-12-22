/** Retained producer checkpoints are evidence snapshots, not a live all-service guarantee. */
export function recordingSummary(value) {
  // 经 Map 准备 instances，供后续状态判断或输出复用
  const instances = new Map()
  // 逐项处理 value、instances、instance_id，限定本轮处理的输入范围
  for (const item of [...(value?.instances || []), ...(value?.instance_id ? [value] : [])]) {
    // 根据 item、instance_id 区分处理路径，只推进当前适用的逻辑
    if (!item?.instance_id) continue
    // 经 instances.get 准备 previous，供后续状态判断或输出复用
    const previous = instances.get(item.instance_id)
    // 根据 previous、String、item、observed_at 区分处理路径，只推进当前适用的逻辑
    if (!previous || String(item.observed_at || '') >= String(previous.observed_at || '')) instances.set(item.instance_id, item)
  }
  // 经 [...instances.values()].filter 准备 producers，供后续状态判断或输出复用
  const producers = [...instances.values()].filter(item => ['database', 'spool', 'unavailable'].includes(item.recording))
  // 为 count 固定可复用的处理边界，调用时再执行函数体
  const count = value => Number.isFinite(Number(value)) ? Math.max(0, Number(value)) : 0
  // 保存 unavailable 的阶段状态，供 requestAuditRecording 后续判断与输出使用
  const unavailable = producers.filter(item => item.recording === 'unavailable').length
  // 保存 degraded 的阶段状态，供 requestAuditRecording 后续判断与输出使用
  const degraded = producers.filter(item => item.recording === 'spool').length
  // 经 producers.reduce 准备 gaps，供后续状态判断或输出复用
  const gaps = producers.reduce((total, item) => total + count(item.counts?.gaps), 0)
  // 保存 pending 的阶段状态，供 requestAuditRecording 后续判断与输出使用
  const pending = value?.database_backlog?.pending == null ? null : count(value.database_backlog.pending)
  // 保存 files 的阶段状态，供 requestAuditRecording 后续判断与输出使用
  const files = value?.spool?.files == null ? null : count(value.spool.files)
  // 将 unavailable、degraded、gaps、pending、files 交还调用方，结束本次处理路径
  return {
    unavailable, degraded, gaps, pending, files,
    oldest: value?.database_backlog?.oldest_age_seconds ?? null,
    type: unavailable ? 'error' : degraded || gaps || pending || files ? 'warning' : 'info',
    producers: producers.sort((a, b) => String(b.observed_at || '').localeCompare(String(a.observed_at || ''))),
  }
}

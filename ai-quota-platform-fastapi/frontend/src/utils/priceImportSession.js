// Keep editing intent within this app session, never preview tokens or credentials.
// Bounded by user/enterprise key; a new login cannot read another user's choices.
const sessions = new Map()
// 导出接口：定义函数 readPriceImportSession，接收 key
export function readPriceImportSession(key) {
  // 将 key、sessions、has、structuredClone、get 交还调用方，结束本次处理路径
  return key && sessions.has(key) ? structuredClone(sessions.get(key)) : null
}
// 导出接口：定义函数 savePriceImportSession，接收 key, value
export function savePriceImportSession(key, value) {
  // 根据 key 区分处理路径，只推进当前适用的逻辑
  if (!key) return
  // 通过 sessions.delete 完成 priceImportSession 此阶段的边界操作
  sessions.delete(key)
  // 通过 sessions.set 完成 priceImportSession 此阶段的边界操作
  sessions.set(key, JSON.parse(JSON.stringify(value)))
  // 以 sessions、size 约束重复处理，避免越过此处约定的终止边界
  while (sessions.size > 20) sessions.delete(sessions.keys().next().value)
}

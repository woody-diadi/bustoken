// A missing measurement must never be rendered as a zero cache-read ratio.
export function cacheRatio(value) {
  // 根据 value、Number、isFinite 区分处理路径，只推进当前适用的逻辑
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 1) return null
  // 将 value、toFixed 交还调用方，结束本次处理路径
  return `${(value * 100).toFixed(1)}%`
}
// 导出接口：定义函数 cacheObservationLabel，接收 observation, t
export function cacheObservationLabel(observation, t) {
  // 根据 observation、status 区分处理路径，只推进当前适用的逻辑
  if (!observation || observation.status !== 'known') return t('usageExplorer.cache.unknown')
  // 将 cacheRatio、observation、read_ratio、t 交还调用方，结束本次处理路径
  return cacheRatio(observation.read_ratio) ?? t('usageExplorer.cache.noRatio')
}

// Shared range defaults keep financial/statistical days independent of browser location.
import { ref, toValue } from 'vue'
// 复用 ../api/businessTime 的正式接口，避免在本模块复制其实现
import { getBusinessTime } from '../api/businessTime'

/** Resolve the default business day before queries, preserving user-selected explicit instants. */
export function useBusinessRange(enterpriseId) {
  // Empty is a loading state, never permission to issue an unbounded initial query.
  const range = ref([])
  // 将 businessTimezone 纳入响应式状态，使界面跟随其变化更新
  const businessTimezone = ref('')
  // 预留 resolvedScope 的阶段状态，由实际命中的处理路径决定其内容
  let resolvedScope
  // 保存 generation 的阶段状态，供 useBusinessRange 后续判断与输出使用
  let generation = 0

  // 定义异步函数 ensureBusinessRange，接收 无显式参数
  async function ensureBusinessRange() {
    // A selected enterprise change invalidates the previous enterprise's calendar.
    const scope = toValue(enterpriseId) || null
    // 根据 resolvedScope、scope、range、value、length 区分处理路径，只推进当前适用的逻辑
    if (resolvedScope === scope && range.value?.length === 2) return true
    // 保存 ticket 的阶段状态，供 useBusinessRange 后续判断与输出使用
    const ticket = ++generation
    // 经 getBusinessTime 准备 context，供后续状态判断或输出复用
    const context = await getBusinessTime(scope)
    // 根据 ticket、generation、toValue、enterpriseId、scope 区分处理路径，只推进当前适用的逻辑
    if (ticket !== generation || (toValue(enterpriseId) || null) !== scope) return false
    // 同步 range.value 的阶段状态，使后续读取反映本次处理结果
    range.value = [context.periods.today.start_at, context.periods.today.end_at]
    // 同步 businessTimezone.value 的阶段状态，使后续读取反映本次处理结果
    businessTimezone.value = context.timezone
    // 同步 resolvedScope 的阶段状态，使后续读取反映本次处理结果
    resolvedScope = scope
    // 将 此分支约定的值 交还调用方，结束本次处理路径
    return true
  }

  // 定义函数 resetBusinessRange，接收 无显式参数
  function resetBusinessRange() {
    // A reset resolves today's boundaries again, including after midnight or a scope switch.
    generation += 1
    // 同步 resolvedScope 的阶段状态，使后续读取反映本次处理结果
    resolvedScope = undefined
    // 同步 range.value 的阶段状态，使后续读取反映本次处理结果
    range.value = []
  }

  // 将 range、businessTimezone、ensureBusinessRange、resetBusinessRange 交还调用方，结束本次处理路径
  return { range, businessTimezone, ensureBusinessRange, resetBusinessRange }
}

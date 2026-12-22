/** 有限动作准入观察；实际操作仍由后端守卫检查，不替代角色与企业权限。 */
// 每个页面持有独立状态，不在浏览器缓存跨账号权益或部署人数。
import { ref, watch } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../api/licensing 的正式接口，避免在本模块复制其实现
import { licensingApi } from '../api/licensing'

// 导出接口：定义函数 useLicensingCapabilities，接收 无显式参数
export function useLicensingCapabilities() {
  // 查询失败或账号切换立即收回按钮可用状态，迟到响应不能恢复旧账号权益。
  const auth = useAuthStore()
  // 经 useI18n 准备 { t }，供后续状态判断或输出复用
  const { t } = useI18n()
  // 身份和权益原子更新，让 computed/watch 在首次拒绝时也订阅同一个快照。
  const snapshot = ref(null)
  // 将 loading 纳入响应式状态，使界面跟随其变化更新
  const loading = ref(false)
  // 保存 generation 的阶段状态，供 useLicensingCapabilities 后续判断与输出使用
  let generation = 0

  // 定义异步函数 refresh，接收 无显式参数
  async function refresh() {
    // 序号覆盖同页并发刷新，后来的观察结果拥有最终解释权。
    const requestGeneration = ++generation
    // 保存 token 的阶段状态，供 useLicensingCapabilities 后续判断与输出使用；保存 userId 的阶段状态，供 useLicensingCapabilities 后续判断与输出使用
    const token = auth.token, userId = auth.user?.id
    // 同会话刷新不造成图表和弹窗闪退；失败或身份变化才撤回旧观察。
    if (snapshot.value?.token !== token || snapshot.value?.userId !== userId) snapshot.value = null
    // 未登录不能调用会话专用接口；登录页使用独立匿名 SSO 发现。
    if (!auth.token) { loading.value = false; return }
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = true
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 经 licensingApi.capabilities 准备 result，供后续状态判断或输出复用
      const result = await licensingApi.capabilities()
      // 根据 generation、requestGeneration、auth、token、user 区分处理路径，只推进当前适用的逻辑
      if (generation === requestGeneration && auth.token === token && auth.user?.id === userId) {
        // 同步 snapshot.value 的阶段状态，使后续读取反映本次处理结果
        snapshot.value = { token, userId, capabilities: result }
        // 将 result 交还调用方，结束本次处理路径
        return result
      }
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 拒绝保留旧权益；历史查询、停用与恢复控件不依赖此快照。
      if (generation === requestGeneration) snapshot.value = null
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 根据 generation、requestGeneration 区分处理路径，只推进当前适用的逻辑
      if (generation === requestGeneration) loading.value = false
    }
  }

  // Token 更新和账号身份变化重新观察，不使用管理员角色自动放行商业动作。
  watch(() => [auth.token, auth.user?.id], refresh, { immediate: true })
  // 为 allowed 固定可复用的处理边界，调用时再执行函数体
  const allowed = (action) => snapshot.value?.token === auth.token && snapshot.value?.userId === auth.user?.id
    && snapshot.value?.capabilities?.actions?.[action]?.allowed === true
  // 为 reason 固定可复用的处理边界，调用时再执行函数体
  const reason = (action) => {
    // 稳定代码用于本地语言提示，不需要向企业主暴露原始人数或上限。
    // 并发检查尚未完成时不能用旧快照返回空拒绝原因。
    if (loading.value) return t('licensing.checking')
    // 根据 allowed、action 区分处理路径，只推进当前适用的逻辑
    if (allowed(action)) return ''
    // 保存 code 的阶段状态，供 useLicensingCapabilities 后续判断与输出使用
    const code = snapshot.value?.capabilities?.actions?.[action]?.reason_code || 'LICENSE_CHECK_UNAVAILABLE'
    // 将 t、code 交还调用方，结束本次处理路径
    return t(`licensing.reasons.${code}`)
  }
  // 定义异步函数 ensure，接收 action
  async function ensure(action) {
    // 每次新的商业动作先观察当前授权，检查失败收回操作资格；后端仍独立验权。
    const result = await refresh()
    // 将 result、actions、action、allowed 交还调用方，结束本次处理路径
    return result?.actions?.[action]?.allowed === true && allowed(action)
  }
  // 页面提示仅展示已确认的拒绝或故障；查询中的临时状态仍可供主动操作反馈使用。
  const notice = (action) => loading.value || !auth.token ? '' : reason(action)
  // 将 allowed、reason、notice、refresh、ensure 交还调用方，结束本次处理路径
  return { allowed, reason, notice, refresh, ensure }
}

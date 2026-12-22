/** 后台公共布局的管理员授权提醒，不向普通用户查询部署人数。 */
// 使用响应式身份和可取消请求，旧账号状态不跨登录会话展示。
import { onScopeDispose, ref, watch } from 'vue'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../api/licensing 的正式接口，避免在本模块复制其实现
import { licensingApi } from '../api/licensing'

// 导出接口：定义函数 useLicensingLifecycle，接收 无显式参数
export function useLicensingLifecycle() {
  // 提醒不参与权限判定；网络失败只展示重试入口并保留管理页面可达。
  const auth = useAuthStore()
  // 将 status 纳入响应式状态，使界面跟随其变化更新
  const status = ref(null)
  // 将 unavailable 纳入响应式状态，使界面跟随其变化更新
  const unavailable = ref(false)
  // 将 now 纳入响应式状态，使界面跟随其变化更新
  const now = ref(Date.now())
  // 保存 generation 的阶段状态，供 useLicensingLifecycle 后续判断与输出使用
  let generation = 0
  // 保存 controller 的阶段状态，供 useLicensingLifecycle 后续判断与输出使用
  let controller = null
  // 保存 clock 的阶段状态，供 useLicensingLifecycle 后续判断与输出使用
  let clock = null
  // 保存 poll 的阶段状态，供 useLicensingLifecycle 后续判断与输出使用
  let poll = null
  // 保存 disposed 的阶段状态，供 useLicensingLifecycle 后续判断与输出使用
  let disposed = false

  // 定义异步函数 refresh，接收 无显式参数
  async function refresh() {
    // 后发请求覆盖先发请求，账号切换或卸载后的迟到结果必须丢弃。
    if (disposed || !auth.token || !auth.isAdmin) return
    // 保存 requestGeneration 的阶段状态，供 useLicensingLifecycle 后续判断与输出使用
    const requestGeneration = ++generation
    // 通过 controller?.abort 完成 useLicensingLifecycle 此阶段的边界操作
    controller?.abort()
    // 经 AbortController 准备 requestController，供后续状态判断或输出复用
    const requestController = new AbortController()
    // 同步 controller 的阶段状态，使后续读取反映本次处理结果
    controller = requestController
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 经 licensingApi.status 准备 result，供后续状态判断或输出复用
      const result = await licensingApi.status({ signal: requestController.signal, skipErrorMessage: true })
      // 根据 generation、requestGeneration、disposed 区分处理路径，只推进当前适用的逻辑
      if (generation !== requestGeneration || disposed) return
      // 同步 status.value 的阶段状态，使后续读取反映本次处理结果
      status.value = result
      // 同步 unavailable.value 的阶段状态，使后续读取反映本次处理结果
      unavailable.value = false
      // 同步 now.value 的阶段状态，使后续读取反映本次处理结果
      now.value = Date.now()
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 根据 generation、requestGeneration、disposed 区分处理路径，只推进当前适用的逻辑
      if (generation !== requestGeneration || disposed) return
      // 同步 status.value 的阶段状态，使后续读取反映本次处理结果
      status.value = null
      // 同步 unavailable.value 的阶段状态，使后续读取反映本次处理结果
      unavailable.value = true
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 根据 generation、requestGeneration 区分处理路径，只推进当前适用的逻辑
      if (generation === requestGeneration) controller = null
    }
  }

  // 定义函数 stopObservation，接收 无显式参数
  function stopObservation() {
    // 同步清除敏感状态，并停止身份已失效的请求和计时器。
    generation += 1
    // 通过 controller?.abort 完成 useLicensingLifecycle 此阶段的边界操作
    controller?.abort()
    // 同步 controller 的阶段状态，使后续读取反映本次处理结果
    controller = null
    // 通过 clearInterval 完成 useLicensingLifecycle 此阶段的边界操作
    clearInterval(clock)
    // 通过 clearInterval 完成 useLicensingLifecycle 此阶段的边界操作
    clearInterval(poll)
    // 同步 clock 的阶段状态，使后续读取反映本次处理结果
    clock = null
    // 同步 poll 的阶段状态，使后续读取反映本次处理结果
    poll = null
    // 同步 status.value 的阶段状态，使后续读取反映本次处理结果
    status.value = null
    // 同步 unavailable.value 的阶段状态，使后续读取反映本次处理结果
    unavailable.value = false
  }

  // 每分钟重读服务端人数；独立时钟确保临近到期提示在截止时立即变化。
  watch(() => [auth.token, auth.user?.id, auth.isAdmin], () => {
    // 通过 stopObservation 完成 useLicensingLifecycle 此阶段的边界操作
    stopObservation()
    // 根据 auth、token、isAdmin 区分处理路径，只推进当前适用的逻辑
    if (!auth.token || !auth.isAdmin) return
    // 同步 now.value 的阶段状态，使后续读取反映本次处理结果
    now.value = Date.now()
    // 在 useLicensingLifecycle 此阶段完成表达式求值，保留其声明的副作用
    void refresh()
    // 同步 clock 的阶段状态，使后续读取反映本次处理结果
    clock = setInterval(() => { now.value = Date.now() }, 1000)
    // 同步 poll 的阶段状态，使后续读取反映本次处理结果
    poll = setInterval(() => { void refresh() }, 60000)
  }, { immediate: true, flush: 'sync' })

  // 返回后台时重读状态；退出布局后不保留监听器或后台轮询。
  const visibilityChanged = () => { if (document.visibilityState === 'visible') void refresh() }
  // 根据 document 区分处理路径，只推进当前适用的逻辑
  if (typeof document !== 'undefined') document.addEventListener('visibilitychange', visibilityChanged)
  // 通过 onScopeDispose 完成 useLicensingLifecycle 此阶段的边界操作
  onScopeDispose(() => {
    // 同步 disposed 的阶段状态，使后续读取反映本次处理结果
    disposed = true
    // 通过 stopObservation 完成 useLicensingLifecycle 此阶段的边界操作
    stopObservation()
    // 根据 document 区分处理路径，只推进当前适用的逻辑
    if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', visibilityChanged)
  })
  // 将 status、unavailable、now、refresh 交还调用方，结束本次处理路径
  return { status, unavailable, now, refresh }
}

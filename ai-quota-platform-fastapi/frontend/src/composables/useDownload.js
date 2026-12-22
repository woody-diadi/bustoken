/** Share single-flight downloads and page-lifetime cancellation. */
import { onBeforeUnmount, ref } from 'vue'
// 复用 ../utils/download 的正式接口，避免在本模块复制其实现
import { saveBlob } from '../utils/download'

/** Return a reusable download action with one pending request per component. */
export function useDownload() {
  // 将 downloading 纳入响应式状态，使界面跟随其变化更新
  const downloading = ref(false)
  const deliveryJob = ref(null)
  // 保存 controller 的阶段状态，供 useDownload 后续判断与输出使用
  let controller = null

  /** Request a complete file, then save it only if the component is still mounted. */
  async function runDownload(load, filename) {
    // 根据 downloading、value 区分处理路径，只推进当前适用的逻辑
    if (downloading.value) return
    // 经 AbortController 准备 active，供后续状态判断或输出复用
    const active = new AbortController()
    // 同步 controller 的阶段状态，使后续读取反映本次处理结果
    controller = active
    // 同步 downloading.value 的阶段状态，使后续读取反映本次处理结果
    downloading.value = true
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 经 load 准备 payload，供后续状态判断或输出复用
      const payload = await load(active.signal)
      // A completed response racing with unmount must not open a stale download.
      if (active.signal.aborted) return
      if (payload?.delivery === 'email') {
        deliveryJob.value = payload.job_id
        return
      }
      saveBlob(payload, filename)
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // 根据 active、signal、aborted、error、code 区分处理路径，只推进当前适用的逻辑
      if (!active.signal.aborted && error.code !== 'ERR_CANCELED') throw error
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 同步 controller 的阶段状态，使后续读取反映本次处理结果
      controller = null
      // 同步 downloading.value 的阶段状态，使后续读取反映本次处理结果
      downloading.value = false
    }
  }

  // Leaving the page cancels server work even while preflight is still running.
  onBeforeUnmount(() => controller?.abort())
  // 将 downloading、runDownload 交还调用方，结束本次处理路径
  return { downloading, runDownload, deliveryJob }
}

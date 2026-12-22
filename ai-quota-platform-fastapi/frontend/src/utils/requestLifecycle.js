/** Scope generations and independent request channels; no Vue or shared global state. */
export function createRequestLifecycle() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let generation = 0
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let epochs = Object.create(null)
  // 结束当前分支并向调用方传递结果或错误。
  return {
    // 定义方法 generation，由调用方按声明参数触发
    get generation() { return generation },
    /** Invalidate all in-flight reads, for scope changes or component teardown. */
    reset() { generation += 1; epochs = Object.create(null); return generation },
    /** Invalidate one channel without disturbing unrelated reads. */
    begin(key = 'default') {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const epoch = (epochs[key] || 0) + 1
      // 同步 epochs[key] 的阶段状态，使后续读取反映本次处理结果
      epochs[key] = epoch
      // 结束当前分支并向调用方传递结果或错误。
      return { generation, key, epoch }
    },
    /** A completion may update UI only while its generation and channel are current. */
    isCurrent(token) {
      // 结束当前分支并向调用方传递结果或错误。
      return typeof token === 'number'
        ? token === generation
        : token?.generation === generation && epochs[token.key] === token.epoch
    },
    /** Run callbacks only for the latest read; optionally propagate errors for the caller. */
    async load(key, load, { onSuccess, onError, onFinally, rethrow = false } = {}) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const token = this.begin(key)
      // 统一处理异步操作失败和资源收尾。
      try {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const result = await load(token)
        // 根据当前状态选择对应的界面或交互分支。
        if (!this.isCurrent(token)) return false
        // 通过 onSuccess 完成 requestLifecycle 此阶段的边界操作
        await onSuccess?.(result, token)
        // 结束当前分支并向调用方传递结果或错误。
        return true
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch (error) {
        // 根据当前状态选择对应的界面或交互分支。
        if (this.isCurrent(token)) onError?.(error)
        // 根据当前状态选择对应的界面或交互分支。
        if (rethrow) throw error
        // 结束当前分支并向调用方传递结果或错误。
        return false
      // 无论受保护步骤成功或失败，均在此完成最终收尾
      } finally {
        // 根据当前状态选择对应的界面或交互分支。
        if (this.isCurrent(token)) onFinally?.()
      }
    }
  }
}

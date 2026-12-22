/**
 * ============================================
 * 表单键盘提交辅助
 * ============================================
 *
 * 在输入框按 Enter 触发提交，同时避开 textarea 与 IME 组字中的误提交。
 *
 * 导出：createEnterSubmitHandler
 */
/**
 * 生成 Enter 提交处理器。
 * @param {Function} submit 实际提交函数
 * @returns {(event: KeyboardEvent) => void}
 */
// 定义 createEnterSubmitHandler 的前端行为与交互边界。
export function createEnterSubmitHandler(submit) {
  // 结束当前分支并向调用方传递结果或错误。
  return (event) => {
    // 根据当前状态选择对应的界面或交互分支。
    if (event.target?.tagName === 'TEXTAREA' || event.isComposing) return
    // 阻止浏览器默认事件行为，由此处逻辑接管
    event.preventDefault()
    // 通过 submit 完成 formEvents 此阶段的边界操作
    submit()
  }
}

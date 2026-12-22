/**
 * ============================================
 * 表格键盘上下移动 / Enter 打开
 * ============================================
 *
 * 给 el-table 增加 Excel 式导航：方向键改当前行并滚动，Enter 触发回调。
 *
 * 导出：useTableKeyboardNavigation
 */
/**
 * 生成表格 keydown 处理函数。
 * @param {Object} options
 * @param {import('vue').Ref<Array>} options.rows 当前页数据
 * @param {import('vue').Ref<Object|null>} options.currentRow 当前高亮行
 * @param {import('vue').Ref} options.tableRef el-table 实例
 * @param {(row: Object) => void} options.onEnter Enter 回调
 * @param {string} [options.rowKey='id']
 * @param {number} [options.rowHeight=48] 估算行高，用于 scrollTo
 * @returns {(event: KeyboardEvent) => void}
 */
// 定义 useTableKeyboardNavigation 的前端行为与交互边界。
export function useTableKeyboardNavigation({ rows, currentRow, tableRef, onEnter, rowKey = 'id', rowHeight = 48 }) {
  /** 根据键盘方向更新当前行，Enter 则触发当前行回调。 */
  return function handleTableKeydown(event) {
    // 空表或非导航键不改变选中行，也不阻止浏览器默认行为。
    if (!rows.value.length || !['ArrowDown', 'ArrowUp', 'Enter'].includes(event.key)) return
    // 阻止浏览器默认事件行为，由此处逻辑接管
    event.preventDefault()

    // Enter 只打开当前行，不参与上下移动计算。
    if (event.key === 'Enter') {
      // 根据当前状态选择对应的界面或交互分支。
      if (currentRow.value) onEnter(currentRow.value)
      // 结束当前分支并向调用方传递结果或错误。
      return
    }

    // 初始化或更新当前状态，供后续渲染和交互使用。
    const currentIndex = Math.max(0, rows.value.findIndex((row) => row[rowKey] === currentRow.value?.[rowKey]))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const offset = event.key === 'ArrowDown' ? 1 : -1
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const nextIndex = Math.min(rows.value.length - 1, Math.max(0, currentIndex + offset))
    // 同步 currentRow.value 的阶段状态，使后续读取反映本次处理结果
    currentRow.value = rows.value[nextIndex]
    // 通过 tableRef.value?.setCurrentRow 完成 useTableKeyboardNavigation 此阶段的边界操作
    tableRef.value?.setCurrentRow(currentRow.value)
    // 通过 tableRef.value?.scrollTo 完成 useTableKeyboardNavigation 此阶段的边界操作
    tableRef.value?.scrollTo?.({ top: nextIndex * rowHeight })
  }
}

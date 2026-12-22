<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-pagination
    v-bind="$attrs"
    v-model:current-page="page"
    v-model:page-size="pageSize"
    class="app-pagination"
    :page-sizes="pageSizes"
    :total="total"
    :layout="paginationLayout"
    @size-change="handleSizeChange"
    @current-change="handleCurrentChange"
  />
</template>

<script setup>
/**
 * 统一分页：page/pageSize 双向绑定。
 * size 与 current 连续变化时用微任务合并成一次 change，避免连打两次列表请求。
 */
defineOptions({ inheritAttrs: false })

// 初始化或更新当前状态，供后续渲染和交互使用。
const page = defineModel('page', { type: Number, default: 1 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageSize = defineModel('pageSize', { type: Number, default: 20 })

// 通过 defineProps 完成 AppPagination 此阶段的边界操作
defineProps({
  total: { type: Number, default: 0 },
  pageSizes: { type: Array, default: () => [10, 20, 50, 100] },
  paginationLayout: { type: String, default: 'total, sizes, prev, pager, next, jumper' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['change', 'size-change', 'current-change'])
// 初始化或更新当前状态，供后续渲染和交互使用。
let changeQueued = false

// 同一轮事件里 page/pageSize 都变时只通知父组件刷新一次
function queueChange() {
  // 根据当前状态选择对应的界面或交互分支。
  if (changeQueued) return
  // 同步 changeQueued 的阶段状态，使后续读取反映本次处理结果
  changeQueued = true
  // 通过 queueMicrotask 完成 AppPagination 此阶段的边界操作
  queueMicrotask(() => {
    // 同步 changeQueued 的阶段状态，使后续读取反映本次处理结果
    changeQueued = false
    // 执行外部调用或状态同步，并保持失败反馈可见。
    emit('change')
  })
}

/** 处理 handleSizeChange 相关的页面状态与交互。 */
function handleSizeChange(value) {
  // 执行外部调用或状态同步，并保持失败反馈可见。
  emit('size-change', value)
  // 通过 queueChange 完成 AppPagination 此阶段的边界操作
  queueChange()
}

/** 处理 handleCurrentChange 相关的页面状态与交互。 */
function handleCurrentChange(value) {
  // 执行外部调用或状态同步，并保持失败反馈可见。
  emit('current-change', value)
  // 通过 queueChange 完成 AppPagination 此阶段的边界操作
  queueChange()
}
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.app-pagination { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: flex-end; }
</style>

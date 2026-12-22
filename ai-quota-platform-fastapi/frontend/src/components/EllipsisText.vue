<!--
  ============================================
  单行文本省略组件（show-overflow-tooltip 的零成本替代）
  ============================================
  为什么不用 el-table-column 的 show-overflow-tooltip？
  该属性会为每个单元格挂 JS mouse 监听并动态创建 tooltip 浮层，
  大表格下是明显的性能开销。本组件用纯 CSS text-overflow: ellipsis
  实现省略，用原生 title 属性提供悬浮全文，零 JS 监听。

  用法（表格单元格内）：
    <el-table-column :label="..." min-width="170">
      <template #default="{ row }"><EllipsisText :value="row.metric_key" /></template>
    </el-table-column>
-->
<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <span class="cell-ellipsis" :title="titleText">{{ displayText }}</span>
</template>

<script setup>
/**
 * 超长文本省略：空值显示 "-"，非空才设置 title 便于悬浮看全文。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  value: { type: [String, Number], default: null }
})

// 依赖 value：空值统一走占位符
const isEmpty = computed(() => props.value === null || props.value === undefined || props.value === '')
// 初始化或更新当前状态，供后续渲染和交互使用。
const displayText = computed(() => (isEmpty.value ? '-' : String(props.value)))
// 空值不挂 title，避免悬浮提示出现无意义的 "-"
const titleText = computed(() => (isEmpty.value ? undefined : String(props.value)))
</script>

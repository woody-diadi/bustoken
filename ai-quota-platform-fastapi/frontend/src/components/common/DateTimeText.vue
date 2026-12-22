<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <component :is="tag" class="date-time-text">{{ formatDateTime(value, emptyValue) }}</component>
</template>

<script setup>
/**
 * 时间文本：用 formatDateTime 把接口时间显示为本地 YYYY-MM-DD HH:mm:ss。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { formatDateTime } from '../../utils/dateTime'

// 通过 defineProps 完成 DateTimeText 此阶段的边界操作
defineProps({
  value: { type: [String, Number, Date], default: null },
  emptyValue: { type: String, default: '-' },
  tag: { type: String, default: 'span' }
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.date-time-text { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: nowrap; }
</style>

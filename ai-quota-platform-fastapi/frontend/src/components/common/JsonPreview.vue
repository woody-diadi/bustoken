<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <pre class="json-preview">{{ formatJson(value, emptyValue) }}</pre>
</template>

<script setup>
/**
 * JSON 预览：对象格式化为缩进文本，字符串原样展示。
 * 依赖 utils/display.formatJson。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { formatJson } from '../../utils/display'

// 通过 defineProps 完成 JsonPreview 此阶段的边界操作
defineProps({
  value: { type: [String, Number, Boolean, Array, Object], default: null },
  emptyValue: { type: String, default: '-' }
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.json-preview {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin: 0;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 10px;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  max-height: 300px;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow: auto;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: var(--radius-sm);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--app-card-bg-alt);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-family: monospace;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 12px;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  white-space: pre-wrap;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  word-break: break-all;
}
</style>

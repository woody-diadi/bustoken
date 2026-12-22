<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <div v-if="count" class="batch-toolbar">
    <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="batch-toolbar__label">{{ label || t('common.selected', { count }) }}</span>
    <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot />
  </div>
</template>

<script setup>
/**
 * 批量操作条：展示已选条数，插槽放批量按钮。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 BatchToolbar 此阶段的边界操作
defineProps({
  count: { type: Number, default: 0 },
  label: { type: String, default: '' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.batch-toolbar {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-height: 44px;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: var(--space-sm);
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 0 var(--space-sm);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-bottom: 1px solid var(--app-border-light);
}
/* 将下列呈现约束限定到 .batch-toolbar__label，避免影响其他区域 */
.batch-toolbar__label {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-right: auto;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: var(--font-sm);
}
</style>

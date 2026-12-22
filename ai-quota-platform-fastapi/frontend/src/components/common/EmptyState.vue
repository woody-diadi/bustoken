<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <div :class="['empty-state', { compact }]" role="status">
    <!-- 提供与此操作或状态对应的图形提示 --><el-icon class="empty-state__icon"><!-- 用 Box 组织此区域的内容层级与展示边界 --><Box /></el-icon>
    <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ title || t('common.emptyTitle') }}</strong>
    <!-- 用 p 组织此区域的内容层级与展示边界；在 description 时显示 --><p v-if="description">{{ description }}</p>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 actionText 时显示；处理 click 事件 --><el-button v-if="actionText" type="primary" plain @click="$emit('action')">
      {{ actionText }}
    </el-button>
  </div>
</template>

<script setup>
/**
 * 空状态占位：标题、说明和可选操作按钮。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { Box } from '@element-plus/icons-vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 EmptyState 此阶段的边界操作
defineProps({
  title: { type: String, default: '' },
  description: { type: String, default: '' },
  actionText: { type: String, default: '' },
  compact: Boolean
})
// 通过 defineEmits 完成 EmptyState 此阶段的边界操作
defineEmits(['action'])

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.empty-state {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-height: 180px;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-direction: column;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: var(--space-sm);
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: var(--space-lg);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  text-align: center;
}
/* 将下列呈现约束限定到 .empty-state.compact，避免影响其他区域 */
.empty-state.compact { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 120px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: var(--space-md); }
/* 将下列呈现约束限定到 .empty-state__icon，避免影响其他区域 */
.empty-state__icon { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 38px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-disabled); }
/* 将下列呈现约束限定到 .empty-state strong，避免影响其他区域 */
.empty-state strong { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-primary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-md); }
/* 将下列呈现约束限定到 .empty-state p，避免影响其他区域 */
.empty-state p { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 420px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-sm); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
</style>

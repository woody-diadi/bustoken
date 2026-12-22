<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <article class="metric-card">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="metric-card__heading">
      <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ label }}</span>
      <!-- 用 span 组织此区域的内容层级与展示边界；在 change !== null 时显示 --><span v-if="change !== null" :class="['metric-card__change', changeClass]" :title="t('accountingOverview.comparison.previousPeriod')">
        <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 component 组织此区域的内容层级与展示边界 --><component :is="change >= 0 ? Top : Bottom" /></el-icon>
        {{ Math.abs(change).toFixed(1) }}%
      </span>
    </div>
    <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ value }}</strong>
    <!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ detail }}</small>
  </article>
</template>

<script setup>
/**
 * 看板指标卡：展示当前值与环比。
 * inverse 为真时下降算正向（如错误率）。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Bottom, Top } from '@element-plus/icons-vue'
// 复用 ../../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  label: { type: String, required: true },
  value: { type: String, required: true },
  current: { type: Number, default: 0 },
  previous: { type: Number, default: null },
  detail: { type: String, default: '' },
  inverse: Boolean
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 依赖 current/previous：环比百分比；previous=0 时按 0 或 100 处理
const change = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (props.previous === null || props.previous === undefined || Number.isNaN(Number(props.previous))) return null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const previous = Number(props.previous)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = Number(props.current || 0)
  // 根据当前状态选择对应的界面或交互分支。
  if (previous === 0) return current === 0 ? 0 : 100
  // 结束当前分支并向调用方传递结果或错误。
  return ((current - previous) / Math.abs(previous)) * 100
})
// 依赖 change 与 inverse：决定涨跌颜色语义
const changeClass = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (change.value === 0) return 'is-neutral'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const favorable = props.inverse ? change.value < 0 : change.value > 0
  // 结束当前分支并向调用方传递结果或错误。
  return favorable ? 'is-positive' : 'is-negative'
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.metric-card { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 15px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: var(--radius-md); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg); }
/* 将下列呈现约束限定到 .metric-card__heading，避免影响其他区域 */
.metric-card__heading { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 22px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-xs); }
/* 将下列呈现约束限定到 .metric-card span, .metric-card small，避免影响其他区域 */
.metric-card span, .metric-card small { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .metric-card strong，避免影响其他区域 */
.metric-card strong { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 0 5px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 24px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ letter-spacing: 0; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 .metric-card small，避免影响其他区域 */
.metric-card small { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 18px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-xs); }
/* 将下列呈现约束限定到 .metric-card__change，避免影响其他区域 */
.metric-card__change { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex: none; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: inline-flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 2px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-xs); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .metric-card__change.is-positive，避免影响其他区域 */
.metric-card__change.is-positive { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-color-success); }
/* 将下列呈现约束限定到 .metric-card__change.is-negative，避免影响其他区域 */
.metric-card__change.is-negative { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-color-danger); }
/* 将下列呈现约束限定到 .metric-card__change.is-neutral，避免影响其他区域 */
.metric-card__change.is-neutral { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
</style>

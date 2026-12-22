<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <section class="panel trend-panel">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="panel-heading">
      <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2>{{ title }}</h2>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="trend-controls">
        <!-- 用 el-segmented 组织此区域的内容层级与展示边界；处理 update:model-value 事件 --><el-segmented :model-value="mode" :options="modeOptions" @update:model-value="$emit('update:mode', $event)" />
        <!-- 用 el-segmented 组织此区域的内容层级与展示边界；处理 update:model-value 事件 --><el-segmented :model-value="granularity" :options="granularityOptions" @update:model-value="$emit('update:granularity', $event)" />
      </div>
    </div>
    <!-- 用 LineChart 组织此区域的内容层级与展示边界 --><LineChart :data="data" :config="{ smooth: true, areaStyle: false, compare: true, comparisonLabel }" />
  </section>
</template>

<script setup>
/**
 * 看板趋势图容器：切换 mode/granularity 后交给 LineChart 绘制。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import LineChart from '../LineChart.vue'

// 通过 defineProps 完成 TrendChart 此阶段的边界操作
defineProps({
  title: { type: String, required: true },
  data: { type: Object, required: true },
  mode: { type: String, required: true },
  modeOptions: { type: Array, required: true },
  granularity: { type: String, required: true },
  granularityOptions: { type: Array, required: true },
  comparisonLabel: { type: String, default: '' }
})
// 通过 defineEmits 完成 TrendChart 此阶段的边界操作
defineEmits(['update:mode', 'update:granularity'])
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.panel { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: var(--space-md); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg); }
/* 将下列呈现约束限定到 .panel-heading，避免影响其他区域 */
.panel-heading { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-md); }
/* 将下列呈现约束限定到 h2，避免影响其他区域 */
h2 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-md); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ letter-spacing: 0; }
/* 将下列呈现约束限定到 .trend-panel，避免影响其他区域 */
.trend-panel { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 340px; }
/* 将下列呈现约束限定到 .trend-panel :deep(.chart-wrapper)，避免影响其他区域 */
.trend-panel :deep(.chart-wrapper) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 285px; }
/* 将下列呈现约束限定到 .trend-controls，避免影响其他区域 */
.trend-controls { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-sm); }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 760px) { /* 将下列呈现约束限定到 .panel-heading, .trend-controls，避免影响其他区域 */ .panel-heading, .trend-controls { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: stretch; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-direction: column; } }
</style>

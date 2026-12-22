<template>
  <!--
    ============================================
    折线图组件 — 基于 ECharts 的折线/面积图
    ============================================
    功能：
       1. 支持多条系列数据对比
       2. 支持平滑曲线（smooth）和面积填充（areaStyle）
       3. 自动响应容器大小变化（autoresize）
       4. 数据为空时显示空状态占位
    数据格式：
       data: { dates: string[], series: [{ name: string, values: number[] }] }
    配置格式：
       config: { smooth: boolean, areaStyle: boolean, title: string }
  -->
  <div class="chart-wrapper">
    <!-- 数据为空时的占位提示 -->
    <div v-if="!hasData" class="chart-empty">
      <!-- 提供与此操作或状态对应的图形提示 --><el-icon :size="48" color="var(--app-text-disabled)"><!-- 用 TrendCharts 组织此区域的内容层级与展示边界 --><TrendCharts /></el-icon>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('dashboard.noData') }}</p>
    </div>
    <!-- ECharts 图表 -->
    <v-chart
      v-else
      :option="chartOption"
      autoresize
      class="chart-container"
    />
  </div>
</template>

<script setup>
/**
 * 折线图组件逻辑。
 *
 * 使用 vue-echarts 的 v-chart 组件渲染 ECharts 图表。
 * 采用按需导入（tree-shaking），仅注册实际使用的 ECharts 模块。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { TrendCharts } from '@element-plus/icons-vue'
// 复用 ../../stores/theme 的正式接口，避免在本模块复制其实现
import { useThemeStore } from '../../stores/theme'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 echarts/core 的正式接口，避免在本模块复制其实现
import { use } from 'echarts/core'
// 复用 echarts/renderers 的正式接口，避免在本模块复制其实现
import { CanvasRenderer } from 'echarts/renderers'
// 复用 echarts/charts 的正式接口，避免在本模块复制其实现
import { LineChart } from 'echarts/charts'
// 复用 echarts/components 的正式接口，避免在本模块复制其实现
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
} from 'echarts/components'
// 引入当前页面所需依赖，保持模块边界清晰。
import VChart from 'vue-echarts'

// 按需注册 ECharts 模块
use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// ============================================================
// Props 定义
// ============================================================
const props = defineProps({
  /** 图表数据：包含 dates（X轴标签）和 series（数据系列） */
  data: {
    type: Object,
    required: true,
  },
  /** 图表配置：smooth（平滑曲线）、areaStyle（面积填充）、title（标题） */
  config: {
    type: Object,
    default: () => ({}),
  },
})

// ============================================================
// 主题管理
// ============================================================
const themeStore = useThemeStore()

// 初始化或更新当前状态，供后续渲染和交互使用。
const themeColors = ref(getThemeColors())

// 定义 getThemeColors 的前端行为与交互边界。
function getThemeColors() {
  // 结束当前分支并向调用方传递结果或错误。
  return themeStore.isDark
    ? {
        axisLabel: '#cfd3dc',
        gridLine: '#2d2d2d',
        title: '#e5eaf3',
        legend: '#cfd3dc',
      }
    : {
        axisLabel: '#909399',
        gridLine: '#e4e7ed',
        title: '#303133',
        legend: '#606266',
      }
}

/** 处理 updateChartTheme 相关的页面状态与交互。 */
function updateChartTheme() {
  // 同步 themeColors.value 的阶段状态，使后续读取反映本次处理结果
  themeColors.value = getThemeColors()
}

/** 处理 escapeHtml 相关的页面状态与交互。 */
function escapeHtml(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[char])
}

/** 处理 comparisonTooltip 相关的页面状态与交互。 */
function comparisonTooltip(params) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const rows = Array.isArray(params) ? params : [params]
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const lines = rows.map((item) => `${item.marker}${escapeHtml(item.seriesName)}: <strong>${escapeHtml(item.value)}</strong>`)
  // 根据当前状态选择对应的界面或交互分支。
  if (rows.length > 1) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const current = Number(rows[0].value || 0)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const previous = Number(rows[1].value || 0)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const change = previous === 0 ? (current === 0 ? 0 : 100) : ((current - previous) / Math.abs(previous)) * 100
    // 经 lines.push 累积本轮成员，让后续处理使用完整列表
    lines.push(`${escapeHtml(props.config.comparisonLabel || 'Change')}: <strong>${change >= 0 ? '+' : ''}${change.toFixed(1)}%</strong>`)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return `<strong>${escapeHtml(rows[0]?.axisValueLabel || '')}</strong><br>${lines.join('<br>')}`
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => themeStore.isDark, () => {
  // 通过 updateChartTheme 完成 LineChart 此阶段的边界操作
  updateChartTheme()
})

// ============================================================
// 计算属性
// ============================================================

/** 判断是否有有效数据 */
const hasData = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const dates = props.data.dates || []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const series = props.data.series || []
  // 结束当前分支并向调用方传递结果或错误。
  return dates.length > 0 && series.length > 0 && series.some((s) => (s.values || []).length > 0)
})

/** ECharts 配置项 */
const chartOption = computed(() => ({
  title: props.config.title
    ? { text: props.config.title, left: 'center', textStyle: { fontSize: 14, color: themeColors.value.title } }
    : undefined,
  tooltip: {
    trigger: 'axis',
    formatter: props.config.compare ? comparisonTooltip : undefined,
  },
  legend:
    (props.data.series || []).length > 1
      ? { bottom: 0, textStyle: { color: themeColors.value.legend } }
      : undefined,
  grid: {
    left: '3%',
    right: '4%',
    bottom: (props.data.series || []).length > 1 ? '10%' : '3%',
    containLabel: true,
  },
  xAxis: {
    type: 'category',
    data: props.data.dates || [],
    axisLine: { lineStyle: { color: themeColors.value.gridLine } },
    axisLabel: { color: themeColors.value.axisLabel },
  },
  yAxis: {
    type: 'value',
    axisLine: { show: false },
    axisTick: { show: false },
    splitLine: { lineStyle: { color: themeColors.value.gridLine, type: 'dashed' } },
    axisLabel: { color: themeColors.value.axisLabel },
  },
  series: (props.data.series || []).map((s) => ({
    name: s.name,
    type: 'line',
    data: s.values || [],
    smooth: props.config.smooth !== false,
    areaStyle: props.config.areaStyle ? {} : undefined,
    itemStyle: { color: s.color },
    lineStyle: { type: s.dashed ? 'dashed' : 'solid', opacity: s.dashed ? 0.72 : 1 },
  })),
}))
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.chart-wrapper { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 200px; }
/* 将下列呈现约束限定到 .chart-container，避免影响其他区域 */
.chart-container { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 100%; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 200px; }
/* 将下列呈现约束限定到 .chart-empty，避免影响其他区域 */
.chart-empty {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-direction: column;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: center;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-height: 200px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-disabled);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 14px;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 8px;
}
</style>

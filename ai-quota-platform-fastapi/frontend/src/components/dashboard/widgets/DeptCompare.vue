<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <section class="panel comparison-panel">
    <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2>{{ title }}</h2>
    <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl>
      <!-- 用 div 组织此区域的内容层级与展示边界；按 item in items 重复渲染 --><div v-for="item in items" :key="item.label">
        <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ item.label }}</dt>
        <!-- 用 dd 组织此区域的内容层级与展示边界 --><dd :class="item.class">{{ item.value }}</dd>
      </div>
    </dl>
  </section>
</template>

<script setup>
/**
 * 看板部门对比条：按 items 展示各部门用量占比。
 */
defineProps({ title: { type: String, required: true }, items: { type: Array, required: true } })
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.panel { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: var(--space-md); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg); }
/* 将下列呈现约束限定到 h2，避免影响其他区域 */
h2 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-md); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ letter-spacing: 0; }
/* 将下列呈现约束限定到 dl，避免影响其他区域 */
dl { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 14px 0 0; }
/* 将下列呈现约束限定到 dl div，避免影响其他区域 */
dl div { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-sm); /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 13px 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-bottom: 1px solid var(--app-border-color); }
/* 将下列呈现约束限定到 dt，避免影响其他区域 */
dt { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 dd，避免影响其他区域 */
dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 650; }
/* 将下列呈现约束限定到 dd.warning，避免影响其他区域 */
dd.warning { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-color-warning); }
</style>

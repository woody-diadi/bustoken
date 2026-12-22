<!-- 表格工具条：左右插槽放筛选摘要与操作按钮，无脚本。 -->
<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <div class="table-toolbar"><!-- 用 slot 组织此区域的内容层级与展示边界 --><slot /></div>
</template>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.table-toolbar {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-height: 36px;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: space-between;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 12px;
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 12px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-secondary);
}
</style>

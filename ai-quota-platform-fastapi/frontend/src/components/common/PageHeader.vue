<template>
  <!--
    全站统一页面骨架头部（阶段二·视觉美化）：
    - 标题：--font-xl / 600
    - 副标题：次要灰（支持 subtitle 属性或 #subtitle 插槽放富文本）
    - 右侧操作按钮组：#actions 插槽
    替换各页原本各写各的 .page-heading / .page-title 标题行。
  -->
  <header class="app-page-header">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="app-page-header-text">
      <!-- 用 h1 组织此区域的内容层级与展示边界 --><h1 class="app-page-header-title">{{ title }}</h1>
      <!-- 用 p 组织此区域的内容层级与展示边界；在 subtitle 时显示 --><p v-if="subtitle" class="app-page-header-subtitle">{{ subtitle }}</p>
      <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot name="subtitle" />
    </div>
    <!-- 用 div 组织此区域的内容层级与展示边界；在 $slots.actions 时显示 --><div v-if="$slots.actions" class="app-page-header-actions">
      <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot name="actions" />
    </div>
  </header>
</template>

<script setup>
/**
 * 页头：标题 + 副标题，右侧插槽放主操作。
 */
defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' }
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.app-page-header {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: space-between;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: var(--space-md);
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-wrap: wrap;
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: var(--space-md);
}
/* 将下列呈现约束限定到 .app-page-header-title，避免影响其他区域 */
.app-page-header-title {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin: 0;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: var(--font-xl);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-weight: 600;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  letter-spacing: 0;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-primary);
}
/* 将下列呈现约束限定到 .app-page-header-subtitle，避免影响其他区域 */
.app-page-header-subtitle {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin: 5px 0 0;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: var(--font-md);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-secondary);
}
/* 将下列呈现约束限定到 .app-page-header-actions，避免影响其他区域 */
.app-page-header-actions {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 10px;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-wrap: wrap;
}
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 680px) {
  /* 将下列呈现约束限定到 .app-page-header，避免影响其他区域 */
  .app-page-header {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    align-items: flex-start;
  }
}
</style>

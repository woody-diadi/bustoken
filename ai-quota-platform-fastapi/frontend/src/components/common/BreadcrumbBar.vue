<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <nav class="breadcrumb-bar" :aria-label="t('common.breadcrumb')">
    <!-- 用 el-breadcrumb 组织此区域的内容层级与展示边界 --><el-breadcrumb separator="/">
      <!-- 用 el-breadcrumb-item 组织此区域的内容层级与展示边界 --><el-breadcrumb-item :to="{ path: '/dashboard' }">{{ t('common.home') }}</el-breadcrumb-item>
      <!-- 用 el-breadcrumb-item 组织此区域的内容层级与展示边界；按 (item, index) in items 重复渲染 --><el-breadcrumb-item v-for="(item, index) in items" :key="`${item.label}-${index}`" :to="item.to">
        {{ item.label }}
      </el-breadcrumb-item>
    </el-breadcrumb>
  </nav>
</template>

<script setup>
/**
 * 面包屑：按 items 渲染，支持 i18n key 或纯文本。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 BreadcrumbBar 此阶段的边界操作
defineProps({ items: { type: Array, required: true } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.breadcrumb-bar { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 768px) {
  /* 将下列呈现约束限定到 .breadcrumb-bar :deep(.el-breadcrumb__item:not(:first-child):not(:last-child))，避免影响其他区域 */
  .breadcrumb-bar :deep(.el-breadcrumb__item:not(:first-child):not(:last-child)) { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: none; }
  /* 将下列呈现约束限定到 .breadcrumb-bar :deep(.el-breadcrumb__item:last-child .el-breadcrumb__separator)，避免影响其他区域 */
  .breadcrumb-bar :deep(.el-breadcrumb__item:last-child .el-breadcrumb__separator) { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: inline; }
}
</style>

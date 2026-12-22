<template>
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="page-skeleton" aria-busy="true" :aria-label="t('common.loading')">
    <!-- 用 el-skeleton 组织此区域的内容层级与展示边界 --><el-skeleton animated>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #template>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <div class="page-skeleton__header">
          <!-- 用 el-skeleton-item 组织此区域的内容层级与展示边界 --><el-skeleton-item variant="h1" class="page-skeleton__title" />
          <!-- 用 el-skeleton-item 组织此区域的内容层级与展示边界 --><el-skeleton-item variant="button" class="page-skeleton__button" />
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="page-skeleton__metrics">
          <!-- 用 el-skeleton-item 组织此区域的内容层级与展示边界；按 item in cards 重复渲染 --><el-skeleton-item v-for="item in cards" :key="item" variant="rect" class="page-skeleton__card" />
        </div>
        <!-- 用 el-skeleton-item 组织此区域的内容层级与展示边界 --><el-skeleton-item variant="rect" class="page-skeleton__content" />
      </template>
    </el-skeleton>
  </div>
</template>

<script setup>
/**
 * 页骨架：首屏加载时占位卡片数量由 cards 控制。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 PageSkeleton 此阶段的边界操作
defineProps({ cards: { type: Number, default: 4 } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.page-skeleton { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-md); }
/* 将下列呈现约束限定到 .page-skeleton__header，避免影响其他区域 */
.page-skeleton__header { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-md); }
/* 将下列呈现约束限定到 .page-skeleton__title，避免影响其他区域 */
.page-skeleton__title { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 240px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 30px; }
/* 将下列呈现约束限定到 .page-skeleton__button，避免影响其他区域 */
.page-skeleton__button { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 96px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 32px; }
/* 将下列呈现约束限定到 .page-skeleton__metrics，避免影响其他区域 */
.page-skeleton__metrics { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(4, 1fr); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-md); /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: var(--space-lg); }
/* 将下列呈现约束限定到 .page-skeleton__card，避免影响其他区域 */
.page-skeleton__card { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 104px; }
/* 将下列呈现约束限定到 .page-skeleton__content，避免影响其他区域 */
.page-skeleton__content { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 340px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: var(--space-md); }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 760px) { /* 将下列呈现约束限定到 .page-skeleton__metrics，避免影响其他区域 */ .page-skeleton__metrics { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr 1fr; } }
</style>

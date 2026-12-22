<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-config-provider :locale="elementPlusLocale">
    <!-- 在当前路由出口挂载对应页面，由路由统一管理切换 --><router-view />
  </el-config-provider>
</template>

<script setup>
/**
 * 根组件：注入 Element Plus 语言包，并在启动时套用品牌主题。
 * 依赖 useThemeStore / useBrandingStore；子页面由 router-view 渲染。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 element-plus/dist/locale/zh-cn.mjs 的正式接口，避免在本模块复制其实现
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
// 复用 element-plus/dist/locale/en.mjs 的正式接口，避免在本模块复制其实现
import en from 'element-plus/dist/locale/en.mjs'
// 复用 ./stores/theme 的正式接口，避免在本模块复制其实现
import { useThemeStore } from './stores/theme'
// 复用 ./stores/branding 的正式接口，避免在本模块复制其实现
import { useBrandingStore } from './stores/branding'

// 初始化或更新当前状态，供后续渲染和交互使用。
const themeStore = useThemeStore()
// 通过 useBrandingStore().applyBrand 完成 App 此阶段的边界操作
useBrandingStore().applyBrand()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { locale } = useI18n()

// 依赖 locale：同步 Element Plus 组件库语言
const elementPlusLocale = computed(() => locale.value === 'en' ? en : zhCn)
</script>

<style>
/* 将下列呈现约束限定到 *，避免影响其他区域 */

* {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin: 0;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 0;
  /* 固定此区域的 box-sizing 呈现规则，保持组件样式契约一致 */
  box-sizing: border-box;
}

/* 将下列呈现约束限定到 html, body, #app，避免影响其他区域 */

html, body, #app {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  height: 100%;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
  /* 中文优先字体栈；tnum 让数字等宽（金额/数量列对齐） */
  font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-feature-settings: "tnum";
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background-color: var(--app-content-bg, #f0f2f5);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-primary, #303133);
}

/*
 * 主题切换过渡：仅在切换瞬间由 theme store 给 <html> 挂上
 * theme-animating class（320ms 后移除），平时根元素不挂任何
 * 过渡，避免鼠标移动触发的 hover 背景色也走 0.3s 过渡造成整页闪现。
 */
html.theme-animating,
html.theme-animating *,
html.theme-animating *::before,
html.theme-animating *::after {
  /* 限定状态变化的视觉时序，保持交互反馈连贯 */
  transition: background-color 0.3s, color 0.3s, border-color 0.3s !important;
}

/* 将下列呈现约束限定到 #app .el-table, #app .el-card, #app .el-form, #app .el-pagination, #app .el-tag, #…，避免影响其他区域 */

#app .el-table,
#app .el-card,
#app .el-form,
#app .el-pagination,
#app .el-tag,
#app .el-descriptions,
#app .el-statistic,
#app .el-progress,
#app .el-menu,
#app .el-menu-item,
#app .el-sub-menu,
#app .el-breadcrumb,
#app .el-dropdown,
#app .el-dropdown-menu,
#app .el-dropdown-item,
#app .user-info,
#app .username,
#app .sidebar-title,
#app .collapse-btn,
#app .el-breadcrumb__item,
#app .el-breadcrumb__inner {
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  cursor: default;
}

/* 将下列呈现约束限定到 #app .el-table td, #app .el-table th, #app .el-form-item__label, #app .el-card__he…，避免影响其他区域 */

#app .el-table td,
#app .el-table th,
#app .el-form-item__label,
#app .el-card__header,
#app .el-descriptions-item__label,
#app .el-descriptions-item__content,
#app .el-menu-item,
#app .el-sub-menu__title,
#app .el-breadcrumb__inner,
#app .el-dropdown-item {
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  cursor: default;
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  user-select: text;
}

/* 将下列呈现约束限定到 #app .el-input__inner, #app .el-textarea__inner, #app .el-select .el-input__inner,…，避免影响其他区域 */

#app .el-input__inner,
#app .el-textarea__inner,
#app .el-select .el-input__inner,
#app a,
#app .el-link {
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  cursor: text;
}

/* 将下列呈现约束限定到 #app .el-button, #app .el-tag, #app .el-switch, #app .el-checkbox, #app .el-radio，避免影响其他区域 */

#app .el-button,
#app .el-tag,
#app .el-switch,
#app .el-checkbox,
#app .el-radio {
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  cursor: pointer;
}

/* 将下列呈现约束限定到 #app .el-menu-item:hover, #app .el-sub-menu__title:hover，避免影响其他区域 */

#app .el-menu-item:hover,
#app .el-sub-menu__title:hover {
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  cursor: pointer;
}
</style>

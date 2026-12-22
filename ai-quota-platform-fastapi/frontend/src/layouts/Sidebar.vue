<template>
  <!-- 用 el-aside 组织此区域的内容层级与展示边界 --><el-aside :width="isCollapse ? '64px' : '220px'" class="sidebar">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="sidebar-header">
      <!-- 用 img 组织此区域的内容层级与展示边界；在 brand.logo_url 时显示 --><img v-if="brand.logo_url" :src="brand.logo_url" :alt="brand.display_name" :class="['sidebar-logo', { collapsed: isCollapse }]" />
      <!-- 提供与此操作或状态对应的图形提示；在 isCollapse 时显示 --><el-icon v-else-if="isCollapse" :size="28" color="var(--app-sidebar-active)"><!-- 用 Cpu 组织此区域的内容层级与展示边界 --><Cpu /></el-icon>
      <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else class="sidebar-title">{{ brand.display_name }}</span>
      <!-- 提示和无障碍名称均使用当前语言，折叠状态改变时同步切换。 -->
      <el-button
        class="collapse-btn"
        :icon="isCollapse ? Expand : Fold"
        text
        circle
        :title="t(isCollapse ? 'shell.expandNavigation' : 'shell.collapseNavigation')"
        :aria-label="t(isCollapse ? 'shell.expandNavigation' : 'shell.collapseNavigation')"
        @click="$emit('toggleCollapse')"
      />
    </div>

    <!-- 用 el-menu 组织此区域的内容层级与展示边界；处理 select 事件 --><el-menu
      :default-active="activeMenu"
      :collapse="isCollapse"
      :collapse-transition="false"
      :style="{
        backgroundColor: 'var(--app-sidebar-bg)',
        color: 'var(--app-sidebar-text)',
        borderColor: 'var(--app-sidebar-border)'
      }"
      text-color="var(--app-sidebar-text)"
      active-text-color="var(--app-sidebar-active)"
      @select="handleSelect"
    >
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；按 group in visibleGroups 重复渲染 --><template v-for="group in visibleGroups" :key="group.key">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div :class="['menu-group-title', { collapsed: isCollapse }]">{{ isCollapse ? '' : t(group.label) }}</div>
        <!-- 用 el-menu-item 组织此区域的内容层级与展示边界；按 item in group.items 重复渲染 --><el-menu-item v-for="item in group.items" :key="item.path" :index="item.path">
          <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 component 组织此区域的内容层级与展示边界 --><component :is="item.icon" /></el-icon>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #title>{{ t(item.label) }}</template>
        </el-menu-item>
      </template>
    </el-menu>
  </el-aside>
</template>

<script setup>
/**
 * 管理端侧栏：按 navigationGroups + 当前用户权限过滤菜单。
 * 依赖 useAuthStore / useBrandingStore / router/navigation。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute } from 'vue-router'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import {
  Bell,
  Coin,
  Connection,
  Cpu,
  DataAnalysis,
  Expand,
  Fold,
  Key,
  List,
  OfficeBuilding,
  Odometer,
  Tools,
  User
} from '@element-plus/icons-vue'
// 引入当前页面所需依赖，保持模块边界清晰。
import { useAuthStore } from '../stores/auth'
// 复用 ../stores/branding 的正式接口，避免在本模块复制其实现
import { useBrandingStore } from '../stores/branding'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'
// 复用 ../router/navigation 的正式接口，避免在本模块复制其实现
import {
  navigationCluster,
  visibleNavigationGroups
} from '../router/navigation'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ isCollapse: Boolean, handleMenuSelect: Function })
// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['select', 'toggleCollapse'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const route = useRoute()
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const branding = useBrandingStore()
// 依赖生效品牌：侧栏顶部展示企业/平台名称
const brand = computed(() => branding.effectiveBrand)
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const iconMap = {
  Bell,
  Coin,
  Connection,
  Cpu,
  DataAnalysis,
  Key,
  List,
  OfficeBuilding,
  Odometer,
  Tools,
  User
}

// 依赖当前路由：高亮对应菜单
const visibleGroups = computed(() => visibleNavigationGroups(auth.user).map(group => ({ ...group, items: group.items.map(item => ({ ...item, icon: iconMap[item.icon] || Key })) })))
// 从响应式依赖派生 activeMenu，避免维护另一份可漂移状态
const activeMenu = computed(() => {
  // 经 navigationCluster 准备 cluster，供后续状态判断或输出复用
  const cluster = navigationCluster(route.name)
  // 将 cluster、visibleGroups、value、flatMap、group 交还调用方，结束本次处理路径
  return cluster ? visibleGroups.value.flatMap(group => group.items).find(item => item.cluster === cluster.key)?.path || route.path : route.path
})

/** 处理 handleSelect 相关的页面状态与交互。 */
function handleSelect(index) {
  // 根据当前状态选择对应的界面或交互分支。
  if (props.handleMenuSelect) props.handleMenuSelect(index)
  // 执行外部调用或状态同步，并保持失败反馈可见。
  emit('select', index)
}
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.sidebar {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background-color: var(--app-sidebar-bg);
  /* 限定状态变化的视觉时序，保持交互反馈连贯 */
  transition: width 0.3s;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow-y: auto;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow-x: hidden;
}
/* 将下列呈现约束限定到 .sidebar-header，避免影响其他区域 */
.sidebar-header {
  /* 固定此元素的定位或层叠关系，使其与所属容器协调 */
  position: sticky;
  /* 固定此元素的定位或层叠关系，使其与所属容器协调 */
  top: 0;
  /* 固定此元素的定位或层叠关系，使其与所属容器协调 */
  z-index: 10;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  height: 60px;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 8px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-bottom: 1px solid var(--app-sidebar-border);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background-color: var(--app-sidebar-bg);
}
/* 将下列呈现约束限定到 .sidebar-title，避免影响其他区域 */
.sidebar-title { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-sidebar-text); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 16px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 700; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: nowrap; }
/* 将下列呈现约束限定到 .sidebar-logo，避免影响其他区域 */
.sidebar-logo { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 150px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-height: 38px; /* 固定此区域的 object-fit 呈现规则，保持组件样式契约一致 */ object-fit: contain; }
/* 将下列呈现约束限定到 .sidebar-logo.collapsed，避免影响其他区域 */
.sidebar-logo.collapsed { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 32px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 32px; }
/* 将下列呈现约束限定到 .collapse-btn，避免影响其他区域 */
.collapse-btn { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-sidebar-text); }
/* 将下列呈现约束限定到 .collapse-btn:hover，避免影响其他区域 */
.collapse-btn:hover { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-sidebar-active); }
/* 将下列呈现约束限定到 .sidebar :deep(.el-menu-item)，避免影响其他区域 */
.sidebar :deep(.el-menu-item) { /* 限定状态变化的视觉时序，保持交互反馈连贯 */ transition: background-color 0.15s; }
/* 将下列呈现约束限定到 .sidebar :deep(.el-menu-item:hover), .sidebar :deep(.el-menu-item.is-active)，避免影响其他区域 */
.sidebar :deep(.el-menu-item:hover), .sidebar :deep(.el-menu-item.is-active) { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background-color: var(--app-sidebar-hover, #f5f7fa); }
/* 将下列呈现约束限定到 .menu-group-title，避免影响其他区域 */
.menu-group-title { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 18px 20px 7px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-disabled); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-xs); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1; }
/* 将下列呈现约束限定到 .menu-group-title.collapsed，避免影响其他区域 */
.menu-group-title.collapsed { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 1px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 12px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-sidebar-border); }
</style>

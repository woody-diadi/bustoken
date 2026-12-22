<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <div class="filter-actions">
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="searchIcon" :loading="loading" :disabled="disabled" @click="$emit('search')">
      {{ searchLabel || t('common.search') }}
    </el-button>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="$emit('reset')">{{ resetLabel || t('common.reset') }}</el-button>
    <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot />
  </div>
</template>

<script setup>
/**
 * 筛选区操作按钮：查询 / 重置，向父组件抛 search/reset。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 FilterActions 此阶段的边界操作
defineProps({
  searchLabel: { type: String, default: '' },
  resetLabel: { type: String, default: '' },
  searchIcon: { type: [Object, Function], default: null },
  loading: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false }
})

// 通过 defineEmits 完成 FilterActions 此阶段的边界操作
defineEmits(['search', 'reset'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.filter-actions { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: nowrap; }
/* 将下列呈现约束限定到 .filter-actions :deep(.el-button + .el-button)，避免影响其他区域 */
.filter-actions :deep(.el-button + .el-button) { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 0; }
</style>

<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-tag :type="active ? activeType : inactiveType" :size="size">
    {{ active ? (activeText || t('common.enable')) : (inactiveText || t('common.disable')) }}
  </el-tag>
</template>

<script setup>
/**
 * 布尔状态标签：active 决定颜色与启用/停用文案。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 BooleanStatusTag 此阶段的边界操作
defineProps({
  active: { type: Boolean, default: false },
  activeText: { type: String, default: '' },
  inactiveText: { type: String, default: '' },
  activeType: { type: String, default: 'success' },
  inactiveType: { type: String, default: 'danger' },
  size: { type: String, default: 'small' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

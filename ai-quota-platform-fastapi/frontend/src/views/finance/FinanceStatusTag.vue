<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-tag size="small" :type="tagType">{{ status || '-' }}</el-tag>
</template>

<script setup>
/**
 * 财务/版本状态标签：draft/published/closed 等映射 el-tag type。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ status: { type: String, default: '' } })
// 依赖 status：财务对象生命周期对应的标签色
const tagType = computed(() => ({
  active: 'success',
  published: 'success',
  closed: 'info',
  retired: 'info',
  disabled: 'info',
  draft: 'warning',
  ready: 'warning',
  closing: 'warning',
  failed: 'danger'
})[props.status] || 'info')
</script>

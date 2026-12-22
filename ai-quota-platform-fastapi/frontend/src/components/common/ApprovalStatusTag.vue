<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-tag :type="approvalStatusType(status)" :size="size">
    <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot>{{ approvalStatusLabel(t, status) }}</slot>
  </el-tag>
</template>

<script setup>
/**
 * 审批状态标签：pending/approved/rejected/cancelled 映射颜色与 i18n 文案。
 * 依赖 utils/approvalDisplay。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/approvalDisplay 的正式接口，避免在本模块复制其实现
import { approvalStatusLabel, approvalStatusType } from '../../utils/approvalDisplay'

// 通过 defineProps 完成 ApprovalStatusTag 此阶段的边界操作
defineProps({
  status: { type: String, default: '' },
  size: { type: String, default: 'default' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

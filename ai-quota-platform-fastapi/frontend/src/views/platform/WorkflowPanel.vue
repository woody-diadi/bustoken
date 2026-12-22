<template>
  <!--
    ============================================
    审批工作流详情面板组件（弹出对话框）
    ============================================
    功能：
       1. 展示审批申请的完整信息（标题、申请人、状态、步骤等）
       2. 使用时间线组件展示审批流转记录（通过/驳回/退回/转交）
       3. 支持查看业务详情 JSON
    使用者：ApprovalManagement.vue（审批工作流页面）
  -->
  <el-dialog
    :model-value="workflowVisible"
    :title="t('approvals.detail')"
    width="600px"
    @update:model-value="$emit('update:workflowVisible', $event)"
  >
    <!-- 审批申请基本信息描述列表 -->
    <el-descriptions :column="1" border v-if="approvalRequest">
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.title')">{{ approvalRequest.title }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.applicant')">{{ approvalRequest.applicant_name }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.businessType')">{{ approvalBusinessTypeLabel(t, approvalRequest.biz_type) }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.status')">
        <!-- 用 ApprovalStatusTag 组织此区域的内容层级与展示边界 --><ApprovalStatusTag :status="approvalRequest.status" />
      </el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.currentStep')">{{ t('approvals.step', { number: approvalRequest.current_step }) }}</el-descriptions-item>
      <!-- 业务详情：JSON 格式展示，如果没有则为 "-" -->
      <el-descriptions-item :label="t('approvals.description')">{{ approvalRequest.description || '—' }}</el-descriptions-item>
      <el-descriptions-item v-if="approvalRequest.funding_status" :label="t('approvals.departmentFunding')">
        {{ t(`approvals.funding.${approvalRequest.funding_status}`) }}
      </el-descriptions-item>
      <el-descriptions-item :label="t('approvals.businessDetail')">{{ formatJson(approvalRequest.biz_detail) }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.createdAt')"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="approvalRequest.created_at" /></el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('approvals.completedAt')"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="approvalRequest.completed_at" /></el-descriptions-item>
    </el-descriptions>
    <!-- 审批记录标题 -->
    <h4 class="section-title">{{ t('approvals.records') }}</h4>
    <!-- 审批记录时间线：按时间倒序展示每一步的审批操作 -->
    <el-timeline>
      <!-- 用 el-timeline-item 组织此区域的内容层级与展示边界；按 r in (approvalRequest?.records || []) 重复渲染 --><el-timeline-item
        v-for="r in (approvalRequest?.records || [])"
        :key="r.id"
        :timestamp="formatDateTime(r.created_at)"
        :type="r.action==='approved'?'success':r.action==='rejected'?'danger':'info'"
      >
        <!-- 显示审批人、操作类型和意见 -->
        {{ r.approver_name }} - {{ t(`approvals.actions.${r.action}`) }}{{ r.comment ? ': ' + r.comment : '' }}
      </el-timeline-item>
    </el-timeline>
  </el-dialog>
</template>

<script setup>
/**
 * 审批工作流详情面板组件逻辑。
 *
 * 为什么使用 :model-value + @update:model-value 语法？
 * 这是 Element Plus 推荐的自定义组件 v-model 实现方式，
 * 父组件可以用 v-model:workflowVisible 双向绑定。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import ApprovalStatusTag from '../../components/common/ApprovalStatusTag.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/approvalDisplay 的正式接口，避免在本模块复制其实现
import { approvalBusinessTypeLabel } from '../../utils/approvalDisplay'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { formatJson } from '../../utils/display'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// ============================================================
// Props 定义
// ============================================================
defineProps({
  workflowVisible: Boolean,                // 对话框显示/隐藏状态
  approvalRequest: { type: Object, default: null }  // 审批申请详细数据
})

// ============================================================
// Emits 定义
// ============================================================
defineEmits(['update:workflowVisible', 'refresh'])

</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.section-title { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 16px 0 8px; }
</style>

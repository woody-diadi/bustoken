<template>
  <!-- One pending operation remains visible in both the page and its money dialogs. -->
  <el-alert v-if="mutation.pending || mutation.recoveryError" class="quota-recovery" type="warning" :closable="false" show-icon :title="t('common.quotaMutation.title')">
    <!-- 用 p 组织此区域的内容层级与展示边界；在 mutation.pending 时显示 --><p v-if="mutation.pending">{{ t('common.quotaMutation.summary', { action: t(`common.quotaMutation.actions.${mutation.pending.action}`), enterprise: mutation.pending.enterpriseId, amount: mutation.pending.body.amount_quota_eq ?? mutation.pending.body.allocated_quota_eq }) }} {{ mutation.pending.summary }} {{ mutation.pending.body.direction ? t('common.quotaMutation.directions.' + mutation.pending.body.direction) : '' }}</p>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t(mutation.recoveryError ? 'common.quotaMutation.storageError' : 'common.quotaMutation.pendingNotice') }}</p>
    <!-- Retrying always uses the displayed saved operation, irrespective of edits beneath this notice. -->
    <el-button v-if="mutation.pending" type="primary" :loading="mutation.busy" @click="retry">{{ t('common.quotaMutation.retry') }}</el-button>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="mutation.busy" @click="acknowledge">{{ t('common.quotaMutation.acknowledge') }}</el-button>
  </el-alert>
</template>

<script setup>
// Share state with both money pages; confirmation is a business decision after checking the ledger.
import { ElMessageBox } from 'element-plus'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/quotaMutation.js 的正式接口，避免在本模块复制其实现
import { useQuotaMutationStore } from '../../stores/quotaMutation.js'

// The page owns dialog closing and read-only refresh only after the server confirms completion.
const emit = defineEmits(['completed'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 经 useQuotaMutationStore 准备 mutation，供后续状态判断或输出复用
const mutation = useQuotaMutationStore()

/** Replay the saved operation once and report only a confirmed success to the current page. */
async function retry() {
  // 经 mutation.retry 准备 completed，供后续状态判断或输出复用
  const completed = await mutation.retry()
  // 根据 completed 区分处理路径，只推进当前适用的逻辑
  if (completed) emit('completed', completed)
}

/** Require deliberate reconciliation before allowing a genuinely new money operation. */
async function acknowledge() {
  // Capture identity/key before the asynchronous confirmation, then reject a stale confirmation.
  const token = mutation.recoveryToken
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('common.quotaMutation.confirmClear'), t('common.quotaMutation.acknowledge'), {
      type: 'warning', confirmButtonText: t('common.quotaMutation.verified'), cancelButtonText: t('common.cancel')
    })
    // 通过 mutation.acknowledge 完成 QuotaMutationRecovery 此阶段的边界操作
    mutation.acknowledge(token)
  } catch { /* Dismissing confirmation retains the saved operation. */ }
}
</script>

<style scoped>
/* Keep recovery actions readable without changing the surrounding money form layout. */
.quota-recovery { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .quota-recovery p，避免影响其他区域 */
.quota-recovery p { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 6px 0 10px; }
</style>

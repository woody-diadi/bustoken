<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t(receipt ? 'workspace.receipt' : 'workspace.previewTitle') }}</strong></template>
    <!-- 用 p 组织此区域的内容层级与展示边界；在 receipt 时显示 --><p v-if="receipt">{{ t('workspace.operation') }}: {{ receipt.id }}</p>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('workspace.previewHelp')" type="warning" :closable="false" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="result.shared_models">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="model_name" :label="t('workspace.sharedMapping')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.status')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ label(row.action) }}</template></el-table-column>
    </el-table>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="result.accounts">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.account')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.account_id == null ? t('workspace.providerDefault') : row.account_label }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.models')" min-width="220"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 div 组织此区域的内容层级与展示边界；按 model in row.models 重复渲染 --><div v-for="model in row.models" :key="model.model_name">{{ model.model_name }} · {{ label(model.action) }}</div></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.prices')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ label(row.price_action) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.status')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.status === 'failed' ? 'danger' : 'success'">{{ label(row.status) }}</el-tag><!-- 用 div 组织此区域的内容层级与展示边界；在 row.error_code 时显示 --><div v-if="row.error_code">{{ t('errors.' + row.error_code) }}</div></template></el-table-column>
    </el-table>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 receipt && result.accounts.some(row => row.stat… 时显示；处理 click 事件 --><el-button v-if="receipt && result.accounts.some(row => row.status === 'failed' && row.account_id != null)" :disabled="disabled" class="retry" @click="$emit('retry')">{{ t('workspace.retryFailed') }}</el-button>
  </el-card>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'
// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ preview: Object, receipt: Object, state: { type: Object, required: true }, disabled: Boolean })
// 通过 defineEmits 完成 WorkspaceResult 此阶段的边界操作
defineEmits(['retry'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const result = computed(() => props.receipt?.result || props.preview)
/** Translate stable execution outcomes. */
const label = value => t('workspace.outcomes.' + value)
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.el-table{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0}/* 将下列呈现约束限定到 .retry，避免影响其他区域 */.retry{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:12px}
</style>

<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" :header="t('contentSafety.statistics.providers')">
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.statistics.providerNote') }}</p>
    <!-- 用 p 组织此区域的内容层级与展示边界；在 unattributedFailures.cloud || unattributedFailu… 时显示 --><p v-if="unattributedFailures.cloud || unattributedFailures.local_llm" role="status">
      {{ t('contentSafety.statistics.unattributedFailures', {
        cloud: unattributedFailures.cloud, local: unattributedFailures.local_llm,
      }) }}
    </p>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="providers" size="small">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.statistics.providerSource')">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(`contentSafety.sources.${row.source || 'unknown'}`) }}</template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.provider')">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row) }}</template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="requests" :label="t('contentSafety.statistics.providerRequests')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="failures" :label="t('contentSafety.statistics.providerFailures')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.statistics.providerLatency')">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.avg_latency_ms == null ? t('contentSafety.statistics.unknownLatency') : `${row.avg_latency_ms} ms` }}</template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.statistics.failureRate')">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ (row.failure_rate * 100).toFixed(2) }}%</template>
      </el-table-column>
    </el-table>
  </el-card>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from 'vue-i18n'

// 通过 defineProps 完成 ContentSafetyProviderStatistics 此阶段的边界操作
defineProps({
  providers: { type: Array, default: () => [] },
  unattributedFailures: { type: Object, default: () => ({ cloud: 0, local_llm: 0 }) },
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

/** 用持久化身份区分云服务与本地资源池模型，名称缺失时不借用事件上的服务名。 */
function providerName(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (row.source === 'local_llm') {
    // 结束当前分支并向调用方传递结果或错误。
    return t('contentSafety.statistics.localProvider', { pool: row.account_pool_id, model: row.provider_model_id })
  }
  // 结束当前分支并向调用方传递结果或错误。
  return t('contentSafety.statistics.cloudProvider', { name: row.provider || t('contentSafety.sources.cloud'), id: row.provider_id })
}
</script>

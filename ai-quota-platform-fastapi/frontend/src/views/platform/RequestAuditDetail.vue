<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="request-audit-detail">
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.requestAudit.entry')">{{ value.entry.id }}</el-descriptions-item>
      <!-- 与客户端报错中的 trace_id 对应，便于从请求记录核对实际响应。 -->
      <el-descriptions-item label="Trace ID">{{ value.entry.trace_id || '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.requestAudit.request')">{{ value.entry.request_id || '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.requestAudit.validation')">{{ value.entry.validation_request_id || '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.requestAudit.replay')">{{ value.entry.replayed ? t('common.yes') : t('common.no') }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.requestAudit.gateway')">{{ value.gateway_request?.status || t('contentSafety.requestAudit.noGateway') }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.requestAudit.status')">{{ t(`contentSafety.requestAudit.${value.entry.status}`) }} / HTTP {{ value.entry.http_status || '—' }}</el-descriptions-item>
    </el-descriptions>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert class="request-audit-detail__recording" :closable="false" :type="value.final_recording === 'recorded' ? 'info' : 'warning'" show-icon
      :title="t(`contentSafety.requestAudit.recording.finalStates.${['recorded', 'recorded_with_gaps'].includes(value.final_recording) ? value.final_recording : 'not_confirmed'}`)"
      :description="t('contentSafety.requestAudit.recording.headerNote')" />
    <!-- 用 p 组织此区域的内容层级与展示边界；在 value.final_recording !== 'recorded' 时显示 --><p v-if="value.final_recording !== 'recorded'">{{ t('contentSafety.requestAudit.recording.finalNote') }}</p>
    <!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="value.gateway_request || {}" />
    <!-- 默认查看客户端实际收到的内容，上游快照仅作为映射前对照。 -->
    <RequestResponseDetail v-if="value.response" :value="value.response" />
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.outputDeferred') }}</p>
    <!-- 用 p 组织此区域的内容层级与展示边界；在 Object.values(value.truncated).some(Boolean) 时显示 --><p v-if="Object.values(value.truncated).some(Boolean)">{{ t('contentSafety.requestAudit.truncated') }}</p>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('contentSafety.requestAudit.timeline') }}</h3>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="value.timeline">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="sequence" label="#" width="65" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.requestAudit.stage')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(`contentSafety.requestAudit.stages.${row.stage}`) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.requestAudit.status')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(`contentSafety.requestAudit.${row.status}`) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="reason" :label="t('contentSafety.requestAudit.reason')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="updated_at" :label="t('contentSafety.requestAudit.time')" />
    </el-table>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('contentSafety.requestAudit.content') }}</h3>
    <!-- 用 ContentIntegrity 组织此区域的内容层级与展示边界；在 value.entry.enterprise_id 时显示 --><ContentIntegrity v-if="value.entry.enterprise_id" :enterprise-id="value.entry.enterprise_id" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="value.content_events">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.integrity.record')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(`contentSafety.integrity.statuses.${row.integrity?.status || 'legacy_unverified'}`) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" label="ID" width="90" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="stage" :label="t('contentSafety.requestAudit.stage')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="action" :label="t('contentSafety.columns.action')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.requestAudit.status')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 ContentSafetyCoverage 组织此区域的内容层级与展示边界 --><ContentSafetyCoverage :coverage="row.coverage || { status: 'unknown' }" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="error_code" :label="t('contentSafety.requestAudit.reason')" />
    </el-table>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('contentSafety.reviewUsage.title') }}</h3>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="value.review_calls">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" label="ID" min-width="170" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="remote_model" :label="t('contentSafety.reviewUsage.model')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('contentSafety.requestAudit.status')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.reviewUsage.tokens')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.input_tokens ?? '?' }} / {{ row.output_tokens ?? '?' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="usage_quality" :label="t('contentSafety.reviewUsage.quality')" />
    </el-table>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('contentSafety.requestAudit.attempts') }}</h3>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="value.attempts"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="expand"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="row" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="attempt_no" label="#" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_id" :label="t('contentSafety.reviewUsage.account')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('contentSafety.requestAudit.status')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status_code" label="HTTP" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="error_code" :label="t('contentSafety.requestAudit.reason')" />
    </el-table>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('contentSafety.requestAudit.settlements') }}</h3>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="value.usage_facts"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="expand"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="row" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" label="ID" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quota_eq_amount" label="QUOTA-EQ" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="accounted_at" :label="t('contentSafety.requestAudit.time')" />
    </el-table>
  </section>
</template>

<script setup>
// 模块说明：定义当前页面的数据流、交互行为和外部边界。
import ServiceTierAudit from '../../components/catalog/ServiceTierAudit.vue'
// 复用 ./ContentIntegrity.vue 的正式接口，避免在本模块复制其实现
import ContentIntegrity from './ContentIntegrity.vue'
// 响应对照由后端企业主权限控制，历史缺失快照不借用上游内容填充。
import RequestResponseDetail from './RequestResponseDetail.vue'
// 复用 ./ContentSafetyCoverage.vue 的正式接口，避免在本模块复制其实现
import ContentSafetyCoverage from './ContentSafetyCoverage.vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 通过 defineProps 完成 RequestAuditDetail 此阶段的边界操作
defineProps({ value: { type: Object, required: true } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.request-audit-detail__recording { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
/* 将下列呈现约束限定到 .request-audit-detail h3，避免影响其他区域 */
.request-audit-detail h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 24px; }
</style>

<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    layout="domain-page"
    :title="t('reconciliationRuntime.tabs.reconciliation')"
    :subtitle="t('reconciliationRuntime.description')"
    :busy="loading"
    :error-message="errorMessage"
    @retry="loadBatches"
  >
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="enterpriseId"
        class="enterprise-input"
        :load-options="enterpriseLookup"
        :placeholder="t('reconciliationRuntime.enterpriseId')"
      />
      <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="searchBatches" @reset="resetFilters">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canApplyAdjustments && enterpriseId 时显示；处理 click 事件 --><el-button v-if="canApplyAdjustments && enterpriseId" type="primary" @click="openSettlement()">{{ t('billSettlement.title') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :aria-label="t('reconciliationRuntime.refresh')" @click="loadBatches" />
      </FilterActions>
    </template>

    <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="inline-filters">
        <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 batchFilters.range；处理 change 事件 --><el-date-picker
          v-model="batchFilters.range"
          type="datetimerange"
          :default-time="dateTimeRangeDefaultTime"
          :start-placeholder="t('reconciliationRuntime.filters.startAt')"
          :end-placeholder="t('reconciliationRuntime.filters.endAt')"
          @change="searchBatches"
        />
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 batchFilters.status；处理 change 事件 --><el-select v-model="batchFilters.status" clearable :placeholder="t('reconciliationRuntime.filters.batchStatus')" @change="searchBatches">
          <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in batchStatuses 重复渲染 --><el-option v-for="value in batchStatuses" :key="value" :label="valueLabel(value)" :value="value" />
        </el-select>
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 batchFilters.source；处理 keyup 事件 --><el-input v-model.trim="batchFilters.source" clearable :placeholder="t('reconciliationRuntime.filters.source')" @keyup.enter="searchBatches" />
      </div>
      <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('reconciliationRuntime.batchCount', { count: batchPagination.total }) }}</span>
    </TableToolbar>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="batches" row-key="id" height="calc(100vh - 300px)" stripe>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="started_at" :label="t('reconciliationRuntime.columns.startedAt')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.started_at" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="batch_key" :label="t('reconciliationRuntime.columns.batch')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="row.batch_key" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="provider_id" :label="t('reconciliationRuntime.columns.provider')" width="110" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_id" :label="t('reconciliationRuntime.columns.account')" width="110" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="source" :label="t('reconciliationRuntime.columns.source')" width="140" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('reconciliationRuntime.columns.status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel(row.status) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="input_record_count" :label="t('reconciliationRuntime.columns.input')" width="90" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="matched_record_count" :label="t('reconciliationRuntime.columns.matched')" width="90" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="adjustment_record_count" :label="t('reconciliationRuntime.columns.adjustment')" width="90" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('reconciliationRuntime.columns.operation')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="View" circle :aria-label="t('reconciliationRuntime.actions.viewMatches')" @click="openMatches(row)" /></template></el-table-column>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact :description="t('common.emptyDescription')" /></template>
    </el-table>
    <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 batchPagination.page；绑定 batchPagination.pageSize；处理 change 事件 --><AppPagination v-model:page="batchPagination.page" v-model:page-size="batchPagination.pageSize" :total="batchPagination.total" @change="loadBatches" />

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 matchesDrawer --><el-drawer v-model="matchesDrawer" :title="t('reconciliationRuntime.matchesTitle', { batch: selectedBatch?.batch_key || '-' })" size="min(1120px, 98vw)">
      <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="inline-filters">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 matchFilters.difference_type；处理 change 事件 --><el-select v-model="matchFilters.difference_type" clearable :placeholder="t('reconciliationRuntime.filters.differenceType')" @change="searchMatches"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in differenceTypes 重复渲染 --><el-option v-for="value in differenceTypes" :key="value" :label="valueLabel(value)" :value="value" /></el-select>
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 matchFilters.status；处理 change 事件 --><el-select v-model="matchFilters.status" clearable :placeholder="t('reconciliationRuntime.filters.matchStatus')" @change="searchMatches"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in matchStatuses 重复渲染 --><el-option v-for="value in matchStatuses" :key="value" :label="valueLabel(value)" :value="value" /></el-select>
        </div>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canApplyAdjustments && selectedBatch?.status !=… 时显示；处理 click 事件 --><el-button v-if="canApplyAdjustments && selectedBatch?.status !== 'completed'" @click="openSettlement(selectedBatch)">{{ t('billSettlement.preview') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canApplyAdjustments && selectedBatch?.status !=… 时显示；处理 click 事件 --><el-button v-if="canApplyAdjustments && selectedBatch?.status !== 'completed'" type="primary" :loading="applying" @click="applyAdjustments">{{ t('reconciliationRuntime.actions.applyAdjustments') }}</el-button>
      </TableToolbar>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" :title="t('reconciliationRuntime.matchedTokensEvidence')" show-icon />
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="matches" row-key="id" class="matches-table">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="match_key" :label="t('reconciliationRuntime.columns.matchKey')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="row.match_key" /></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="difference_type" :label="t('reconciliationRuntime.columns.differenceType')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel(row.difference_type) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="usage_cost_entry_id" :label="t('reconciliationRuntime.columns.costEntry')" min-width="130" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="match_quality" :label="t('reconciliationRuntime.columns.quality')" width="105"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel(row.match_quality) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('reconciliationRuntime.columns.status')" width="105"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel(row.status) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="matched_tokens" :label="t('reconciliationRuntime.columns.tokenEvidence')" min-width="120" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('reconciliationRuntime.columns.amount')" min-width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ money(row.matched_amount, row.currency) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('reconciliationRuntime.columns.baseDifference')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ money(row.base_currency_difference, row.base_currency) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="note" :label="t('reconciliationRuntime.columns.note')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="row.note || '-'" /></template></el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
      </el-table>
      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 matchPagination.page；绑定 matchPagination.pageSize；处理 change 事件 --><AppPagination v-model:page="matchPagination.page" v-model:page-size="matchPagination.pageSize" :total="matchPagination.total" @change="loadMatches" />
    </el-drawer>
    <!-- 用 StatementSettlementDialog 组织此区域的内容层级与展示边界；绑定 settlementDialog；处理 saved 事件 --><StatementSettlementDialog v-model="settlementDialog" :enterprise-id="enterpriseId" :batch="settlementBatch" @saved="loadBatches" />
  </PageContainer>
</template>

<script setup>
/**
 * 对账告警：对账批次列表、差异明细抽屉、确认后应用成本调整。
 * 依赖 costing.reconciliation* 与 useEnterpriseScope。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Refresh, View } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { formatDecimal, toUtcIsoString } from '../../api/client'
// 复用 ../../api/costing 的正式接口，避免在本模块复制其实现
import { costing } from '../../api/costing'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/EllipsisText.vue 的正式接口，避免在本模块复制其实现
import EllipsisText from '../../components/EllipsisText.vue'
// 复用 ../../components/StatementSettlementDialog.vue 的正式接口，避免在本模块复制其实现
import StatementSettlementDialog from '../../components/StatementSettlementDialog.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../../utils/display'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { createDateTimeRangeDefaultTime } from '../../utils/dateTime'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore(); const { t } = useI18n(); const canApplyAdjustments = computed(() => auth.hasCapability('cost:manage'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false); const applying = ref(false); const errorMessage = ref(''); const { enterpriseId, enterpriseQuery: query, resetEnterprise } = useEnterpriseScope(auth, t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const batches = ref([]); const matches = ref([]); const selectedBatch = ref(null); const matchesDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const settlementDialog = ref(false); const settlementBatch = ref(null)
// 定义 openSettlement 的前端行为与交互边界。
function openSettlement(batch = null) { settlementBatch.value = batch; settlementDialog.value = true }
// 初始化或更新当前状态，供后续渲染和交互使用。
const batchPagination = reactive({ page: 1, pageSize: 20, total: 0 }); const matchPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const batchFilters = reactive({ status: null, source: '', range: [] }); const matchFilters = reactive({ status: null, difference_type: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const dateTimeRangeDefaultTime = createDateTimeRangeDefaultTime()
// 初始化或更新当前状态，供后续渲染和交互使用。
const batchStatuses = ['pending', 'running', 'completed', 'failed', 'cancelled']; const matchStatuses = ['proposed', 'confirmed', 'rejected', 'superseded']; const differenceTypes = ['payg_statement', 'subscription_fixed_fee', 'fx', 'unallocated', 'other']
/** 处理同一声明中的函数：valueLabel、money、enterpriseParams。 */
const valueLabel = (value) => translatedValue(t, 'reconciliationRuntime.values', value); const money = (value, currency) => value == null ? '-' : `${formatDecimal(String(value), 12)} ${currency || ''}`.trim(); const enterpriseParams = () => query.value || {}
// admin 未选企业不请求，避免扫全平台对账批次
async function loadBatches() { if (auth.isAdmin && !enterpriseId.value) { batches.value = []; batchPagination.total = 0; return } loading.value = true; errorMessage.value = ''; try { const result = await costing.reconciliationBatches({ ...enterpriseParams(), status: batchFilters.status || undefined, source: batchFilters.source || undefined, start_at: batchFilters.range?.[0] ? toUtcIsoString(batchFilters.range[0]) : undefined, end_at: batchFilters.range?.[1] ? toUtcIsoString(batchFilters.range[1]) : undefined, page: batchPagination.page, per_page: batchPagination.pageSize }); batches.value = result.items || []; batchPagination.total = Number(result.total || 0) } catch (error) { errorMessage.value = getErrorMessage(error, t('common.loadFailedDescription')) } finally { loading.value = false } }
// 定义 searchBatches 的前端行为与交互边界。
function searchBatches() { batchPagination.page = 1; loadBatches() } function searchMatches() { matchPagination.page = 1; loadMatches() } function resetFilters() { resetEnterprise(); Object.assign(batchFilters, { status: null, source: '', range: [] }); batchPagination.page = 1; loadBatches() }
// 定义 openMatches 的前端行为与交互边界。
async function openMatches(row) { selectedBatch.value = row; matchesDrawer.value = true; matchPagination.page = 1; Object.assign(matchFilters, { status: null, difference_type: null }); await loadMatches() }
// 定义 loadMatches 的前端行为与交互边界。
async function loadMatches() { if (!selectedBatch.value) return; const result = await costing.reconciliationMatches(selectedBatch.value.id, { ...enterpriseParams(), status: matchFilters.status || undefined, difference_type: matchFilters.difference_type || undefined, page: matchPagination.page, per_page: matchPagination.pageSize }); matches.value = result.items || []; matchPagination.total = Number(result.total || 0) }
// 定义 applyAdjustments 的前端行为与交互边界。
async function applyAdjustments() { await ElMessageBox.confirm(t('reconciliationRuntime.messages.applyConfirm'), t('reconciliationRuntime.actions.applyAdjustments')); applying.value = true; try { selectedBatch.value = await costing.applyCostAdjustments(selectedBatch.value.id); ElMessage.success(t('reconciliationRuntime.messages.applied')); await Promise.all([loadBatches(), loadMatches()]) } finally { applying.value = false } }
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadBatches)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.inline-filters{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:10px}/* 将下列呈现约束限定到 .inline-filters :deep(.el-select),.inline-filters :deep(.el-input)，避免影响其他区域 */.inline-filters :deep(.el-select),.inline-filters :deep(.el-input){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:190px}/* 将下列呈现约束限定到 .inline-filters :deep(.el-date-editor－datetimerange)，避免影响其他区域 */.inline-filters :deep(.el-date-editor--datetimerange){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:360px}/* 将下列呈现约束限定到 .matches-table，避免影响其他区域 */.matches-table{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:12px}/* 将下列呈现约束限定到 :deep(.el-pagination)，避免影响其他区域 */:deep(.el-pagination){/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:12px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:flex-end}/* 把下列样式限定在 @media 声明的作用范围内 */@media(max-width:700px){/* 将下列呈现约束限定到 .inline-filters，避免影响其他区域 */.inline-filters{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column}/* 将下列呈现约束限定到 .inline-filters :deep(.el-select),.inline-filters :deep(.el-input),.inline-filters…，避免影响其他区域 */.inline-filters :deep(.el-select),.inline-filters :deep(.el-input),.inline-filters :deep(.el-date-editor--datetimerange){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}}
</style>

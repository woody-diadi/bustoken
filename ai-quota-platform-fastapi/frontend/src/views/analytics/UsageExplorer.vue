<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    layout="domain-page"
    :title="t('usageExplorer.title')"
    :subtitle="t('usageExplorer.recordsSummary', { count: pagination.total })"
    :initial-loading="initialLoading"
    :error-message="errorMessage"
    @retry="load"
  >
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><ExportDeliveryNotice v-if="deliveryJob" :key="deliveryJob" :job-id="deliveryJob" @close="deliveryJob = null" />
    <template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="filters.enterprise_id"
        class="enterprise-input"
        :load-options="enterpriseLookup"
        :placeholder="t('usageExplorer.enterpriseId')"
      />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Download" :loading="exporting" @click="exportUsage">
        {{ t('usageExplorer.export') }}
      </el-button>
      <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions :search-icon="Search" :search-label="t('usageExplorer.search')" @search="search" @reset="resetFilters">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :aria-label="t('usageExplorer.refresh')" @click="load" />
      </FilterActions>
    </template>

    <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="filter-band">
      <!-- 截止值直接显示并提交；整天范围使用次日零点，提示其不包含在查询内。 -->
      <el-date-picker
        v-model="range"
        type="datetimerange"
        :default-time="dateTimeRangeDefaultTime"
        :start-placeholder="t('usageExplorer.startTime')"
        :end-placeholder="t('common.endTimeExclusive')"
        :title="t('common.dateTimeRangeExclusiveHint')"
        value-format="YYYY-MM-DDTHH:mm:ssZ"
      />
      <!-- 用 small 组织此区域的内容层级与展示边界；在 businessTimezone 时显示 --><small v-if="businessTimezone">{{ t('common.businessTimezone') }}: {{ businessTimezone }} · {{ t('common.businessTimezoneRange') }}</small>
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.request_id；处理 keyup 事件 --><el-input v-model.trim="filters.request_id" clearable :placeholder="t('usageExplorer.requestId')" @keyup.enter="search" />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.department_id --><LazyRemoteSelect
        :key="`usage-department-${filters.enterprise_id || 'all'}`"
        v-model="filters.department_id"
        :load-options="departmentLookup"
        :placeholder="t('usageExplorer.departmentId')"
      />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.project_id --><LazyRemoteSelect
        :key="`usage-project-${filters.enterprise_id || 'all'}`"
        v-model="filters.project_id"
        :load-options="projectLookup"
        :placeholder="t('usageExplorer.projectId')"
      />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 canViewActualCost 时显示；绑定 filters.provider_id --><LazyRemoteSelect
        v-if="canViewActualCost"
        :key="`usage-provider-${filters.enterprise_id || 'all'}`"
        v-model="filters.provider_id"
        :load-options="providerLookup"
        :placeholder="t('usageExplorer.providerId')"
      />
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.usage_quality --><el-select v-model="filters.usage_quality" clearable :placeholder="t('usageExplorer.quality')">
        <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['exact', 'estimated'] 重复渲染 --><el-option v-for="value in ['exact', 'estimated']" :key="value" :label="valueLabel('quality', value)" :value="value" />
      </el-select>
    </section>

    <!-- 用 el-collapse 组织此区域的内容层级与展示边界；在 canViewActualCost 时显示；绑定 cachePanels --><el-collapse v-if="canViewActualCost" v-model="cachePanels">
      <!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item name="cache" :title="t('cacheAnalytics.title')">
        <!-- 用 CacheAnalyticsPanel 组织此区域的内容层级与展示边界；在 cachePanels.includes('cache') 时显示 --><CacheAnalyticsPanel v-if="cachePanels.includes('cache')" :scope="cacheScope" />
      </el-collapse-item>
    </el-collapse>

    <!-- 用 div 组织此区域的内容层级与展示边界；处理 keydown 事件 --><div ref="tableWrap" class="usage-table" tabindex="0" :aria-label="t('usageExplorer.title')" @keydown="handleTableKeydown">
      <!-- 用 el-table-v2 组织此区域的内容层级与展示边界 --><el-table-v2
        ref="tableRef"
        :columns="columns"
        :data="rows"
        :width="tableWidth"
        :height="tableHeight"
        :row-event-handlers="rowEventHandlers"
        :row-class="rowClass"
        fixed
      >
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table-v2>
    </div>

    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="pagination-wrap">
      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 pagination.page；绑定 pagination.pageSize；处理 size-change 事件；处理 change 事件 --><AppPagination
        v-model:page="pagination.page"
        v-model:page-size="pagination.pageSize"
        :page-sizes="[20, 50, 100]"
        :total="pagination.total"
        @size-change="pagination.page = 1"
        @change="load"
      />
    </div>

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 detailDrawer --><el-drawer v-model="detailDrawer" :title="t('usageExplorer.detailTitle')" size="min(900px, 96vw)">
      <!-- 用 InlineError 组织此区域的内容层级与展示边界；在 detailError 时显示 --><InlineError v-if="detailError" :message="detailError" />
      <!-- 用 el-skeleton 组织此区域的内容层级与展示边界；在 detailLoading 时显示 --><el-skeleton v-if="detailLoading" :rows="8" animated />
      <!-- 协调各标签页的选择状态，按当前选择组织内容；在 selected 时显示；绑定 detailTab --><el-tabs v-else-if="selected" v-model="detailTab">
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('usageExplorer.tabs.summary')" name="summary"><!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="selected" /><!-- 用 CacheObservation 组织此区域的内容层级与展示边界 --><CacheObservation :value="selected.cache_observation" />
          <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl class="detail-grid">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；按 item in details 重复渲染 --><template v-for="item in details" :key="item.label">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <dt>{{ item.label }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.value ?? '-' }}</dd>
            </template>
          </dl>
          <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 class="section-heading">{{ t('usageExplorer.tokenDimension') }}</h2>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="tokenDimensions">
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('usageExplorer.dimensions.dimension')" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="value" :label="t('usageExplorer.dimensions.quantity')" />
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
          </el-table>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('usageExplorer.tabs.request')" name="request"><!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="requestDetail.request || {}" /><!-- 用 CacheRequestSummary 组织此区域的内容层级与展示边界；在 canViewActualCost 时显示 --><CacheRequestSummary v-if="canViewActualCost" :value="requestDetail.cache_summary" :diagnostics="requestDetail.routing_diagnostics" />
          <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl class="detail-grid">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；按 item in requestDetails 重复渲染 --><template v-for="item in requestDetails" :key="item.label">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <dt>{{ item.label }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.value ?? '-' }}</dd>
            </template>
          </dl>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('usageExplorer.tabs.attempts')" name="attempts">
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="requestDetail.attempts || []" row-key="id"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="expand"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="row" /><!-- 用 CacheObservation 组织此区域的内容层级与展示边界；在 canViewActualCost 时显示 --><CacheObservation v-if="canViewActualCost" :value="row.cache_observation" basis="attempt" /></template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="attempt_no" :label="t('usageExplorer.attempts.number')" width="80" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('usageExplorer.attempts.status')" min-width="150" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="usage_quality" :label="t('usageExplorer.columns.quality')" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="cost_resolution_status" :label="t('usageExplorer.columns.costStatus')" min-width="140" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canViewActualCost 时显示 --><el-table-column v-if="canViewActualCost" prop="account_id" :label="t('usageExplorer.columns.account')" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="latency_ms" :label="t('usageExplorer.attempts.latency')" width="110" />
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
          </el-table>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('usageExplorer.tabs.usageFacts')" name="usage-facts">
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="requestDetail.usage_facts || []" row-key="id"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="expand"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 ServiceTierAudit 组织此区域的内容层级与展示边界 --><ServiceTierAudit :value="row" /><!-- 用 CacheObservation 组织此区域的内容层级与展示边界 --><CacheObservation :value="row.cache_observation" /></template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="accounted_at" :label="t('usageExplorer.columns.accountedAt')" min-width="180">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.accounted_at) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="accounting_kind" :label="t('usageExplorer.columns.factType')" width="120" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="usage_quality" :label="t('usageExplorer.columns.quality')" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quota_eq_amount" :label="t('usageExplorer.columns.quotaEq')" min-width="130" align="right">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ decimal(row.quota_eq_amount) }} QUOTA-EQ</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="cost_allocation_status" :label="t('usageExplorer.columns.costStatus')" min-width="150" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canViewActualCost 时显示 --><el-table-column v-if="canViewActualCost" :label="t('usageExplorer.columns.recognizedCost')" min-width="160" align="right">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ money(row.recognized_base_cost, row.base_currency) }}</template>
            </el-table-column>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
          </el-table>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('usageExplorer.tabs.evidence')" name="evidence">
          <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 class="section-heading">{{ t('usageExplorer.rawUsage') }}</h2>
          <!-- 用 JsonPreview 组织此区域的内容层级与展示边界 --><JsonPreview :value="selected.raw_usage_snapshot" />
          <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 class="section-heading">{{ t('usageExplorer.normalizedUsage') }}</h2>
          <!-- 用 JsonPreview 组织此区域的内容层级与展示边界 --><JsonPreview :value="selected.normalized_quantity_snapshot" />
          <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 class="section-heading">{{ t('usageExplorer.rateSnapshot') }}</h2>
          <!-- 展示后端按权限返回的完整治理快照，普通成员敏感信息由接口隐藏。 -->
          <JsonPreview :value="selected.governance_pricing_snapshot" />
        </el-tab-pane>
      </el-tabs>
      <el-form v-if="pendingEstimate" label-position="top">
        <h3>{{ t('usageExplorer.reconcile.title') }}</h3>
        <p>{{ t('usageExplorer.reconcile.since', { time: formatDateTime(pendingEstimate.accounted_at) }) }}</p>
        <el-form-item :label="t('usageExplorer.reconcile.reference')">
          <el-input v-model.trim="reference" maxlength="96" />
        </el-form-item>
        <el-form-item :label="t('usageExplorer.reconcile.counters')">
          <el-input v-model="counters" type="textarea" :rows="3" maxlength="8192" />
        </el-form-item>
        <el-button type="primary" :loading="reconciling" :disabled="!reference || !counters" @click="reconcileEstimate">
          {{ t('usageExplorer.reconcile.preview') }}
        </el-button>
      </el-form>
    </el-drawer>
  </PageContainer>
</template>

<script setup>
// 复用 ../../components/catalog/CacheAnalyticsPanel.vue 的正式接口，避免在本模块复制其实现
import CacheAnalyticsPanel from '../../components/catalog/CacheAnalyticsPanel.vue'
// 复用 ../../components/catalog/CacheObservation.vue 的正式接口，避免在本模块复制其实现
import CacheObservation from '../../components/catalog/CacheObservation.vue'
// 复用 ../../components/catalog/CacheRequestSummary.vue 的正式接口，避免在本模块复制其实现
import CacheRequestSummary from '../../components/catalog/CacheRequestSummary.vue'
// 复用 ../../utils/cacheObservation 的正式接口，避免在本模块复制其实现
import { cacheObservationLabel } from '../../utils/cacheObservation'
// 复用 ../../components/catalog/ServiceTierAudit.vue 的正式接口，避免在本模块复制其实现
import ServiceTierAudit from '../../components/catalog/ServiceTierAudit.vue'
// Server business calendars define default report periods, independent of the browser.
import { useBusinessRange } from '../../composables/useBusinessRange'
/**
 * 用量探索：按维度下钻 usage / request / attempt 事实。
 * 依赖 accounting 事实查询；筛选变化会重置分页。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, h, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Download, Refresh, Search } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox, ElTag } from 'element-plus'
// 复用 ../../composables/useDownload 的正式接口，避免在本模块复制其实现
import ExportDeliveryNotice from '../../components/ExportDeliveryNotice.vue'
import { useDownload } from '../../composables/useDownload'
// 复用 ../../api/accounting 的正式接口，避免在本模块复制其实现
import { accounting } from '../../api/accounting'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { formatDecimal } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/InlineError.vue 的正式接口，避免在本模块复制其实现
import InlineError from '../../components/common/InlineError.vue'
// 复用 ../../components/common/JsonPreview.vue 的正式接口，避免在本模块复制其实现
import JsonPreview from '../../components/common/JsonPreview.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { createDateTimeRangeDefaultTime, formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t, locale } = useI18n()
// 依赖角色：无成本权限时隐藏金额列与供应商筛选
const canViewActualCost = computed(() => (
  auth.isAdmin || auth.isEnterpriseOwner || auth.isFinanceAdmin || auth.isOperationsAdmin
))
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const { downloading: exporting, runDownload, deliveryJob } = useDownload()
// 初始化或更新当前状态，供后续渲染和交互使用。
const rows = ref([])
// 用量接口按左闭右开过滤，自然日默认截止为次日零点。
const { range, businessTimezone, ensureBusinessRange, resetBusinessRange } = useBusinessRange(() => filters.enterprise_id)
// 日期选择默认到零点，截止日期和精确时间均以用户可见值为准。
const dateTimeRangeDefaultTime = createDateTimeRangeDefaultTime({ endExclusive: true })
// 初始化或更新当前状态，供后续渲染和交互使用。
const initialLoading = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({
  enterprise_id: auth.enterpriseId || null,
  department_id: null,
  project_id: null,
  provider_id: null,
  request_id: '',
  usage_quality: null
})
// 将 cachePanels 纳入响应式状态，使界面跟随其变化更新
const cachePanels = ref([])
// 从响应式依赖派生 cacheScope，避免维护另一份可漂移状态
const cacheScope = computed(() => ({ enterprise_id: filters.enterprise_id, provider_id: filters.provider_id,
  department_id: filters.department_id, project_id: filters.project_id, request_id: filters.request_id,
  start_at: range.value?.[0], end_at: range.value?.[1] }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const pagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailError = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailTab = ref('summary')
// 初始化或更新当前状态，供后续渲染和交互使用。
const selected = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const requestDetail = ref({ request: null, attempts: [], usage_facts: [] })
const reference = ref('')
const counters = ref('')
const reconciling = ref(false)
const pendingEstimate = computed(() => {
  if (!(auth.isAdmin || auth.isEnterpriseOwner || auth.isFinanceAdmin)) return null
  const facts = requestDetail.value.usage_facts || []
  return facts.find(item => item.usage_quality === 'estimated' && item.accounting_kind === 'usage'
    && !facts.some(next => next.replacement_of_id === item.id))
})

/** Confirm the amount recalculated by the server from the frozen rate and statement counters. */
async function reconcileEstimate() {
  const fact = pendingEstimate.value
  if (!fact || reconciling.value) return
  let usage
  try { usage = JSON.parse(counters.value) } catch {
    ElMessage.warning(t('usageExplorer.reconcile.invalid'))
    return
  }
  const body = { enterprise_id: fact.enterprise_id, reference: reference.value, usage }
  const sequence = detailSequence
  reconciling.value = true
  try {
    const preview = await accounting.reconcileUsage(fact.id, body)
    if (sequence !== detailSequence || !detailDrawer.value) return
    try {
      await ElMessageBox.confirm(
        t('usageExplorer.reconcile.confirm', preview), t('usageExplorer.reconcile.title'), { type: 'warning' }
      )
    } catch { return }
    if (sequence !== detailSequence || !detailDrawer.value) return
    await accounting.reconcileUsage(fact.id, { ...body, confirmation: preview.confirmation })
    ElMessage.success(t('usageExplorer.reconcile.success'))
    if (sequence === detailSequence) {
      detailDrawer.value = false
      await load()
    }
  } finally { reconciling.value = false }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentLookup = createLookupLoader('departments', () => ({ enterprise_id: filters.enterprise_id || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectLookup = createLookupLoader('projects', () => ({ enterprise_id: filters.enterprise_id || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerLookup = createLookupLoader('providers', () => ({ enterprise_id: filters.enterprise_id || undefined }))

// 换企业后清空下级筛选并回到第一页
watch(() => filters.enterprise_id, () => {
  // 同步 filters.department_id 的阶段状态，使后续读取反映本次处理结果
  filters.department_id = null
  // 同步 filters.project_id 的阶段状态，使后续读取反映本次处理结果
  filters.project_id = null
  // 同步 filters.provider_id 的阶段状态，使后续读取反映本次处理结果
  filters.provider_id = null
  // 同步 detailDrawer.value 的阶段状态，使后续读取反映本次处理结果
  detailDrawer.value = false; selected.value = null; invalidateDetail()
}, { flush: 'sync' })

// 初始化或更新当前状态，供后续渲染和交互使用。
const tableWrap = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const tableRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const tableWidth = ref(960)
// 初始化或更新当前状态，供后续渲染和交互使用。
const tableHeight = ref(480)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedIndex = ref(-1)
// 初始化或更新当前状态，供后续渲染和交互使用。
let resizeObserver = null

/** 处理 syncTableSize 相关的页面状态与交互。 */
function syncTableSize() {
  // 根据当前状态选择对应的界面或交互分支。
  if (tableWrap.value) tableWidth.value = tableWrap.value.clientWidth
  // 同步 tableHeight.value 的阶段状态，使后续读取反映本次处理结果
  tableHeight.value = Math.max(280, window.innerHeight - 390)
}
/** 处理 ellipsisCell 相关的页面状态与交互。 */
const ellipsisCell = ({ cellData }) => h('span', {
  // 定义 当前模块行为 的前端行为与交互边界。
  class: 'cell-ellipsis',
  title: cellData == null || cellData === '' ? undefined : String(cellData)
}, cellData == null || cellData === '' ? '-' : String(cellData))
/** 处理 dateCell 相关的页面状态与交互。 */
const dateCell = ({ cellData }) => h('span', {}, formatDateTime(cellData))
/** 处理 numberCell 相关的页面状态与交互。 */
const numberCell = ({ cellData }) => h('span', {}, number(cellData))
/** 处理 decimalCell 相关的页面状态与交互。 */
const decimalCell = (unit = '') => ({ cellData }) => h('span', {}, `${formatDecimal(String(cellData ?? '0'), 6) || '0'}${unit ? ` ${unit}` : ''}`)
/** 处理 valueCell 相关的页面状态与交互。 */
const valueCell = (group) => ({ cellData }) => h('span', {}, valueLabel(group, cellData))
/** 处理 statusCell 相关的页面状态与交互。 */
const statusCell = ({ cellData }) => h(ElTag, { type: statusType(cellData), size: 'small' }, () => valueLabel('costStatus', cellData))
/** 处理 timeWindowCell 相关的页面状态与交互。 */
const timeWindowCell = ({ rowData }) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  // 从实际估值证据读取已命中的时段倍率，不能以当前日历重算历史标签。
  const modifier = rowData.governance_pricing_snapshot?.actual_valuation?.time_factors
  // 根据当前状态选择对应的界面或交互分支。
  if (!modifier) return h('span', {}, '-')
  // 结束当前分支并向调用方传递结果或错误。
  // 提示逐维度倍率及供应商时区，支持解释同一时段不同维度的差异。
  return h(ElTag, { type: 'warning', size: 'small', title: `${modifier.label} (${modifier.timezone}): ${Object.entries(modifier.multipliers || {}).map(([dimension, factor]) => `${dimension} ×${factor}`).join(", ")}` }, () => modifier.label)
}

// 依赖 canViewActualCost：动态拼金额相关列
const columns = computed(() => [
  { key: 'accounted_at', dataKey: 'accounted_at', title: t('usageExplorer.columns.accountedAt'), width: 180, fixed: 'left', cellRenderer: dateCell },
  { key: 'accounting_kind', dataKey: 'accounting_kind', title: t('usageExplorer.columns.factType'), width: 110, cellRenderer: valueCell('factType') },
  { key: 'request_id', dataKey: 'request_id', title: t('usageExplorer.columns.requestId'), width: 190, cellRenderer: ellipsisCell },
  { key: 'requested_model_raw', dataKey: 'requested_model_raw', title: t('usageExplorer.columns.requestedModel'), width: 170, cellRenderer: ellipsisCell },
  { key: 'requested_collection_id', dataKey: 'requested_collection_id', title: t('collections.identity'), width: 150, cellRenderer: ellipsisCell },
  { key: 'remote_model_id', dataKey: 'remote_model_id', title: t('workspace.remoteModel'), width: 170, cellRenderer: ellipsisCell },
  { key: 'token', dataKey: 'input_tokens', title: t('usageExplorer.columns.token'), width: 120, align: 'right', cellRenderer: ({ rowData }) => h('span', {}, number(totalTokens(rowData))) },
  { key: 'cache_observation', dataKey: 'cache_observation', title: t('usageExplorer.cache.column'), width: 155, cellRenderer: ({ cellData }) => h('span', {}, cacheObservationLabel(cellData, t)) },
  { key: 'quota_eq_amount', dataKey: 'quota_eq_amount', title: t('usageExplorer.columns.quotaEq'), width: 140, align: 'right', cellRenderer: decimalCell('QUOTA-EQ') },
  { key: 'time_window', dataKey: 'time_window', title: t('usageExplorer.columns.timeWindow'), width: 110, cellRenderer: timeWindowCell },
  { key: 'cost_mode', dataKey: 'cost_mode', title: t('usageExplorer.columns.costMode'), width: 120, cellRenderer: valueCell('costMode') },
  { key: 'cost_allocation_status', dataKey: 'cost_allocation_status', title: t('usageExplorer.columns.costStatus'), width: 150, cellRenderer: statusCell },
  ...(canViewActualCost.value ? [
    { key: 'recognized_base_cost', dataKey: 'recognized_base_cost', title: t('usageExplorer.columns.recognizedCost'), width: 150, align: 'right', cellRenderer: ({ rowData }) => decimalCell(rowData.base_currency)({ cellData: rowData.recognized_base_cost }) },
    { key: 'statement_confirmed_base_cost', dataKey: 'statement_confirmed_base_cost', title: t('usageExplorer.columns.statementCost'), width: 170, align: 'right', cellRenderer: ({ rowData }) => decimalCell(rowData.base_currency)({ cellData: rowData.statement_confirmed_base_cost }) }
  ] : []),
  { key: 'usage_quality', dataKey: 'usage_quality', title: t('usageExplorer.columns.quality'), width: 100, cellRenderer: valueCell('quality') },
  { key: 'reconciliation_status', dataKey: 'reconciliation_status', title: t('usageExplorer.columns.reconciliation'), width: 130, cellRenderer: valueCell('reconciliation') }
])

// 初始化或更新当前状态，供后续渲染和交互使用。
const rowEventHandlers = { onClick: ({ rowData, rowIndex }) => { selectedIndex.value = rowIndex; openDetail(rowData) } }
/** 处理 rowClass 相关的页面状态与交互。 */
const rowClass = ({ rowIndex }) => ['usage-table-row', rowIndex === selectedIndex.value ? 'is-keyboard-current' : ''].filter(Boolean).join(' ')
// 初始化或更新当前状态，供后续渲染和交互使用。
const params = computed(() => ({
  enterprise_id: auth.isAdmin && filters.enterprise_id ? Number(filters.enterprise_id) : undefined,
  start_at: range.value?.[0] || undefined,
  end_at: range.value?.[1] || undefined,
  request_id: filters.request_id || undefined,
  department_id: filters.department_id || undefined,
  project_id: filters.project_id || undefined,
  provider_id: canViewActualCost.value ? filters.provider_id || undefined : undefined,
  usage_quality: filters.usage_quality || undefined,
  page: pagination.page,
  per_page: pagination.pageSize
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const details = computed(() => selected.value ? [
  { label: t('usageExplorer.details.requestId'), value: selected.value.request_id },
  { label: t('usageExplorer.details.factType'), value: valueLabel('factType', selected.value.accounting_kind) },
  { label: t('collections.identity'), value: selected.value.requested_collection_id },
  { label: t('workspace.version'), value: selected.value.collection_version },
  { label: t('workspace.remoteModel'), value: selected.value.remote_model_id },
  { label: t('collections.sources'), value: selected.value.account_model_binding_id },
  { label: t('collections.pool'), value: selected.value.target_pool_id },
  { label: t('routing.columns.target'), value: selected.value.route_target_id },
  { label: t('usageExplorer.details.providerAttempt'), value: selected.value.provider_attempt_id },
  { label: t('usageExplorer.details.userAccessKey'), value: `${selected.value.user_id} / ${selected.value.access_key_id}` },
  { label: t('usageExplorer.details.departmentProject'), value: [selected.value.department_id, selected.value.project_id].filter(Boolean).join(' / ') || '-' },
  { label: t('usageExplorer.details.quotaEq'), value: `${formatDecimal(String(selected.value.quota_eq_amount || '0'), 6)} QUOTA-EQ` },
  { label: t('usageExplorer.details.costMode'), value: valueLabel('costMode', selected.value.cost_mode) },
  { label: t('usageExplorer.details.costStatus'), value: valueLabel('costStatus', selected.value.cost_allocation_status) },
  ...(canViewActualCost.value ? [
    { label: t('usageExplorer.details.providerAccount'), value: [selected.value.provider_id, selected.value.provider_account_id].filter(Boolean).join(' / ') || '-' },
    { label: t('usageExplorer.details.recognizedCost'), value: money(selected.value.recognized_base_cost, selected.value.base_currency) },
    { label: t('usageExplorer.details.statementCost'), value: money(selected.value.statement_confirmed_base_cost, selected.value.base_currency) }
  ] : []),
  { label: t('usageExplorer.details.quality'), value: valueLabel('quality', selected.value.usage_quality) },
  { label: t('usageExplorer.details.reconciliationStatus'), value: valueLabel('reconciliation', selected.value.reconciliation_status) }
] : [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const requestDetails = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const row = requestDetail.value.request
  // 根据当前状态选择对应的界面或交互分支。
  if (!row) return []
  // 结束当前分支并向调用方传递结果或错误。
  return [
    { label: t('usageExplorer.details.requestId'), value: row.request_id },
    { label: t('usageExplorer.request.status'), value: row.status },
    { label: t('usageExplorer.request.estimatedQuotaEq'), value: row.estimated_quota_eq },
    { label: t('usageExplorer.request.accumulatedQuotaEq'), value: row.accumulated_quota_eq },
    { label: t('usageExplorer.request.attemptCount'), value: row.billable_attempt_count },
    { label: t('usageExplorer.details.costStatus'), value: valueLabel('costStatus', row.costing_status) },
    ...(canViewActualCost.value ? [
      { label: t('usageExplorer.details.recognizedCost'), value: money(row.recognized_base_cost, row.base_currency) },
      { label: t('usageExplorer.details.statementCost'), value: money(row.statement_confirmed_base_cost, row.base_currency) }
    ] : [])
  ]
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const tokenDimensions = computed(() => selected.value ? [
  [t('usageExplorer.dimensions.input'), selected.value.input_tokens],
  [t('usageExplorer.dimensions.output'), selected.value.output_tokens],
  [t('usageExplorer.dimensions.cacheRead'), selected.value.cache_read_tokens],
  [t('usageExplorer.dimensions.cacheCreation'), selected.value.cache_creation_tokens],
  [t('usageExplorer.dimensions.reasoning'), selected.value.reasoning_tokens]
].map(([name, value]) => ({ name, value: number(value) })) : [])

/** 处理 valueLabel 相关的页面状态与交互。 */
function valueLabel(group, value) { return value == null || value === '' ? '-' : t(`usageExplorer.values.${group}.${value}`) }
/** 处理 statusType 相关的页面状态与交互。 */
function statusType(value) { return ({ failed: 'danger', pending: 'warning', pending_subscription: 'warning', allocated: 'success', valued: 'success', not_applicable: 'info' })[value] || 'info' }
/** 处理 totalTokens 相关的页面状态与交互。 */
function totalTokens(row) { return ['input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_creation_tokens', 'reasoning_tokens'].reduce((sum, key) => sum + Number(row[key] || 0), 0) }
/** 处理 number 相关的页面状态与交互。 */
function number(value) { return new Intl.NumberFormat(locale.value === 'en' ? 'en-US' : 'zh-CN').format(Number(value || 0)) }
/** 处理 money 相关的页面状态与交互。 */
function money(value, currency) { return value == null ? '-' : `${formatDecimal(String(value), 6)} ${currency || ''}`.trim() }

/** 处理 openDetail 相关的页面状态与交互。 */
let detailSequence = 0, listSequence = 0, listRevision = 0
// 定义函数 emptyRequestDetail，接收 无显式参数
function emptyRequestDetail() { return { request: null, attempts: [], usage_facts: [] } }
// 定义函数 invalidateDetail，接收 无显式参数
function invalidateDetail() { detailSequence++; requestDetail.value = emptyRequestDetail(); detailLoading.value = false; detailError.value = '' }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(detailDrawer, open => { if (!open) invalidateDetail() }, { flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(params, () => { listRevision++; rows.value = []; pagination.total = 0; selectedIndex.value = -1 }, { deep: true, flush: 'sync' })
// 定义异步函数 openDetail，接收 row
async function openDetail(row) {
  reference.value = ''
  counters.value = ''
  // 保存 sequence 的阶段状态，供 UsageExplorer 后续判断与输出使用；保存 owner 的阶段状态，供 UsageExplorer 后续判断与输出使用
  const sequence = ++detailSequence, owner = filters.enterprise_id
  // 同步 selected.value 的阶段状态，使后续读取反映本次处理结果
  selected.value = row
  // 同步 requestDetail.value 的阶段状态，使后续读取反映本次处理结果
  requestDetail.value = emptyRequestDetail()
  // 同步 detailDrawer.value 的阶段状态，使后续读取反映本次处理结果
  detailDrawer.value = true
  // 同步 detailTab.value 的阶段状态，使后续读取反映本次处理结果
  detailTab.value = 'summary'
  // 同步 detailLoading.value 的阶段状态，使后续读取反映本次处理结果
  detailLoading.value = true
  // 同步 detailError.value 的阶段状态，使后续读取反映本次处理结果
  detailError.value = ''
  // 为 current 固定可复用的处理边界，调用时再执行函数体
  const current = () => sequence === detailSequence && detailDrawer.value && owner === filters.enterprise_id
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 accounting.gatewayRequest 准备 value，供后续状态判断或输出复用
    const value = await accounting.gatewayRequest(row.request_id, {
      enterprise_id: auth.isAdmin && owner ? Number(owner) : undefined
    })
    // 根据 current 区分处理路径，只推进当前适用的逻辑
    if (current()) requestDetail.value = value
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据 current 区分处理路径，只推进当前适用的逻辑
    if (current()) { detailError.value = getErrorMessage(error, t('common.loadFailedDescription')); requestDetail.value = emptyRequestDetail() }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { if (current()) detailLoading.value = false }
}
/** List and detail requests cannot apply after scope changes or a newer request. */
async function load() {
  // 保存 sequence 的阶段状态，供 UsageExplorer 后续判断与输出使用；保存 owner 的阶段状态，供 UsageExplorer 后续判断与输出使用
  const sequence = ++listSequence, owner = filters.enterprise_id
  // 保存 revision 的阶段状态，供 UsageExplorer 后续判断与输出使用
  let revision = listRevision
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 根据 ensureBusinessRange、sequence、listSequence、owner、filters 区分处理路径，只推进当前适用的逻辑
    if (!await ensureBusinessRange() || sequence !== listSequence || owner !== filters.enterprise_id) return
    // 同步 revision 的阶段状态，使后续读取反映本次处理结果
    revision = listRevision
    // 固定 query 的成员与顺序，使后续处理有明确输入范围
    const query = { ...params.value }
    // 经 accounting.usage 准备 result，供后续状态判断或输出复用
    const result = await accounting.usage(query)
    // 根据 sequence、listSequence、revision、listRevision 区分处理路径，只推进当前适用的逻辑
    if (sequence !== listSequence || revision !== listRevision) return
    // 同步 rows.value 的阶段状态，使后续读取反映本次处理结果
    rows.value = result.items || []
    // 同步 pagination.total 的阶段状态，使后续读取反映本次处理结果
    pagination.total = Number(result.total ?? rows.value.length)
    // 同步 selectedIndex.value 的阶段状态，使后续读取反映本次处理结果
    selectedIndex.value = rows.value.length ? 0 : -1
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据 sequence、listSequence、revision、listRevision、owner 区分处理路径，只推进当前适用的逻辑
    if (sequence === listSequence && revision === listRevision && owner === filters.enterprise_id) errorMessage.value = getErrorMessage(error, t('common.loadFailedDescription'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { if (sequence === listSequence) { loading.value = false; initialLoading.value = false } }
}
/** 处理 exportUsage 相关的页面状态与交互。 */
async function exportUsage() {
  const owner = filters.enterprise_id
  try {
    if (!(await ensureBusinessRange()) || owner !== filters.enterprise_id) return
    // 保存 { page, per_page, ...exportParams } 的阶段状态，供 UsageExplorer 后续判断与输出使用
    const { page, per_page, ...exportParams } = params.value
    // 通过 runDownload 完成 UsageExplorer 此阶段的边界操作
    await runDownload(
      (signal) => accounting.usageExport({ ...exportParams, format: 'csv' }, signal),
      `usage-${new Date().toISOString().slice(0, 10)}.csv`
    )
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = getErrorMessage(error, t('usageExplorer.exportFailed'))
  }
}
/** 处理 search 相关的页面状态与交互。 */
function search() { pagination.page = 1; load() }
/** 处理 handleTableKeydown 相关的页面状态与交互。 */
function handleTableKeydown(event) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!rows.value.length || !['ArrowDown', 'ArrowUp', 'Enter'].includes(event.key)) return
  // 阻止浏览器默认事件行为，由此处逻辑接管
  event.preventDefault()
  // 根据当前状态选择对应的界面或交互分支。
  if (event.key === 'Enter') { if (selectedIndex.value >= 0) openDetail(rows.value[selectedIndex.value]); return }
  // 同步 selectedIndex.value 的阶段状态，使后续读取反映本次处理结果
  selectedIndex.value = Math.min(rows.value.length - 1, Math.max(0, selectedIndex.value + (event.key === 'ArrowDown' ? 1 : -1)))
  // 通过 tableRef.value?.scrollToRow 完成 UsageExplorer 此阶段的边界操作
  tableRef.value?.scrollToRow?.(selectedIndex.value)
}
/** 处理 resetFilters 相关的页面状态与交互。 */
function resetFilters() {
  // 通过 Object.assign 完成 UsageExplorer 此阶段的边界操作
  Object.assign(filters, { enterprise_id: auth.enterpriseId || null, department_id: null, project_id: null, provider_id: null, request_id: '', usage_quality: null })
  // 重置与首次打开使用同一半开自然日范围。
  resetBusinessRange()
  // 同步 pagination.page 的阶段状态，使后续读取反映本次处理结果
  pagination.page = 1
  // 通过 load 完成 UsageExplorer 此阶段的边界操作
  load()
}
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(() => { load(); window.addEventListener('resize', syncTableSize) })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(tableWrap, (element) => {
  // 通过 resizeObserver?.disconnect 完成 UsageExplorer 此阶段的边界操作
  resizeObserver?.disconnect(); resizeObserver = null
  // 根据当前状态选择对应的界面或交互分支。
  if (!element) return
  // 通过 syncTableSize 完成 UsageExplorer 此阶段的边界操作
  syncTableSize(); resizeObserver = new ResizeObserver(syncTableSize); resizeObserver.observe(element)
}, { flush: 'post' })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => {
  // 推进 listSequence 的累计状态，将本轮处理计入后续判断
  listSequence++; invalidateDetail()
  // 保留既有表格布局监听的清理。
  resizeObserver?.disconnect()
  // 撤销此事件监听，避免组件退出后继续响应旧交互
  window.removeEventListener('resize', syncTableSize)
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.usage-table { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: var(--radius-md); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ outline: none; }
/* 将下列呈现约束限定到 .usage-table:focus-visible，避免影响其他区域 */
.usage-table:focus-visible { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ box-shadow: 0 0 0 2px var(--el-color-primary-light-5); }
/* 将下列呈现约束限定到 .usage-table :deep(.usage-table-row)，避免影响其他区域 */
.usage-table :deep(.usage-table-row) { /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; }
/* 将下列呈现约束限定到 .usage-table :deep(.usage-table-row.is-keyboard-current)，避免影响其他区域 */
.usage-table :deep(.usage-table-row.is-keyboard-current) { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-row-hover); }
/* 将下列呈现约束限定到 .filter-band，避免影响其他区域 */
.filter-band { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(360px, 400px) repeat(5, minmax(150px, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .filter-band :deep(.el-date-editor－datetimerange)，避免影响其他区域 */
.filter-band :deep(.el-date-editor--datetimerange) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 400px; }
/* 将下列呈现约束限定到 .filter-band :deep(.el-select)，避免影响其他区域 */
.filter-band :deep(.el-select) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .pagination-wrap，避免影响其他区域 */
.pagination-wrap { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 12px; }
/* 将下列呈现约束限定到 .detail-grid，避免影响其他区域 */
.detail-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 190px minmax(0, 1fr); /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; }
/* 将下列呈现约束限定到 .detail-grid dt, .detail-grid dd，避免影响其他区域 */
.detail-grid dt, .detail-grid dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 11px 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-bottom: 1px solid var(--app-border-color); /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 .detail-grid dt，避免影响其他区域 */
.detail-grid dt { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .section-heading，避免影响其他区域 */
.section-heading { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 20px 0 10px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-md); }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 1100px) { /* 将下列呈现约束限定到 .filter-band，避免影响其他区域 */ .filter-band { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(3, 1fr); } /* 将下列呈现约束限定到 .filter-band :deep(.el-date-editor－datetimerange)，避免影响其他区域 */ .filter-band :deep(.el-date-editor--datetimerange) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; } }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 620px) { /* 将下列呈现约束限定到 .filter-band, .detail-grid，避免影响其他区域 */ .filter-band, .detail-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } /* 将下列呈现约束限定到 .detail-grid dt，避免影响其他区域 */ .detail-grid dt { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding-bottom: 2px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-bottom: 0; } }
</style>

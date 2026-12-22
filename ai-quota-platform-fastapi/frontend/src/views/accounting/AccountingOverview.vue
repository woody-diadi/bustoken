<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    layout="domain-page"
    :title="t('accountingOverview.title')"
    :initial-loading="initialLoading"
    :skeleton-cards="6"
    :error-message="errorMessage"
    @retry="load"
  >
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #subtitle>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <p class="freshness">{{ t('accountingOverview.separationNote') }}</p>
    </template>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <el-select v-model="layoutTemplate" class="layout-select" @change="applyTemplate">
        <!-- 向所属选择控件声明一个可选值及其展示内容；按 option in layoutOptions 重复渲染 --><el-option
          v-for="option in layoutOptions"
          :key="option.value"
          :label="option.label"
          :value="option.value"
        />
      </el-select>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="editingLayout ? Check : Edit" @click="editingLayout = !editingLayout">
        {{ editingLayout ? t('accountingOverview.layout.done') : t('accountingOverview.layout.edit') }}
      </el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 editingLayout 时显示；处理 click 事件 --><el-button v-if="editingLayout" :icon="Plus" @click="openAddWidgetDialog">
        {{ t('accountingOverview.layout.addWidget') }}
      </el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button
        :icon="Refresh"
        circle
        :aria-label="t('accountingOverview.refresh')"
        @click="load"
      />
    </template>

    <!-- 用 section 组织此区域的内容层级与展示边界 --><section :class="['filter-band', { 'has-enterprise': auth.isAdmin }]">
      <!-- 截止值直接显示并提交；整天范围使用次日零点，提示其不包含在查询内。 -->
      <el-date-picker
        v-model="range"
        type="datetimerange"
        :default-time="dateTimeRangeDefaultTime"
        :start-placeholder="t('accountingOverview.startTime')"
        :end-placeholder="t('common.endTimeExclusive')"
        :title="t('common.dateTimeRangeExclusiveHint')"
        value-format="YYYY-MM-DDTHH:mm:ssZ"
      />
      <!-- 用 small 组织此区域的内容层级与展示边界；在 businessTimezone 时显示 --><small v-if="businessTimezone">{{ t('common.businessTimezone') }}: {{ businessTimezone }} · {{ t('common.businessTimezoneRange') }}</small>
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示；绑定 enterpriseId --><LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="enterpriseId"
        :load-options="enterpriseLookup"
        :placeholder="t('accountingOverview.enterpriseId')"
      />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.project_id --><LazyRemoteSelect
        :key="`overview-project-${enterpriseId || 'all'}`"
        v-model="filters.project_id"
        :load-options="projectLookup"
        :placeholder="t('accountingOverview.projectId')"
      />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.department_id --><LazyRemoteSelect
        :key="`overview-department-${enterpriseId || 'all'}`"
        v-model="filters.department_id"
        :load-options="departmentLookup"
        :placeholder="t('accountingOverview.departmentId')"
      />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 canViewActualCost 时显示；绑定 filters.provider_id --><LazyRemoteSelect
        v-if="canViewActualCost"
        :key="`overview-provider-${enterpriseId || 'all'}`"
        v-model="filters.provider_id"
        :load-options="providerLookup"
        :placeholder="t('accountingOverview.providerId')"
      />
      <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions :search-icon="Search" :loading="loading" @search="load" @reset="resetFilters" />
    </section>

    <!-- SLA 权益独立提示，基础用量、成本与趋势仍使用原有接口。 -->
    <LicensingNotice :message="licenseGate.notice('operations.sla')" :manage="auth.isAdmin" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 slaError 时显示 --><el-alert v-if="slaError" :title="slaError" type="warning" :closable="false" show-icon />
    <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="metric-section" aria-labelledby="governance-heading">
      <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 id="governance-heading">{{ t('accountingOverview.groups.governance') }}</h2>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('accountingOverview.groups.governanceHint') }}</p>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="metric-grid">
        <!-- 用 MetricCard 组织此区域的内容层级与展示边界；按 metric in orderedMetrics 重复渲染 --><MetricCard v-for="metric in orderedMetrics" :key="metric.key" v-bind="metric" />
      </div>
    </section>

    <!-- 用 section 组织此区域的内容层级与展示边界；在 canViewActualCost 时显示 --><section v-if="canViewActualCost" class="metric-section" aria-labelledby="cost-heading">
      <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 id="cost-heading">{{ t('accountingOverview.groups.actualCost') }}</h2>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('accountingOverview.groups.actualCostHint') }}</p>
      <!-- 用 EmptyState 组织此区域的内容层级与展示边界；在 !actualCostGroups.length 时显示 --><EmptyState
        v-if="!actualCostGroups.length"
        compact
        :description="t('accountingOverview.cost.empty')"
      />
      <!-- 用 article 组织此区域的内容层级与展示边界；按 group in actualCostGroups 重复渲染 --><article v-for="group in actualCostGroups" :key="group.currency" class="currency-group">
        <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ group.currency }}</h3>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="metric-grid cost-grid">
          <!-- 用 MetricCard 组织此区域的内容层级与展示边界；按 metric in group.metrics 重复渲染 --><MetricCard v-for="metric in group.metrics" :key="metric.key" v-bind="metric" />
        </div>
      </article>
    </section>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
      v-else
      type="info"
      :closable="false"
      :title="t('accountingOverview.cost.redacted')"
      show-icon
    />

    <!-- 用 draggable 组织此区域的内容层级与展示边界；绑定 widgets；处理 end 事件 --><draggable
      v-model="widgets"
      item-key="id"
      :disabled="!editingLayout"
      :class="['content-grid', { 'is-editing': editingLayout }]"
      @end="persistLayout"
    >
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #item="{ element }">
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <div class="widget-shell">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 editingLayout 时显示；处理 click 事件 --><el-button
            v-if="editingLayout"
            class="widget-remove"
            :icon="Close"
            circle
            type="danger"
            plain
            :aria-label="t('accountingOverview.layout.removeWidget')"
            @click="removeWidget(element.id)"
          />
          <!-- 用 div 组织此区域的内容层级与展示边界；在 element.type === 'trend' 时显示 --><div v-if="element.type === 'trend'" class="trend-shell">
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；在 trendMode === 'actual_cost' 时显示；绑定 trendCurrency --><el-select
              v-if="trendMode === 'actual_cost'"
              v-model="trendCurrency"
              class="currency-select"
              :placeholder="t('accountingOverview.cost.currency')"
            >
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 currency in costCurrencies 重复渲染 --><el-option v-for="currency in costCurrencies" :key="currency" :value="currency" />
            </el-select>
            <!-- 用 TrendChart 组织此区域的内容层级与展示边界；处理 update:mode 事件；处理 update:granularity 事件 --><TrendChart
              :title="t('accountingOverview.trendTitle')"
              :data="chartData"
              :mode="trendMode"
              :mode-options="trendOptions"
              :granularity="granularity"
              :granularity-options="granularityOptions"
              :comparison-label="t('accountingOverview.comparison.previousPeriod')"
              @update:mode="setTrendMode"
              @update:granularity="setGranularity"
            />
          </div>
          <!-- 用 DeptCompare 组织此区域的内容层级与展示边界 --><DeptCompare v-else :title="t('accountingOverview.qualityTitle')" :items="qualityItems" />
        </div>
      </template>
    </draggable>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 addDialog --><el-dialog v-model="addDialog" :title="t('accountingOverview.layout.addWidget')" width="460px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('accountingOverview.layout.widgetType')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 widgetDraft.type --><el-select v-model="widgetDraft.type">
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('accountingOverview.layout.trendWidget')" value="trend" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('accountingOverview.layout.qualityWidget')" value="quality" />
          </el-select>
        </el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button @click="addDialog = false">{{ t('common.cancel') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="addWidget">{{ t('common.add') }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// Server business calendars define default report periods, independent of the browser.
import { useBusinessRange } from '../../composables/useBusinessRange'
/**
 * 用量看板：指标卡、趋势图、质量对比，布局可拖拽并防抖写回用户偏好。
 * 治理用量与实际成本分开展示，不可混加。依赖 accounting API 与 useEnterpriseScope。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Check, Close, Edit, Plus, Refresh, Search } from '@element-plus/icons-vue'
// 复用 vuedraggable 的正式接口，避免在本模块复制其实现
import draggable from 'vuedraggable'
// 复用 ../../api/accounting 的正式接口，避免在本模块复制其实现
import { accounting } from '../../api/accounting'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { errorStatus, formatDecimal } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 总览只对附加 SLA 指标观察商业权益，基础数据不依赖此状态。
import LicensingNotice from '../../components/LicensingNotice.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/dashboard/widgets/DeptCompare.vue 的正式接口，避免在本模块复制其实现
import DeptCompare from '../../components/dashboard/widgets/DeptCompare.vue'
// 复用 ../../components/dashboard/widgets/MetricCard.vue 的正式接口，避免在本模块复制其实现
import MetricCard from '../../components/dashboard/widgets/MetricCard.vue'
// 复用 ../../components/dashboard/widgets/TrendChart.vue 的正式接口，避免在本模块复制其实现
import TrendChart from '../../components/dashboard/widgets/TrendChart.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../composables/useLicensingCapabilities 的正式接口，避免在本模块复制其实现
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { createDateTimeRangeDefaultTime, createTodayDateTimeRange, formatTimeBucket } from '../../utils/dateTime'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { formatNumber } from '../../utils/display'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const STORAGE_KEY = 'accounting-dashboard-layout-v3'
/** 处理 defaultWidgets 相关的页面状态与交互。 */
const defaultWidgets = () => [
  { id: 'trend', type: 'trend' },
  { id: 'quality', type: 'quality' }
]
// 初始化或更新当前状态，供后续渲染和交互使用。
const templates = {
  overview: {
    metricOrder: ['requests', 'successRate', 'totalTokens', 'quotaEq', 'keyUtilization', 'activeUsers'],
    trendMode: 'requests'
  },
  cost: {
    metricOrder: ['quotaEq', 'requests', 'totalTokens', 'keyUtilization', 'successRate', 'activeUsers'],
    trendMode: 'actual_cost'
  },
  usage: {
    metricOrder: ['totalTokens', 'quotaEq', 'requests', 'activeUsers', 'successRate', 'keyUtilization'],
    trendMode: 'quota_eq'
  }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const metricKeys = templates.overview.metricOrder
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendModes = new Set(['requests', 'tokens', 'quota_eq', 'actual_cost'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const granularities = new Set(['hour', 'day'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const widgetTypes = new Set(['trend', 'quality'])

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 后端仍负责准入；浏览器快照只控制 SLA 指标是否尝试加载。
const licenseGate = useLicensingCapabilities()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t, locale } = useI18n()
// 依赖角色：实际成本仅管理/企业主/财务/运营可见
const canViewActualCost = computed(() => (
  auth.isAdmin || auth.isEnterpriseOwner || auth.isFinanceAdmin || auth.isOperationsAdmin
))
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const initialLoading = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 用量接口按左闭右开过滤，自然日默认截止为次日零点。
const { range, businessTimezone, ensureBusinessRange, resetBusinessRange } = useBusinessRange(() => enterpriseId.value)
// 日期选择默认到零点，截止日期和精确时间均以用户可见值为准。
const dateTimeRangeDefaultTime = createDateTimeRangeDefaultTime({ endExclusive: true })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { enterpriseId, resetEnterprise } = useEnterpriseScope(auth, t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ project_id: null, department_id: null, provider_id: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const overview = reactive({})
// 初始化或更新当前状态，供后续渲染和交互使用。
const sla = reactive({})
// 未加载或失效的 SLA 不应被渲染为零成功率。
const slaReady = ref(false)
// 将 slaError 纳入响应式状态，使界面跟随其变化更新
const slaError = ref('')
// 保存 slaGeneration 的阶段状态，供 AccountingOverview 后续判断与输出使用
let slaGeneration = 0
// 初始化或更新当前状态，供后续渲染和交互使用。
const trend = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const previousTrend = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendMode = ref('requests')
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendCurrency = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const granularity = ref('day')
// 初始化或更新当前状态，供后续渲染和交互使用。
const layoutTemplate = ref('overview')
// 初始化或更新当前状态，供后续渲染和交互使用。
const metricOrder = ref([...templates.overview.metricOrder])
// 初始化或更新当前状态，供后续渲染和交互使用。
const widgets = ref(defaultWidgets())
// 初始化或更新当前状态，供后续渲染和交互使用。
const editingLayout = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const addDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const widgetDraft = reactive({ type: 'trend' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const PREFERENCE_SAVE_DEBOUNCE_MS = 400
// 初始化或更新当前状态，供后续渲染和交互使用。
let preferenceSaveQueue = Promise.resolve()
// 初始化或更新当前状态，供后续渲染和交互使用。
let preferenceSaveTimer = null
// 初始化或更新当前状态，供后续渲染和交互使用。
let pendingPreferenceLayout = null

// 初始化或更新当前状态，供后续渲染和交互使用。
const governance = computed(() => overview.governance_usage || {})
// 初始化或更新当前状态，供后续渲染和交互使用。
const governancePrevious = computed(() => overview.governance_usage_previous || {})
// 初始化或更新当前状态，供后续渲染和交互使用。
const quotaUtilization = computed(() => overview.quota_utilization || {})
// 初始化或更新当前状态，供后续渲染和交互使用。
const actualCostRows = computed(() => overview.actual_cost?.by_base_currency || [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const costCurrencies = computed(() => [...new Set([
  ...actualCostRows.value.map((item) => item.base_currency),
  ...trend.value.flatMap((item) => item.actual_cost_by_base_currency || [])
    .map((item) => item.base_currency)
])].filter(Boolean))

// 依赖实际成本币种：当前趋势币种不在列表里则回退
watch(costCurrencies, (currencies) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!currencies.includes(trendCurrency.value)) trendCurrency.value = currencies[0] || ''
}, { immediate: true })

// 初始化或更新当前状态，供后续渲染和交互使用。
const trendOptions = computed(() => [
  'requests',
  'tokens',
  'quota_eq',
  ...(canViewActualCost.value ? ['actual_cost'] : [])
].map((value) => ({ label: t(`accountingOverview.trend.${value}`), value })))
// 初始化或更新当前状态，供后续渲染和交互使用。
const granularityOptions = computed(() => ['hour', 'day'].map((value) => ({
  label: t(`accountingOverview.comparison.${value}`), value
})))
// 初始化或更新当前状态，供后续渲染和交互使用。
const layoutOptions = computed(() => ['overview', 'cost', 'usage'].map((value) => ({
  label: t(`accountingOverview.layout.${value}`), value
})))
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectLookup = createLookupLoader('projects', () => ({ enterprise_id: enterpriseId.value || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentLookup = createLookupLoader('departments', () => ({ enterprise_id: enterpriseId.value || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerLookup = createLookupLoader('providers', () => ({ enterprise_id: enterpriseId.value || undefined }))

// 切换企业后清空下级筛选，避免串企业 ID
watch(enterpriseId, () => Object.assign(filters, { project_id: null, department_id: null, provider_id: null }))

// 依赖时间范围/企业/筛选：统一拼看板查询参数
const params = computed(() => ({
  enterprise_id: auth.isAdmin && enterpriseId.value ? Number(enterpriseId.value) : undefined,
  start_at: range.value?.[0] || undefined,
  end_at: range.value?.[1] || undefined,
  project_id: filters.project_id || undefined,
  department_id: filters.department_id || undefined,
  provider_id: canViewActualCost.value ? filters.provider_id || undefined : undefined
}))

// 初始化或更新当前状态，供后续渲染和交互使用。
const allMetrics = computed(() => ({
  // 成功数与成功率依赖 SLA 返回值；未授权时仍显示基础请求总数。
  requests: metric('requests', governance.value.requests, governancePrevious.value.requests, number(governance.value.requests), slaReady.value && licenseGate.allowed('operations.sla') ? t('accountingOverview.metrics.successful', { count: number(sla.successes ?? 0) }) : ''),
  successRate: slaReady.value && licenseGate.allowed('operations.sla') ? metric('successRate', sla.success_rate, null, sla.success_rate == null ? t('accountingOverview.metrics.noSample') : percent(sla.success_rate), t('accountingOverview.metrics.successRateDetail')) : null,
  totalTokens: metric('totalTokens', governance.value.total_tokens, governancePrevious.value.total_tokens, number(governance.value.total_tokens), t('accountingOverview.metrics.tokensDetail', { input: number(governance.value.input_tokens), output: number(governance.value.output_tokens) })),
  quotaEq: metric('quotaEq', governance.value.quota_eq_amount, governancePrevious.value.quota_eq_amount, decimal(governance.value.quota_eq_amount, 'QUOTA-EQ'), t('accountingOverview.metrics.quotaEqDetail')),
  keyUtilization: metric('keyUtilization', quotaUtilization.value.utilization_ratio, null, percent(quotaUtilization.value.utilization_ratio), t('accountingOverview.metrics.keyUtilizationDetail', { used: decimal(quotaUtilization.value.utilized_quota_eq), credited: decimal(quotaUtilization.value.credited_quota_eq) })),
  activeUsers: metric('activeUsers', governance.value.active_users, governancePrevious.value.active_users, number(governance.value.active_users), t('accountingOverview.metrics.activeUsersDetail'))
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const orderedMetrics = computed(() => metricOrder.value.map((key) => allMetrics.value[key]).filter(Boolean))

// 初始化或更新当前状态，供后续渲染和交互使用。
const actualCostGroups = computed(() => actualCostRows.value.map((row) => ({
  currency: row.base_currency,
  metrics: [
    costMetric('recognized', row.recognized_base_cost, row.base_currency),
    costMetric('statementConfirmed', row.statement_confirmed_base_cost, row.base_currency),
    costMetric('payg', row.payg_base_cost, row.base_currency),
    countMetric('pendingSubscription', row.pending_subscription_allocation_count),
    costMetric('idle', row.subscription_idle_base_cost, row.base_currency),
    costMetric('zeroUnallocated', row.zero_quota_eq_unallocated_base_cost, row.base_currency),
    costMetric('lateVariance', row.late_allocation_variance_base_cost, row.base_currency),
    costMetric('reconciliationAdjustment', row.reconciliation_adjustment_base_cost, row.base_currency)
  ]
})))

/** 处理 trendCost 相关的页面状态与交互。 */
function trendCost(item, field) {
  // 结束当前分支并向调用方传递结果或错误。
  return item.actual_cost_by_base_currency?.find((value) => value.base_currency === trendCurrency.value)?.[field] || '0'
}
// 依赖 trend/previousTrend：组装双序列给 TrendChart
const chartData = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (trendMode.value === 'actual_cost') {
    // 结束当前分支并向调用方传递结果或错误。
    return {
      dates: trend.value.map((item) => formatTimeBucket(item.bucket)),
      series: [
        { name: t('accountingOverview.cost.recognized'), values: trend.value.map((item) => Number(trendCost(item, 'recognized_base_cost'))) },
        { name: t('accountingOverview.cost.statementConfirmed'), values: trend.value.map((item) => Number(trendCost(item, 'statement_confirmed_base_cost'))) }
      ]
    }
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const field = trendMode.value === 'quota_eq' ? 'quota_eq_amount' : trendMode.value
  // 结束当前分支并向调用方传递结果或错误。
  return {
    dates: trend.value.map((item) => formatTimeBucket(item.bucket)),
    series: [
      { name: t('accountingOverview.comparison.currentPeriod'), values: trend.value.map((item) => Number(item[field] || 0)) },
      ...(previousTrend.value.length ? [{ name: t('accountingOverview.comparison.previousSeries'), values: previousTrend.value.map((item) => Number(item[field] || 0)), dashed: true }] : [])
    ]
  }
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const qualityItems = computed(() => [
  { label: t('accountingOverview.quality.settled'), value: number(governance.value.settled_requests) },
  ...(slaReady.value ? [
    { label: t('accountingOverview.quality.failedCalls'), value: number(sla.outcome_counts?.failed) },
    { label: t('accountingOverview.quality.pendingCalls'), value: number(sla.outcome_counts?.pending) }
  ] : []),
  { label: t('accountingOverview.quality.exactUsage'), value: number(governance.value.exact_usage_requests) },
  { label: t('accountingOverview.quality.estimatedUsage'), value: number(governance.value.estimated_usage_requests), class: Number(governance.value.estimated_usage_requests || 0) > 0 ? 'warning' : '' },
  { label: t('accountingOverview.quality.activeUsers'), value: number(governance.value.active_users) },
  { label: t('accountingOverview.quality.activeProjects'), value: number(governance.value.active_projects) }
])

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => widgetDraft.type, () => undefined)

/** 处理 metric 相关的页面状态与交互。 */
function metric(key, current, previous, value, detail, inverse = false) {
  // 结束当前分支并向调用方传递结果或错误。
  return { key, label: t(`accountingOverview.metrics.${key}`), current: Number(current || 0), previous: previous == null ? null : Number(previous), value, detail, inverse }
}
/** 处理 costMetric 相关的页面状态与交互。 */
function costMetric(key, value, currency) {
  // 结束当前分支并向调用方传递结果或错误。
  return { key, label: t(`accountingOverview.cost.${key}`), current: 0, previous: null, value: decimal(value, currency), detail: t(`accountingOverview.cost.${key}Hint`) }
}
/** 处理 countMetric 相关的页面状态与交互。 */
function countMetric(key, value) {
  // 结束当前分支并向调用方传递结果或错误。
  return { key, label: t(`accountingOverview.cost.${key}`), current: 0, previous: null, value: number(value), detail: t(`accountingOverview.cost.${key}Hint`) }
}
/** 处理 number 相关的页面状态与交互。 */
function number(value) { return formatNumber(Number(value || 0), locale.value === 'en' ? 'en-US' : 'zh-CN') }
/** 处理 decimal 相关的页面状态与交互。 */
function decimal(value, unit = '') { return `${formatDecimal(String(value ?? '0'), 6) || '0'}${unit ? ` ${unit}` : ''}` }
/** 处理 percent 相关的页面状态与交互。 */
function percent(value) { return `${(Number(value || 0) * 100).toFixed(1)}%` }

// 每次权益或账号变更都撤回 SLA 值，迟到响应不能填回旧指标。
function clearSla() {
  // 逐项处理 Object、keys、sla，限定本轮处理的输入范围
  for (const key of Object.keys(sla)) delete sla[key]
  // 同步 slaReady.value 的阶段状态，使后续读取反映本次处理结果
  slaReady.value = false
  // 同步 slaError.value 的阶段状态，使后续读取反映本次处理结果
  slaError.value = ''
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [auth.token, auth.user?.id, licenseGate.allowed('operations.sla')], () => {
  // 同步 slaGeneration 的阶段状态，使后续读取反映本次处理结果
  slaGeneration += 1
  loading.value = false
  clearSla()
}, { immediate: true, flush: 'sync' })

/** 附加 SLA 加载失败只影响附加指标，不让基础看板整体报错。 */
async function loadSla(query, generation) {
  // 通过 clearSla 完成 AccountingOverview 此阶段的边界操作
  clearSla()
  // 初始化和自动刷新都必须取得本次检查结果，不能复用并发检查前的旧授权。
  if (!await licenseGate.ensure('operations.sla') || generation !== slaGeneration) return
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 accounting.sla 准备 serviceLevel，供后续状态判断或输出复用
    const serviceLevel = await accounting.sla(query)
    // 根据 generation、slaGeneration、licenseGate、allowed 区分处理路径，只推进当前适用的逻辑
    if (generation !== slaGeneration || !licenseGate.allowed('operations.sla')) return
    // 通过 Object.assign 完成 AccountingOverview 此阶段的边界操作
    Object.assign(sla, serviceLevel)
    // 同步 slaReady.value 的阶段状态，使后续读取反映本次处理结果
    slaReady.value = true
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 当前后台拒绝后重新观察权益；非准入错误保留局部错误提示。
    if (generation !== slaGeneration) return
    // 根据 errorStatus、error 区分处理路径，只推进当前适用的逻辑
    if (errorStatus(error) === 403) { await licenseGate.refresh(); return }
    // 同步 slaError.value 的阶段状态，使后续读取反映本次处理结果
    slaError.value = getErrorMessage(error, t('common.loadFailedDescription'))
  }
}

/** 先恢复社区基础数据，再尝试独立的 SLA 附加查询。 */
async function load() {
  const generation = ++slaGeneration
  clearSla()
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // Never query with empty or stale enterprise-day boundaries.
    if (!await ensureBusinessRange() || generation !== slaGeneration) return
    // 单次请求固定筛选快照，SLA 拒绝不会丢掉已成功返回的基础事实。
    const query = { ...params.value }
    // 经 Promise.all 准备 [summary, series]，供后续状态判断或输出复用
    const [summary, series] = await Promise.all([
      accounting.overview(query),
      accounting.trend({ ...query, granularity: granularity.value })
    ])
    // 通过 Object.assign 完成 AccountingOverview 此阶段的边界操作
    if (generation !== slaGeneration) return
    Object.assign(overview, summary)
    // 同步 trend.value 的阶段状态，使后续读取反映本次处理结果
    trend.value = series.items || []
    // 同步 previousTrend.value 的阶段状态，使后续读取反映本次处理结果
    previousTrend.value = series.previous_items || []
    // 通过 loadSla 完成 AccountingOverview 此阶段的边界操作
    await loadSla(query, generation)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    if (generation === slaGeneration) errorMessage.value = getErrorMessage(error, t('common.loadFailedDescription'))
  } finally {
    if (generation === slaGeneration) loading.value = false
    // 同步 initialLoading.value 的阶段状态，使后续读取反映本次处理结果
    initialLoading.value = false
  }
}
/** 处理 resetFilters 相关的页面状态与交互。 */
function resetFilters() {
  // 通过 resetEnterprise 完成 AccountingOverview 此阶段的边界操作
  resetEnterprise()
  // 重置与首次打开使用同一半开自然日范围。
  resetBusinessRange()
  // 通过 Object.assign 完成 AccountingOverview 此阶段的边界操作
  Object.assign(filters, { project_id: null, department_id: null, provider_id: null })
  // 通过 load 完成 AccountingOverview 此阶段的边界操作
  load()
}
/** 处理 applyTemplate 相关的页面状态与交互。 */
function applyTemplate(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const template = templates[value] || templates.overview
  // 同步 metricOrder.value 的阶段状态，使后续读取反映本次处理结果
  metricOrder.value = [...template.metricOrder]
  // 同步 trendMode.value 的阶段状态，使后续读取反映本次处理结果
  trendMode.value = template.trendMode === 'actual_cost' && !canViewActualCost.value ? 'quota_eq' : template.trendMode
  // 同步 widgets.value 的阶段状态，使后续读取反映本次处理结果
  widgets.value = defaultWidgets()
  // 通过 persistLayout 完成 AccountingOverview 此阶段的边界操作
  persistLayout()
}
/** 处理 setTrendMode 相关的页面状态与交互。 */
function setTrendMode(value) { trendMode.value = value; persistLayout() }
/** 处理 setGranularity 相关的页面状态与交互。 */
function setGranularity(value) { granularity.value = value; persistLayout(); load() }
/** 处理 removeWidget 相关的页面状态与交互。 */
function removeWidget(id) { widgets.value = widgets.value.filter((item) => item.id !== id); persistLayout() }
/** 处理 openAddWidgetDialog 相关的页面状态与交互。 */
function openAddWidgetDialog() { widgetDraft.type = 'trend'; addDialog.value = true }
/** 处理 addWidget 相关的页面状态与交互。 */
function addWidget() {
  // 经 widgets.value.push 累积本轮成员，让后续处理使用完整列表
  widgets.value.push({ id: `${widgetDraft.type}-${Date.now()}`, type: widgetDraft.type })
  // 同步 addDialog.value 的阶段状态，使后续读取反映本次处理结果
  addDialog.value = false
  // 通过 persistLayout 完成 AccountingOverview 此阶段的边界操作
  persistLayout()
}
/** 处理 storageKey 相关的页面状态与交互。 */
function storageKey() { return `${STORAGE_KEY}:${auth.user?.id || 'anonymous'}` }
/** 处理 layoutValue 相关的页面状态与交互。 */
function layoutValue() {
  // 结束当前分支并向调用方传递结果或错误。
  return { template: layoutTemplate.value, metricOrder: metricOrder.value, trendMode: trendMode.value, granularity: granularity.value, widgets: widgets.value }
}
/** 处理 normalizeLayout 相关的页面状态与交互。 */
function normalizeLayout(saved) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const template = Object.hasOwn(templates, saved.template) ? saved.template : 'overview'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const savedOrder = Array.isArray(saved.metricOrder) ? saved.metricOrder : templates[template].metricOrder
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const normalizedMetricOrder = [...new Set([...savedOrder.filter((key) => metricKeys.includes(key)), ...metricKeys])]
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const normalizedWidgets = (Array.isArray(saved.widgets) ? saved.widgets : defaultWidgets())
    .filter((widget) => widget && widgetTypes.has(widget.type))
    .map((widget, index) => ({ id: String(widget.id || `${widget.type}-${index}`), type: widget.type }))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let savedTrendMode = saved.trendMode
  // 根据当前状态选择对应的界面或交互分支。
  if (!trendModes.has(savedTrendMode)) savedTrendMode = templates[template].trendMode
  // 根据当前状态选择对应的界面或交互分支。
  if (savedTrendMode === 'actual_cost' && !canViewActualCost.value) savedTrendMode = 'quota_eq'
  // 结束当前分支并向调用方传递结果或错误。
  return { template, metricOrder: normalizedMetricOrder, trendMode: savedTrendMode, granularity: granularities.has(saved.granularity) ? saved.granularity : 'day', widgets: normalizedWidgets }
}
/** 处理 applyLayout 相关的页面状态与交互。 */
function applyLayout(layout) {
  // 同步 layoutTemplate.value 的阶段状态，使后续读取反映本次处理结果
  layoutTemplate.value = layout.template
  // 同步 metricOrder.value 的阶段状态，使后续读取反映本次处理结果
  metricOrder.value = layout.metricOrder
  // 同步 trendMode.value 的阶段状态，使后续读取反映本次处理结果
  trendMode.value = layout.trendMode
  // 同步 granularity.value 的阶段状态，使后续读取反映本次处理结果
  granularity.value = layout.granularity
  // 同步 widgets.value 的阶段状态，使后续读取反映本次处理结果
  widgets.value = layout.widgets
}
/** 处理 writeLocalLayout 相关的页面状态与交互。 */
function writeLocalLayout(layout) { localStorage.setItem(storageKey(), JSON.stringify(layout)) }
/** 处理 readLocalLayout 相关的页面状态与交互。 */
function readLocalLayout() {
  // 统一处理异步操作失败和资源收尾。
  try { return JSON.parse(localStorage.getItem(storageKey()) || 'null') } catch { localStorage.removeItem(storageKey()); return null }
}
// 偏好保存串行排队，避免拖拽连发打乱顺序
function enqueuePreferenceSave(layout) { preferenceSaveQueue = preferenceSaveQueue.then(() => accounting.saveDashboardPreference(layout)).catch(() => undefined) }
// 定义 flushPreferenceSave 的前端行为与交互边界。
function flushPreferenceSave() {
  // 根据当前状态选择对应的界面或交互分支。
  if (preferenceSaveTimer !== null) window.clearTimeout(preferenceSaveTimer)
  // 同步 preferenceSaveTimer 的阶段状态，使后续读取反映本次处理结果
  preferenceSaveTimer = null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const layout = pendingPreferenceLayout
  // 同步 pendingPreferenceLayout 的阶段状态，使后续读取反映本次处理结果
  pendingPreferenceLayout = null
  // 根据当前状态选择对应的界面或交互分支。
  if (layout) enqueuePreferenceSave(layout)
}
/** 处理 persistLayout 相关的页面状态与交互。 */
function persistLayout() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const layout = layoutValue()
  // 通过 writeLocalLayout 完成 AccountingOverview 此阶段的边界操作
  writeLocalLayout(layout)
  // 同步 pendingPreferenceLayout 的阶段状态，使后续读取反映本次处理结果
  pendingPreferenceLayout = layout
  // 根据当前状态选择对应的界面或交互分支。
  if (preferenceSaveTimer !== null) window.clearTimeout(preferenceSaveTimer)
  // 拖拽布局防抖后再写后端偏好
  preferenceSaveTimer = window.setTimeout(flushPreferenceSave, PREFERENCE_SAVE_DEBOUNCE_MS)
}
// 定义 restoreLayout 的前端行为与交互边界。
async function restoreLayout() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const localLayout = normalizeLayout(readLocalLayout())
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let saved = localLayout
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const remote = await accounting.dashboardPreference()
    // 同步 saved 的阶段状态，使后续读取反映本次处理结果
    saved = normalizeLayout(remote?.value) || localLayout
  } catch { /* local preference remains available offline */ }
  // 根据当前状态选择对应的界面或交互分支。
  if (saved) { applyLayout(saved); writeLocalLayout(saved) }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => { await restoreLayout(); await load() })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(flushPreferenceSave)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.freshness { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 5px 0 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-sm); }
/* 将下列呈现约束限定到 .layout-select，避免影响其他区域 */
.layout-select { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 132px; }
/* 将下列呈现约束限定到 .filter-band，避免影响其他区域 */
.filter-band { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(360px, 400px) repeat(3, minmax(150px, 1fr)) auto; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .filter-band.has-enterprise，避免影响其他区域 */
.filter-band.has-enterprise { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(360px, 400px) repeat(4, minmax(150px, 1fr)) auto; }
/* 将下列呈现约束限定到 .filter-band :deep(.el-date-editor－datetimerange)，避免影响其他区域 */
.filter-band :deep(.el-date-editor--datetimerange) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 400px; }
/* 将下列呈现约束限定到 .filter-band :deep(.el-select)，避免影响其他区域 */
.filter-band :deep(.el-select) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .metric-section，避免影响其他区域 */
.metric-section { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; }
/* 将下列呈现约束限定到 .metric-section h2, .currency-group h3，避免影响其他区域 */
.metric-section h2, .currency-group h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; }
/* 将下列呈现约束限定到 .metric-section > p，避免影响其他区域 */
.metric-section > p { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: -4px 0 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .currency-group，避免影响其他区域 */
.currency-group { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; }
/* 将下列呈现约束限定到 .metric-grid，避免影响其他区域 */
.metric-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(6, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-sm); }
/* 将下列呈现约束限定到 .cost-grid，避免影响其他区域 */
.cost-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(4, minmax(0, 1fr)); }
/* 将下列呈现约束限定到 .content-grid，避免影响其他区域 */
.content-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(0, 2.2fr) minmax(260px, .8fr); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 14px; }
/* 将下列呈现约束限定到 .content-grid.is-editing .widget-shell，避免影响其他区域 */
.content-grid.is-editing .widget-shell { /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: grab; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ outline: 1px dashed var(--el-color-primary); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ outline-offset: 3px; }
/* 将下列呈现约束限定到 .widget-shell，避免影响其他区域 */
.widget-shell { /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ position: relative; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 将下列呈现约束限定到 .widget-remove，避免影响其他区域 */
.widget-remove { /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ position: absolute; /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ z-index: 3; /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ top: 8px; /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ right: 8px; }
/* 将下列呈现约束限定到 .trend-shell，避免影响其他区域 */
.trend-shell { /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ position: relative; }
/* 将下列呈现约束限定到 .currency-select，避免影响其他区域 */
.currency-select { /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ position: absolute; /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ z-index: 4; /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ right: 16px; /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ top: 58px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100px; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 1280px) { /* 将下列呈现约束限定到 .metric-grid, .cost-grid，避免影响其他区域 */ .metric-grid, .cost-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(3, 1fr); } /* 将下列呈现约束限定到 .filter-band, .filter-band.has-enterprise，避免影响其他区域 */ .filter-band, .filter-band.has-enterprise { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(3, minmax(0, 1fr)); } /* 将下列呈现约束限定到 .filter-band :deep(.el-date-editor－datetimerange)，避免影响其他区域 */ .filter-band :deep(.el-date-editor--datetimerange) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; } }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 760px) { /* 将下列呈现约束限定到 .metric-grid, .cost-grid, .content-grid, .filter-band, .filter-band.has-enterprise，避免影响其他区域 */ .metric-grid, .cost-grid, .content-grid, .filter-band, .filter-band.has-enterprise { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } /* 将下列呈现约束限定到 .currency-select，避免影响其他区域 */ .currency-select { /* 固定此元素的定位或层叠关系，使其与所属容器协调 */ position: static; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 8px; } }
</style>

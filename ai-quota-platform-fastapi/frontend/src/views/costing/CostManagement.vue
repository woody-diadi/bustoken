<template>
  <PageContainer
    :title="t('menu.costManagement')"
    :subtitle="t('costManagement.subtitle')"
    :initial-loading="initialLoading"
    :busy="loading"
    :error-message="errorMessage"
    @retry="loadAll"
  >
    <el-result v-if="!canRead" icon="warning" :title="c('accessDeniedTitle')" :sub-title="c('accessDeniedDescription')" />
    <template v-else>
      <el-alert v-if="isDraftOnly" class="scope-alert" type="warning" :closable="false" show-icon :title="c('draftOnlyNotice')" />
      <el-card v-if="auth.isAdmin" shadow="never" class="enterprise-card">
        <el-form inline><el-form-item :label="c('enterprise')"><LazyRemoteSelect v-model="enterpriseId" :load-options="enterpriseLookup" /></el-form-item><el-button type="primary" @click="applyEnterprise">{{ c('loadEnterpriseLedger') }}</el-button></el-form>
      </el-card>
      <el-empty v-if="!enterpriseId" :description="c('selectEnterprise')" />

      <el-tabs v-else v-model="activeTab" class="cost-tabs" @tab-change="loadActiveTab">
        <el-tab-pane :label="c('tabs.overview')" name="overview">
          <div class="metric-grid">
            <el-card shadow="never"><span>{{ c('metrics.debit') }}</span><strong>{{ formatDecimal(overview.debit_base_cost) }}</strong></el-card>
            <el-card shadow="never"><span>{{ c('metrics.credit') }}</span><strong>{{ formatDecimal(overview.credit_base_cost) }}</strong></el-card>
            <el-card shadow="never"><span>{{ c('metrics.recognized') }}</span><strong>{{ formatDecimal(overview.recognized_base_cost) }}</strong></el-card>
          </div>
          <el-alert type="info" :closable="false" show-icon :title="c('notices.overview')" />
        </el-tab-pane>

        <el-tab-pane :label="c('tabs.versions')" name="versions">
          <div class="toolbar account-toolbar">
            <LazyRemoteSelect :key="`cost-account-${enterpriseId}`" v-model="selectedAccountId" :load-options="accountLookup" :selected-options="selectedAccountOptions" :placeholder="c('fields.selectProviderAccount')" @change="handleAccountChange" />
            <el-button v-if="canDraft && hasSelectedAccount" type="primary" :icon="Plus" @click="openCostVersionDialog">{{ c('actions.createVersion') }}</el-button>
          </div>
          <el-table :data="costVersions" border>
            <el-table-column prop="provider_account_id" :label="c('columns.account')" width="110" />
            <el-table-column prop="version_no" :label="c('columns.version')" width="80" />
            <el-table-column prop="cost_mode" :label="c('columns.mode')" width="120" />
            <el-table-column prop="pricing_strategy" :label="c('columns.strategy')" min-width="170" />
            <el-table-column prop="settlement_currency" :label="c('columns.settlementCurrency')" width="110" />
            <el-table-column :label="c('columns.effectivePeriod')" min-width="260"><template #default="{ row }"><DateTimeText :value="row.effective_from" /> → <DateTimeText :value="row.effective_to" empty-value="∞" /></template></el-table-column>
            <el-table-column :label="t('common.status')" width="110"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column>
            <el-table-column prop="approved_by_user_id" :label="c('columns.approver')" width="100"><template #default="{ row }">{{ row.approved_by_user_id ? `#${row.approved_by_user_id}` : '-' }}</template></el-table-column>
            <el-table-column :label="t('common.operation')" width="230" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openCostVersionDetail(row)">{{ c('actions.details') }}</el-button><el-button v-if="canDraft && row.status === 'draft' && row.pricing_strategy === 'dimension_rates'" link type="primary" @click="openCostRateDialog(row)">{{ c('actions.addRate') }}</el-button><el-button v-if="canPublish && row.status === 'draft'" link type="success" @click="publishCostVersion(row)">{{ c('actions.publish') }}</el-button><span v-if="row.status !== 'draft'" class="history-label">{{ c('actions.historyReadOnly') }}</span></template></el-table-column>
          </el-table>
          <AppPagination v-model:page="pages.versions.page" v-model:page-size="pages.versions.pageSize" :total="pages.versions.total" @change="loadCostVersions" />
        </el-tab-pane>

        <el-tab-pane :label="c('tabs.fx')" name="fx">
          <div class="toolbar"><span>{{ c('notices.fx') }}</span><el-button v-if="canDraft" type="primary" :icon="Plus" @click="openFxDialog">{{ c('actions.createFxDraft') }}</el-button></div>
          <el-table :data="fxVersions" border><el-table-column prop="version_no" :label="c('columns.version')" width="80" /><el-table-column :label="c('columns.currencyPair')" width="130"><template #default="{ row }">{{ row.from_currency }}/{{ row.to_currency }}</template></el-table-column><el-table-column :label="c('columns.rate')" min-width="130"><template #default="{ row }">{{ formatDecimal(row.rate) }}</template></el-table-column><el-table-column prop="source_type" :label="c('columns.source')" width="160" /><el-table-column prop="source_reference" :label="c('columns.sourceReference')" min-width="180" /><el-table-column :label="c('columns.effectivePeriod')" min-width="260"><template #default="{ row }"><DateTimeText :value="row.effective_from" /> → <DateTimeText :value="row.effective_to" empty-value="∞" /></template></el-table-column><el-table-column :label="t('common.status')" width="110"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column><el-table-column :label="t('common.operation')" width="130"><template #default="{ row }"><el-button v-if="canPublish && row.status === 'draft'" link type="success" @click="publishFx(row)">{{ c('actions.publish') }}</el-button><span v-else class="history-label">{{ c('actions.readOnly') }}</span></template></el-table-column></el-table>
          <AppPagination v-model:page="pages.fx.page" v-model:page-size="pages.fx.pageSize" :total="pages.fx.total" @change="loadFx" />
        </el-tab-pane>

        <el-tab-pane :label="c('tabs.cycles')" name="cycles">
          <el-alert type="info" :closable="false" show-icon :title="c('notices.cycles')" class="scope-alert" />
          <el-table :data="cycles" border>
            <el-table-column prop="id" :label="c('fields.cycle')" width="90" /><el-table-column prop="provider_account_id" :label="c('columns.account')" width="90" /><el-table-column :label="c('columns.period')" min-width="260"><template #default="{ row }"><DateTimeText :value="row.period_start" /> → <DateTimeText :value="row.period_end" /></template></el-table-column><el-table-column :label="c('fields.grace')" min-width="170"><template #default="{ row }"><DateTimeText :value="row.late_arrival_grace_until" /></template></el-table-column><el-table-column prop="close_usage_cutoff_id" :label="c('fields.usageCutoff')" width="110" /><el-table-column prop="close_cursor_usage_record_id" :label="c('fields.cursor')" width="100" /><el-table-column prop="unresolved_attempt_count_at_close" :label="c('columns.unresolvedAttempts')" width="130" /><el-table-column :label="c('columns.controlTotal')" min-width="260"><template #default="{ row }"><div>{{ formatDecimal(row.allocated_base_cost) }} {{ c('control.allocated') }} + {{ formatDecimal(row.idle_base_cost) }} {{ c('control.idle') }} / {{ formatDecimal(row.base_fee_amount) }}</div><el-tag size="small" :type="controlTotalTagType(row)">{{ controlTotalLabel(row) }}</el-tag></template></el-table-column><el-table-column :label="t('common.status')" width="100"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column><el-table-column :label="t('common.operation')" width="120"><template #default="{ row }"><el-button v-if="canPublish && ['ready','closing'].includes(row.status)" link type="success" @click="closeCycle(row)">{{ c('actions.closeCycle') }}</el-button><el-button v-if="canPublish && row.status === 'failed'" link type="warning" @click="retryCycle(row)">{{ c('actions.retry') }}</el-button></template></el-table-column>
          </el-table>
          <AppPagination v-model:page="pages.cycles.page" v-model:page-size="pages.cycles.pageSize" :total="pages.cycles.total" @change="loadCycles" />
          <el-divider content-position="left">{{ c('columns.recognitionAmount') }}</el-divider>
          <el-table :data="costPeriods" border><el-table-column prop="subscription_cycle_id" :label="c('fields.cycle')" width="90" /><el-table-column prop="period_no" :label="c('fields.costPeriod')" width="100" /><el-table-column :label="c('columns.period')" min-width="260"><template #default="{ row }"><DateTimeText :value="row.period_start" /> → <DateTimeText :value="row.period_end" /></template></el-table-column><el-table-column :label="c('columns.recognitionAmount')" min-width="150"><template #default="{ row }">{{ formatDecimal(row.recognition_base_amount) }} {{ row.settlement_currency }}</template></el-table-column><el-table-column label="QUOTA-EQ" min-width="130"><template #default="{ row }">{{ formatDecimal(row.total_usage_quota_eq) }}</template></el-table-column><el-table-column prop="close_usage_cutoff_id" :label="c('fields.usageCutoff')" width="100" /><el-table-column prop="close_cursor_usage_record_id" :label="c('fields.cursor')" width="100" /><el-table-column :label="t('common.status')" width="100"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column></el-table>
          <AppPagination v-model:page="pages.periods.page" v-model:page-size="pages.periods.pageSize" :total="pages.periods.total" @change="loadPeriods" />
        </el-tab-pane>

        <el-tab-pane :label="c('tabs.budgets')" name="budgets">
          <div class="toolbar"><span>{{ c('notices.budgets') }}</span><el-button v-if="canDraft" type="primary" :icon="Plus" @click="openBudgetDialog">{{ c('actions.createBudgetDraft') }}</el-button></div>
          <el-table :data="budgets" border><el-table-column prop="scope_key" :label="c('columns.scope')" min-width="160" /><el-table-column :label="c('columns.period')" min-width="260"><template #default="{ row }"><DateTimeText :value="row.period_start" /> → <DateTimeText :value="row.period_end" /></template></el-table-column><el-table-column :label="c('columns.plannedAmount')" min-width="140"><template #default="{ row }">{{ formatDecimal(row.planned_amount) }} {{ row.base_currency }}</template></el-table-column><el-table-column :label="c('columns.warningRatio')" min-width="225">
            <template #default="{ row }">
              <strong>{{ c(`warnings.${row.warning_source}`) }}</strong>
              <span v-if="row.warning_source === 'budget'"> {{ formatDecimal(row.warning_ratio) }}</span>
              <div v-for="item in row.effective_warnings" :key="item.policy">
                {{ item.policy }} · {{ item.threshold_percent == null ? c('warnings.zero') : warningLabel(item) }}
              </div>
              <small v-if="!row.effective_warnings?.length">{{ c('warnings.inactive') }}</small>
              <div v-if="canPublish && row.status !== 'closed' && row.warning_source === 'unconfirmed'">
                <el-button link @click="confirmWarning(row, 'template')">{{ c('warnings.template') }}</el-button>
                <el-button link @click="confirmWarning(row, 'budget')">{{ c('warnings.useSaved') }}</el-button>
              </div>
            </template>
          </el-table-column><el-table-column :label="t('common.status')" width="100"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column><el-table-column prop="approved_by_user_id" :label="c('columns.approver')" width="100"><template #default="{ row }">{{ row.approved_by_user_id ? `#${row.approved_by_user_id}` : '-' }}</template></el-table-column><el-table-column :label="t('common.operation')" width="170"><template #default="{ row }"><el-button v-if="canPublish && row.status === 'draft'" link type="success" @click="approveBudget(row)">{{ c('actions.approve') }}</el-button><el-button v-if="canPublish && row.status === 'active'" link type="warning" @click="closeBudget(row)">{{ c('actions.close') }}</el-button><span v-if="row.status === 'closed'" class="history-label">{{ c('actions.historyReadOnly') }}</span></template></el-table-column></el-table>
          <AppPagination v-model:page="pages.budgets.page" v-model:page-size="pages.budgets.pageSize" :total="pages.budgets.total" @change="loadBudgets" />
        </el-tab-pane>

        <el-tab-pane :label="c('tabs.ledger')" name="ledger">
          <el-alert type="info" :closable="false" show-icon :title="c('notices.ledger')" class="scope-alert" />
          <el-table :data="costEntries" border><el-table-column prop="entry_id" :label="c('fields.entry')" min-width="170" /><el-table-column prop="entry_type" :label="c('columns.type')" min-width="190" /><el-table-column prop="provider_account_id" :label="c('columns.account')" width="90" /><el-table-column prop="direction" :label="c('columns.direction')" width="90" /><el-table-column label="QUOTA-EQ" min-width="120"><template #default="{ row }">{{ formatDecimal(row.quota_eq_amount) || '-' }}</template></el-table-column><el-table-column :label="c('columns.settlementAmount')" min-width="140"><template #default="{ row }">{{ formatDecimal(row.settlement_amount) }} {{ row.settlement_currency }}</template></el-table-column><el-table-column :label="c('columns.baseAmount')" min-width="140"><template #default="{ row }">{{ formatDecimal(row.base_amount) }} {{ row.base_currency }}</template></el-table-column><el-table-column prop="recognition_basis" :label="c('columns.recognitionBasis')" min-width="180" /><el-table-column :label="c('columns.occurredAt')" min-width="180"><template #default="{ row }"><DateTimeText :value="row.occurred_at" /></template></el-table-column></el-table>
          <AppPagination v-model:page="pages.ledger.page" v-model:page-size="pages.ledger.pageSize" :total="pages.ledger.total" @change="loadLedger" />
        </el-tab-pane>
      </el-tabs>
    </template>
  </PageContainer>

  <el-drawer v-model="versionDrawer" :title="c('drawers.version')" size="720px"><el-descriptions v-if="selectedVersion" :column="2" border><el-descriptions-item v-for="field in versionDetailFields" :key="field" :label="field">{{ selectedVersion[field] ?? '-' }}</el-descriptions-item></el-descriptions><el-divider content-position="left">{{ c('drawers.rateLines') }}</el-divider><el-table :data="costRateLines" border><el-table-column prop="provider_model_id" :label="c('fields.providerModel')" width="130" /><el-table-column prop="service_tier" :label="c('columns.tier')" width="100" /><el-table-column prop="usage_dimension" :label="c('columns.dimension')" min-width="130" /><el-table-column prop="quantity_unit" :label="c('columns.unit')" width="90" /><el-table-column :label="c('fields.unitSize')" min-width="120"><template #default="{ row }">{{ formatDecimal(row.unit_size) }}</template></el-table-column><el-table-column :label="c('columns.purchaseRate')" min-width="120"><template #default="{ row }">{{ formatDecimal(row.settlement_unit_rate) }}</template></el-table-column></el-table><AppPagination v-model:page="pages.costRates.page" v-model:page-size="pages.costRates.pageSize" :total="pages.costRates.total" @change="loadCostRateLines" /></el-drawer>

  <el-dialog v-model="costVersionDialog" :title="c('dialogs.version')" width="820px"><el-alert type="warning" :closable="false" :title="c('notices.versionImmutable')" class="dialog-alert" /><el-form label-position="top" class="form-grid"><el-form-item :label="c('fields.costMode')"><el-select v-model="costVersionForm.cost_mode" disabled><el-option value="payg" /></el-select></el-form-item><el-form-item :label="c('fields.pricingStrategy')"><el-select v-model="costVersionForm.pricing_strategy"><el-option v-for="item in PRICING_STRATEGIES" :key="item" :value="item" /></el-select></el-form-item><el-form-item :label="c('columns.settlementCurrency')"><el-input v-model="costVersionForm.settlement_currency" maxlength="3" /></el-form-item><el-form-item :label="c('fields.effectiveFrom')"><el-date-picker v-model="costVersionForm.effective_from" type="datetime" /></el-form-item><el-form-item :label="c('fields.effectiveToOptional')"><el-date-picker v-model="costVersionForm.effective_to" type="datetime" /></el-form-item><el-form-item :label="c('columns.formulaVersion')"><el-input v-model="costVersionForm.formula_version" /></el-form-item><el-form-item :label="c('fields.minimumCharge')"><el-input v-model="costVersionForm.minimum_charge" inputmode="decimal" /></el-form-item></el-form><template #footer><el-button @click="costVersionDialog = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="saving" @click="saveCostVersion">{{ c('actions.createDraft') }}</el-button></template></el-dialog>

  <el-dialog v-model="costRateDialog" :title="c('dialogs.rate')" width="680px"><el-form label-position="top" class="form-grid"><el-form-item :label="c('fields.providerModelOptional')"><el-input-number v-model="costRateForm.provider_model_id" :min="1" :controls="false" /></el-form-item><el-form-item :label="c('fields.serviceTier')"><el-input v-model="costRateForm.service_tier" /></el-form-item><el-form-item :label="c('fields.usageDimension')"><el-input v-model="costRateForm.usage_dimension" /></el-form-item><el-form-item :label="c('fields.quantityUnit')"><el-select v-model="costRateForm.quantity_unit"><el-option v-for="item in QUANTITY_UNITS" :key="item" :value="item" /></el-select></el-form-item><el-form-item :label="c('fields.unitSize')"><el-input v-model="costRateForm.unit_size" inputmode="decimal" /></el-form-item><el-form-item :label="c('fields.settlementUnitRate')"><el-input v-model="costRateForm.settlement_unit_rate" inputmode="decimal" /></el-form-item></el-form><template #footer><el-button @click="costRateDialog = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="saving" @click="saveCostRate">{{ c('actions.add') }}</el-button></template></el-dialog>

  <el-dialog v-model="fxDialog" :title="c('dialogs.fx')" width="650px"><el-form label-position="top" class="form-grid"><el-form-item :label="c('fields.fromCurrency')"><el-input v-model="fxForm.from_currency" maxlength="3" /></el-form-item><el-form-item :label="c('fields.toCurrency')"><el-input v-model="fxForm.to_currency" maxlength="3" /></el-form-item><el-form-item :label="c('columns.rate')"><el-input v-model="fxForm.rate" inputmode="decimal" /></el-form-item><el-form-item :label="c('fields.sourceType')"><el-select v-model="fxForm.source_type"><el-option v-for="item in FX_SOURCE_TYPES" :key="item" :value="item" /></el-select></el-form-item><el-form-item :label="c('columns.sourceReference')"><el-input v-model="fxForm.source_reference" /></el-form-item><el-form-item :label="c('fields.effectiveFrom')"><el-date-picker v-model="fxForm.effective_from" type="datetime" /></el-form-item><el-form-item :label="c('fields.effectiveToOptional')"><el-date-picker v-model="fxForm.effective_to" type="datetime" /></el-form-item></el-form><template #footer><el-button @click="fxDialog = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="saving" @click="saveFx">{{ c('actions.createDraft') }}</el-button></template></el-dialog>


  <el-dialog v-model="budgetDialog" :title="c('dialogs.budget')" width="680px"><el-form label-position="top" class="form-grid"><el-form-item :label="c('columns.scope')"><el-select v-model="budgetForm.scope_type" @change="onBudgetScopeChange"><el-option v-for="item in FINANCIAL_BUDGET_SCOPE_TYPES" :key="item" :value="item" /></el-select></el-form-item><el-form-item v-if="budgetForm.scope_type === 'department'" :label="c('fields.department')"><LazyRemoteSelect :key="`budget-department-${enterpriseId}`" v-model="budgetForm.department_id" :load-options="departmentLookup" /></el-form-item><el-form-item v-if="budgetForm.scope_type === 'project'" :label="c('fields.project')"><LazyRemoteSelect :key="`budget-project-${enterpriseId}`" v-model="budgetForm.project_id" :load-options="projectLookup" /></el-form-item><el-form-item :label="c('fields.periodStart')"><el-date-picker v-model="budgetForm.period_start" type="datetime" /></el-form-item><el-form-item :label="c('fields.periodEnd')"><el-date-picker v-model="budgetForm.period_end" type="datetime" /></el-form-item><el-form-item :label="c('columns.plannedAmount')"><el-input v-model="budgetForm.planned_amount" inputmode="decimal" /></el-form-item><el-form-item :label="c('columns.warningRatio')">
    <el-checkbox v-model="budgetForm.followTemplate">{{ c('warnings.template') }}</el-checkbox>
    <el-input v-if="!budgetForm.followTemplate" v-model="budgetForm.warning_ratio" inputmode="decimal" />
  </el-form-item></el-form><template #footer><el-button @click="budgetDialog = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="saving" @click="saveBudget">{{ c('actions.createDraft') }}</el-button></template></el-dialog>

</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { cachedOptionLoader, optionFor } from '../../utils/optionCache.js'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
/**
 * Cost and reconciliation: versions, statement imports, batches, and adjustments.
 * Uses the costing API and useEnterpriseScope; monetary values stay Decimal strings.
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Plus } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/costing 的正式接口，避免在本模块复制其实现
import { costing } from '../../api/costing'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { decimalEquals, formatDecimal, normalizeDecimalInput, normalizePage, pageParams, toUtcIsoString } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../api/types 的正式接口，避免在本模块复制其实现
import { FINANCIAL_BUDGET_SCOPE_TYPES, FX_SOURCE_TYPES, PRICING_STRATEGIES, QUANTITY_UNITS } from '../../api/types'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../finance/FinanceStatusTag.vue 的正式接口，避免在本模块复制其实现
import StatusTag from '../finance/FinanceStatusTag.vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'
// 预算保存使用专用组合校验，非法值不能进入 API 参数转换或请求。
import { financialBudgetPayload } from '../../utils/financialBudgetInput.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore(); const { t } = useI18n()
/** 处理 c 相关的页面状态与交互。 */
const c = (key, params) => t(`costManagement.${key}`, params)
// 初始化或更新当前状态，供后续渲染和交互使用。
const canRead = computed(() => ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin'].includes(auth.role))
// Publishing requires cost:manage; draft permission only changes draft data.
const canPublish = computed(() => auth.hasCapability('cost:manage'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canDraft = computed(() => canPublish.value || auth.hasCapability('cost:draft'))
// Hide publishing controls when the user only has draft permission.
const isDraftOnly = computed(() => canDraft.value && !canPublish.value)
// 初始化或更新当前状态，供后续渲染和交互使用。
const { enterpriseId, selectedScopeParams: scopeParams } = useEnterpriseScope(auth, t, {
  initialEnterpriseId: auth.isAdmin ? null : auth.enterpriseId
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeTab = ref('overview'); const initialLoading = ref(true); const loading = ref(false); const saving = ref(false); const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedAccountId = ref(null); const overview = reactive({ debit_base_cost: '0', credit_base_cost: '0', recognized_base_cost: '0' })
/** 新建版本要求选中账号；查询全部账号和已有版本行操作不依赖此筛选。 */
const hasSelectedAccount = computed(() => Boolean(selectedAccountId.value))
// 初始化或更新当前状态，供后续渲染和交互使用。
const costVersions = ref([]); const fxVersions = ref([]); const cycles = ref([]); const costPeriods = ref([]); const budgets = ref([]); const costEntries = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const pages = reactive({ versions: { page: 1, pageSize: 20, total: 0 }, costRates: { page: 1, pageSize: 20, total: 0 }, fx: { page: 1, pageSize: 20, total: 0 }, cycles: { page: 1, pageSize: 20, total: 0 }, periods: { page: 1, pageSize: 20, total: 0 }, budgets: { page: 1, pageSize: 20, total: 0 }, ledger: { page: 1, pageSize: 20, total: 0 } })
/** 为成本查询追加当前企业作用域参数。 */

/** 为成本写入载荷追加当前企业作用域字段。 */
const scopeBody = scopeParams
/** 处理 assignPage 相关的页面状态与交互。 */
function assignPage(target, payload, rows) { const result = normalizePage(payload); rows.value = result.items; if (target) target.total = result.total }
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountOptionCache = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const baseAccountLookup = createLookupLoader('providerAccounts', () => scopeParams({ scope: 'enterprise' }))
/** 处理 accountLookup 相关的页面状态与交互。 */
const accountLookup = cachedOptionLoader(baseAccountLookup, accountOptionCache)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedAccountOptions = computed(() => optionFor(accountOptionCache, selectedAccountId.value))
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentLookup = createLookupLoader('departments', () => scopeParams())
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectLookup = createLookupLoader('projects', () => scopeParams())
/** 处理 loadOverview 相关的页面状态与交互。 */
async function loadOverview() { Object.assign(overview, await costing.costsOverview(scopeParams())) }
/** 处理 loadCostVersions 相关的页面状态与交互。 */
async function loadCostVersions() {
  // 缺少账号筛选时保留企业范围，后端默认返回当前企业全部账号的成本版本。
  const params = scopeParams({
    ...pageParams(pages.versions),
    ...(hasSelectedAccount.value ? { account_id: selectedAccountId.value } : {})
  })
  // 统一通过企业范围列表接口查询，避免默认路径退化为单账号或跨企业查询。
  assignPage(pages.versions, await costing.allCostVersions(params), costVersions)
}
/** 账号变化后从第一页查询，避免沿用上一个账号的页码。 */
async function handleAccountChange() { pages.versions.page = 1; await loadCostVersions() }
/** 处理 loadFx 相关的页面状态与交互。 */
async function loadFx() { assignPage(pages.fx, await costing.fxRateVersions(scopeParams(pageParams(pages.fx))), fxVersions) }
/** 处理 loadCycles 相关的页面状态与交互。 */
async function loadCycles() { assignPage(pages.cycles, await costing.subscriptionBillingCycles(scopeParams(pageParams(pages.cycles))), cycles) }
/** 处理 loadPeriods 相关的页面状态与交互。 */
async function loadPeriods() { assignPage(pages.periods, await costing.subscriptionCostPeriods(scopeParams(pageParams(pages.periods))), costPeriods) }
/** 处理 loadBudgets 相关的页面状态与交互。 */
async function loadBudgets() { assignPage(pages.budgets, await costing.financialBudgetPeriods(scopeParams(pageParams(pages.budgets))), budgets) }
/** 处理 loadLedger 相关的页面状态与交互。 */
async function loadLedger() { assignPage(pages.ledger, await costing.usageCostEntries(scopeParams(pageParams(pages.ledger))), costEntries) }
/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() { if (!canRead.value || !enterpriseId.value) { initialLoading.value = false; return } loading.value = true; errorMessage.value = ''; try { await Promise.all([loadOverview(), loadFx(), loadCycles(), loadPeriods(), loadBudgets(), loadLedger()]); await loadCostVersions() } catch (error) { errorMessage.value = getErrorMessage(error, c('messages.loadFailed')) } finally { loading.value = false; initialLoading.value = false } }
/** 处理 applyEnterprise 相关的页面状态与交互。 */
async function applyEnterprise() { selectedAccountId.value = null; for (const page of Object.values(pages)) page.page = 1; await loadAll() }
/** 处理 loadActiveTab 相关的页面状态与交互。 */
async function loadActiveTab() { if (!enterpriseId.value) return; const loaders = { overview: loadOverview, versions: loadCostVersions, fx: loadFx, cycles: async () => Promise.all([loadCycles(), loadPeriods()]), budgets: loadBudgets, ledger: loadLedger }; await loaders[activeTab.value]?.() }
/** 处理 fail 相关的页面状态与交互。 */
function fail(error, fallback) { ElMessage.error(getErrorMessage(error, fallback)) }
/** 处理 required 相关的页面状态与交互。 */
function required(form, fields) { for (const field of fields) if (form[field] === null || form[field] === undefined || String(form[field]).trim() === '') throw new Error(c('messages.required', { field })) }
/** 处理同一声明中的函数：decimalAdd、convert。 */
function decimalAdd(left, right) { const values = [left, right].map(value => String(value ?? '0')); const scale = Math.max(...values.map(value => (value.split('.')[1] || '').length)); const factor = 10n ** BigInt(scale); const convert = value => { const negative = value.startsWith('-'); const raw = negative ? value.slice(1) : value; const [whole, fraction = ''] = raw.split('.'); const integer = BigInt(whole || '0') * factor + BigInt((fraction + '0'.repeat(scale)).slice(0, scale) || '0'); return negative ? -integer : integer }; const total = convert(values[0]) + convert(values[1]); const negative = total < 0n; const raw = (negative ? -total : total).toString().padStart(scale + 1, '0'); const result = scale ? `${raw.slice(0, -scale)}.${raw.slice(-scale)}` : raw; return `${negative ? '-' : ''}${result}` }
/** 处理 controlTotalMatches 相关的页面状态与交互。 */
function controlTotalMatches(row) { return decimalEquals(decimalAdd(row.allocated_base_cost, row.idle_base_cost), row.base_fee_amount) }
/** 处理 controlTotalTagType 相关的页面状态与交互。 */
function controlTotalTagType(row) { if (row.status !== 'closed') return 'warning'; return controlTotalMatches(row) ? 'success' : 'danger' }
/** 处理 controlTotalLabel 相关的页面状态与交互。 */
function controlTotalLabel(row) { if (row.status !== 'closed') return c('control.pending'); return controlTotalMatches(row) ? c('control.balanced') : c('control.unbalanced') }

// 初始化或更新当前状态，供后续渲染和交互使用。
const versionDrawer = ref(false); const selectedVersion = ref(null); const costRateLines = ref([]); const versionDetailFields = ['id','version_no','cost_mode','pricing_strategy','settlement_currency','effective_from','effective_to','formula_version','minimum_charge','subscription_fee_amount','billing_interval','billing_interval_count','billing_cycle_anchor_at','billing_timezone','recognition_method','recognition_proration_basis','status','approved_by_user_id']
// 版本和分页共用请求序号，只允许最近一次详情请求更新抽屉。
let costRateRequest = 0
/** 校验服务端行身份并复制为不可变快照，筛选变化及原始行刷新不会重定向操作。 */
function costVersionTarget(row) {
  // API 的 ID 必须为正安全整数，拒绝 null、布尔值和字符串等隐式转换。
  if (![row?.id, row?.provider_account_id, row?.enterprise_id].every(value => Number.isSafeInteger(value) && value > 0)) throw new Error(c('messages.invalidVersionTarget'))
  // 将 Object、freeze、row 交还调用方，结束本次处理路径
  return Object.freeze({ ...row })
}
/** 费率分页始终使用打开抽屉时固定的账号、版本和企业。 */
async function loadCostRateLines() {
  // 清空旧行并记录请求；保留翻页总数，避免分页组件在等待期间跳回第一页。
  const request = ++costRateRequest
  // 同步 costRateLines.value 的阶段状态，使后续读取反映本次处理结果
  costRateLines.value = []
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 costVersionTarget 准备 target，供后续状态判断或输出复用
    const target = costVersionTarget(selectedVersion.value)
    // 经 costing.costVersionRateLines 准备 payload，供后续状态判断或输出复用
    const payload = await costing.costVersionRateLines(target.provider_account_id, target.id, { ...pageParams(pages.costRates), enterprise_id: target.enterprise_id })
    // 过期成功和失败均不再影响当前详情。
    if (request === costRateRequest) assignPage(pages.costRates, payload, costRateLines)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { if (request === costRateRequest) { pages.costRates.total = 0; fail(error, c('messages.loadFailed')) } }
}
/** 校验后才打开详情；非法行不得复用上一次操作目标。 */
async function openCostVersionDetail(row) {
  // 使前一个抽屉请求失效，避免非法新目标仍保留旧内容。
  ++costRateRequest; selectedVersion.value = null; versionDrawer.value = false; costRateLines.value = []; pages.costRates.total = 0
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { selectedVersion.value = costVersionTarget(row); pages.costRates.page = 1; versionDrawer.value = true; await loadCostRateLines() }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (error) { fail(error, c('messages.loadFailed')) }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const costVersionDialog = ref(false); const costVersionForm = reactive({ cost_mode: 'payg', pricing_strategy: 'dimension_rates', settlement_currency: 'CNY', effective_from: null, effective_to: null, formula_version: 'cost-formula-v1', minimum_charge: '0' })
/** 处理 openCostVersionDialog 相关的页面状态与交互。 */
function openCostVersionDialog() { Object.assign(costVersionForm, { cost_mode: 'payg', pricing_strategy: 'dimension_rates', settlement_currency: 'CNY', effective_from: new Date(), effective_to: null, formula_version: 'cost-formula-v1', minimum_charge: '0' }); costVersionDialog.value = true }
/** 处理 saveCostVersion 相关的页面状态与交互。 */
async function saveCostVersion() { saving.value = true; try { required(costVersionForm, ['cost_mode','settlement_currency','effective_from']); const body = scopeBody({ cost_mode: 'payg', pricing_strategy: costVersionForm.pricing_strategy, settlement_currency: costVersionForm.settlement_currency.toUpperCase(), effective_from: toUtcIsoString(costVersionForm.effective_from), effective_to: costVersionForm.effective_to ? toUtcIsoString(costVersionForm.effective_to) : null, formula_version: costVersionForm.formula_version, minimum_charge: normalizeDecimalInput(costVersionForm.minimum_charge, 'minimum_charge') }); await costing.createCostVersion(selectedAccountId.value, body); costVersionDialog.value = false; await loadCostVersions(); ElMessage.success(c('messages.versionCreated')) } catch (error) { fail(error, c('messages.versionCreateFailed')) } finally { saving.value = false } }
/** 在等待发布确认前固定行身份，期间筛选或列表刷新不能改写发布目标。 */
async function publishCostVersion(row) { try { const target = costVersionTarget(row); await ElMessageBox.confirm(c('messages.publishVersionConfirm'), c('messages.confirmPublish'), { type: 'warning' }); await costing.publishCostVersion(target.provider_account_id, target.id); await loadCostVersions(); ElMessage.success(c('messages.versionPublished')) } catch (error) { if (error !== 'cancel') fail(error, c('messages.versionPublishFailed')) } }

// 初始化或更新当前状态，供后续渲染和交互使用。
const costRateDialog = ref(false); const costRateVersion = ref(null); const costRateForm = reactive({ provider_model_id: null, service_tier: 'standard', usage_dimension: '', quantity_unit: 'token', unit_size: '1000000', settlement_unit_rate: '' })
/** 打开时校验并固定加费率目标，非法行关闭弹窗并清除旧身份。 */
function openCostRateDialog(row) { costRateVersion.value = null; costRateDialog.value = false; try { costRateVersion.value = costVersionTarget(row); Object.assign(costRateForm, { provider_model_id: null, service_tier: 'standard', usage_dimension: '', quantity_unit: 'token', unit_size: '1000000', settlement_unit_rate: '' }); costRateDialog.value = true } catch (error) { fail(error, c('messages.rateAddFailed')) } }
/** 提交再次校验快照；企业范围与路径均取弹窗目标，不读取当前筛选。 */
async function saveCostRate() { saving.value = true; try { const target = costVersionTarget(costRateVersion.value); required(costRateForm, ['service_tier','usage_dimension','quantity_unit','unit_size','settlement_unit_rate']); await costing.addCostVersionRateLines(target.provider_account_id, target.id, { ...costRateForm, enterprise_id: target.enterprise_id, unit_size: normalizeDecimalInput(costRateForm.unit_size, 'unit_size'), settlement_unit_rate: normalizeDecimalInput(costRateForm.settlement_unit_rate, 'settlement_unit_rate'), band_start_quantity: null, band_end_quantity: null }); costRateDialog.value = false; await loadCostVersions(); ElMessage.success(c('messages.rateAdded')) } catch (error) { fail(error, c('messages.rateAddFailed')) } finally { saving.value = false } }

// 初始化或更新当前状态，供后续渲染和交互使用。
const fxDialog = ref(false); const fxForm = reactive({ from_currency: 'USD', to_currency: 'CNY', rate: '', source_type: 'manual', source_reference: '', effective_from: null, effective_to: null })
/** 处理 openFxDialog 相关的页面状态与交互。 */
function openFxDialog() { Object.assign(fxForm, { from_currency: 'USD', to_currency: 'CNY', rate: '', source_type: 'manual', source_reference: '', effective_from: new Date(), effective_to: null }); fxDialog.value = true }
/** 处理 saveFx 相关的页面状态与交互。 */
async function saveFx() { saving.value = true; try { required(fxForm, ['from_currency','to_currency','rate','source_type','effective_from']); await costing.createFxRateVersion(scopeBody({ ...fxForm, from_currency: fxForm.from_currency.toUpperCase(), to_currency: fxForm.to_currency.toUpperCase(), rate: normalizeDecimalInput(fxForm.rate, 'rate'), source_reference: fxForm.source_reference || null, effective_from: toUtcIsoString(fxForm.effective_from), effective_to: fxForm.effective_to ? toUtcIsoString(fxForm.effective_to) : null })); fxDialog.value = false; await loadFx(); ElMessage.success(c('messages.fxCreated')) } catch (error) { fail(error, c('messages.fxCreateFailed')) } finally { saving.value = false } }
/** 处理 publishFx 相关的页面状态与交互。 */
async function publishFx(row) { try { await ElMessageBox.confirm(c('messages.publishFxConfirm'), c('messages.confirmPublish'), { type: 'warning' }); await costing.publishFxRateVersion(row.id); await loadFx(); ElMessage.success(c('messages.fxPublished')) } catch (error) { if (error !== 'cancel') fail(error, c('messages.fxPublishFailed')) } }

/** 处理 closeCycle 相关的页面状态与交互。 */
async function closeCycle(row) { try { await ElMessageBox.confirm(c('messages.closeCycleConfirm'), c('messages.confirmClose'), { type: 'warning' }); await costing.closeSubscriptionBillingCycle(row.id); await loadCycles(); ElMessage.success(c('messages.closeSubmitted')) } catch (error) { if (error !== 'cancel') fail(error, c('messages.closeFailed')) } }
/** 处理 retryCycle 相关的页面状态与交互。 */
async function retryCycle(row) { try { await costing.retrySubscriptionBillingCycle(row.id); await loadCycles(); ElMessage.success(c('messages.retrySubmitted')) } catch (error) { fail(error, c('messages.retryFailed')) } }

// 初始化或更新当前状态，供后续渲染和交互使用。
const budgetDialog = ref(false); const budgetForm = reactive({ scope_type: 'enterprise', department_id: null, project_id: null, period_start: null, period_end: null, planned_amount: '', warning_ratio: '0.8', followTemplate: true })
/** 处理 openBudgetDialog 相关的页面状态与交互。 */
function openBudgetDialog() { Object.assign(budgetForm, { scope_type: 'enterprise', department_id: null, project_id: null, period_start: new Date(), period_end: null, planned_amount: '', warning_ratio: '0.8', followTemplate: true }); budgetDialog.value = true }
/** 切换预算范围后要求重新选择主体，避免旧的隐藏关联参与保存。 */
function onBudgetScopeChange() {
  // 隐藏字段不能带着上一个范围的关联对象继续保存，用户需重新选择当前主体。
  budgetForm.department_id = null
  // 同步 budgetForm.project_id 的阶段状态，使后续读取反映本次处理结果
  budgetForm.project_id = null
}
/** 预算字段先按后端相同规则校验，再发送不可变的当前载荷。 */
function warningLabel(item) {
  const symbols = { lt: '<', lte: '≤', gt: '>', gte: '≥', eq: '=' }
  return `${symbols[item.operator]} ${formatDecimal(item.threshold_percent)}%`
}
async function confirmWarning(row, source) {
  try {
    await ElMessageBox.confirm(c('warnings.confirm', { source: c(source === 'budget' ? 'warnings.useSaved' : 'warnings.template') }), c('columns.warningRatio'))
  } catch { return }
  await costing.confirmBudgetWarning(row.id, source)
  await loadBudgets()
}
async function saveBudget() {
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 校验函数不改写草稿；失败保持弹窗和输入，让用户修正具体字段。
    const body = scopeBody(financialBudgetPayload(budgetForm, c))
    // 通过 costing.createFinancialBudgetPeriod 完成 CostManagement 此阶段的边界操作
    await costing.createFinancialBudgetPeriod(body)
    // 同步 budgetDialog.value 的阶段状态，使后续读取反映本次处理结果
    budgetDialog.value = false
    // 通过 loadBudgets 完成 CostManagement 此阶段的边界操作
    await loadBudgets()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(c('messages.budgetCreated'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 fail 完成 CostManagement 此阶段的边界操作
    fail(error, c('messages.budgetCreateFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 校验失败、请求拒绝与成功均释放提交状态。
    saving.value = false
  }
}
/** 处理 approveBudget 相关的页面状态与交互。 */
async function approveBudget(row) { try { await ElMessageBox.confirm(c('messages.approveBudgetConfirm'), c('messages.confirmApprove'), { type: 'warning' }); await costing.approveFinancialBudgetPeriod(row.id); await loadBudgets(); ElMessage.success(c('messages.budgetApproved')) } catch (error) { if (error !== 'cancel') fail(error, c('messages.budgetApproveFailed')) } }
/** 处理 closeBudget 相关的页面状态与交互。 */
async function closeBudget(row) { try { await ElMessageBox.confirm(c('messages.closeBudgetConfirm'), c('messages.confirmBudgetClose'), { type: 'warning' }); await costing.closeFinancialBudgetPeriod(row.id); await loadBudgets(); ElMessage.success(c('messages.budgetClosed')) } catch (error) { if (error !== 'cancel') fail(error, c('messages.budgetCloseFailed')) } }

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAll)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.scope-alert,.enterprise-card,.dialog-alert{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .enterprise-card :deep(.el-form-item)，避免影响其他区域 */.enterprise-card :deep(.el-form-item){/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:0}/* 将下列呈现约束限定到 .cost-tabs，避免影响其他区域 */.cost-tabs{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:12px}/* 将下列呈现约束限定到 .toolbar，避免影响其他区域 */.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:space-between;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:14px;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary)}/* 将下列呈现约束限定到 .account-toolbar :deep(.el-select)，避免影响其他区域 */.account-toolbar :deep(.el-select){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:420px}/* 将下列呈现约束限定到 .metric-grid，避免影响其他区域 */.metric-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(3,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .metric-grid span，避免影响其他区域 */.metric-grid span{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:block;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary);/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:13px}/* 将下列呈现约束限定到 .metric-grid strong，避免影响其他区域 */.metric-grid strong{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:block;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:8px;/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:26px}/* 将下列呈现约束限定到 .history-label，避免影响其他区域 */.history-label{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-left:8px;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary);/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:12px}/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */.form-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(2,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:0 18px}/* 将下列呈现约束限定到 :deep(.el-date-editor)，避免影响其他区域 */:deep(.el-date-editor){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}/* 把下列样式限定在 @media 声明的作用范围内 */@media(max-width:760px){/* 将下列呈现约束限定到 .form-grid,.metric-grid，避免影响其他区域 */.form-grid,.metric-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:1fr}/* 将下列呈现约束限定到 .toolbar，避免影响其他区域 */.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:flex-start;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column}/* 将下列呈现约束限定到 .account-toolbar :deep(.el-select)，避免影响其他区域 */.account-toolbar :deep(.el-select){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}}
</style>

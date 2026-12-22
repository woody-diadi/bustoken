/**
 * ============================================
 * 实际成本域 API（costing）
 * ============================================
 *
 * 承接重构方案 14.6 的成本接口：账号成本版本、企业汇率、订阅周期
 * 关账/重试、成本分录、财务预算与对账。
 *
 * 约定：
 *   - 所有金额为结算币/本位币 Decimal 字符串，与治理 QUOTA-EQ 严格分离。
 *   - 成本写接口限定 admin、enterprise_owner、finance_admin；
 *     operations_admin 仅可录入 draft，发布需财务审批。
 *   - 不提供 subscription-cost-segments 接口（D-03=A）。
 *   - 历史 active/published 版本只读，修改必须创建新版本。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const costing = {
  // ----------------------------------------------------------
  // 账号成本版本（PAYG / 订阅 / zero_cost）
  // ----------------------------------------------------------
  /** 调用 costVersions 端点并返回后端统一 data 载荷。 */
  costVersions: (accountId, params) =>
    data(request.get(`/provider-accounts/${accountId}/cost-versions`, { params })),
  /** 查询当前企业的全部账号成本版本，可通过 account_id 传入可选账号筛选。 */
  allCostVersions: (params) => data(request.get('/cost-versions', { params })),
  /** 调用 createCostVersion 端点并返回后端统一 data 载荷。 */
  createCostVersion: (accountId, body) =>
    data(request.post(`/provider-accounts/${accountId}/cost-versions`, body)),
  /** 调用 costVersionRateLines 端点并返回后端统一 data 载荷。 */
  costVersionRateLines: (accountId, versionId, params) =>
    data(request.get(
      `/provider-accounts/${accountId}/cost-versions/${versionId}/rate-lines`,
      { params }
    )),
  /** 调用 addCostVersionRateLines 端点并返回后端统一 data 载荷。 */
  addCostVersionRateLines: (accountId, versionId, body) =>
    data(request.post(`/provider-accounts/${accountId}/cost-versions/${versionId}/rate-lines`, body)),
  /** 调用 publishCostVersion 端点并返回后端统一 data 载荷。 */
  publishCostVersion: (accountId, versionId, body, params) =>
    data(request.post(
      `/provider-accounts/${accountId}/cost-versions/${versionId}/publish`,
      body || null,
      params ? { params } : undefined
    )),

  // ----------------------------------------------------------
  // 企业汇率版本
  // ----------------------------------------------------------
  /** 调用 fxRateVersions 端点并返回后端统一 data 载荷。 */
  fxRateVersions: (params) => data(request.get('/enterprise-fx-rate-versions', { params })),
  /** 调用 createFxRateVersion 端点并返回后端统一 data 载荷。 */
  createFxRateVersion: (body) => data(request.post('/enterprise-fx-rate-versions', body)),
  /** 调用 publishFxRateVersion 端点并返回后端统一 data 载荷。 */
  publishFxRateVersion: (versionId, body) =>
    data(request.post(`/enterprise-fx-rate-versions/${versionId}/publish`, body || null)),

  // ----------------------------------------------------------
  // 订阅账期与分摊单位
  // ----------------------------------------------------------
  /** 调用 subscriptionBillingCycles 端点并返回后端统一 data 载荷。 */
  subscriptionBillingCycles: (params) =>
    data(request.get('/subscription-billing-cycles', { params })),
  /** 调用 closeSubscriptionBillingCycle 端点并返回后端统一 data 载荷。 */
  closeSubscriptionBillingCycle: (cycleId, body) =>
    data(request.post(`/subscription-billing-cycles/${cycleId}/close`, body || null)),
  /** 调用 retrySubscriptionBillingCycle 端点并返回后端统一 data 载荷。 */
  retrySubscriptionBillingCycle: (cycleId, body) =>
    data(request.post(`/subscription-billing-cycles/${cycleId}/retry`, body || null)),
  /** 调用 subscriptionCostPeriods 端点并返回后端统一 data 载荷。 */
  subscriptionCostPeriods: (params) =>
    data(request.get('/subscription-cost-periods', { params })),

  // ----------------------------------------------------------
  // 成本分录与总览
  // ----------------------------------------------------------
  /** 调用 usageCostEntries 端点并返回后端统一 data 载荷。 */
  usageCostEntries: (params) => data(request.get('/usage-cost-entries', { params })),
  /** 调用 costsOverview 端点并返回后端统一 data 载荷。 */
  costsOverview: (params) => data(request.get('/costs/overview', { params })),

  // ----------------------------------------------------------
  // 财务预算（report-only）
  // ----------------------------------------------------------
  /** 调用 financialBudgetPeriods 端点并返回后端统一 data 载荷。 */
  financialBudgetPeriods: (params) =>
    data(request.get('/financial-budget-periods', { params })),
  /** 调用 createFinancialBudgetPeriod 端点并返回后端统一 data 载荷。 */
  createFinancialBudgetPeriod: (body) =>
    data(request.post('/financial-budget-periods', body)),
  /** 调用 approveFinancialBudgetPeriod 端点并返回后端统一 data 载荷。 */
  confirmBudgetWarning: (budgetId, source) =>
    data(request.put(`/financial-budget-periods/${budgetId}/warning-source`, { source })),
  approveFinancialBudgetPeriod: (budgetId) =>
    data(request.post(`/financial-budget-periods/${budgetId}/approve`)),
  /** 调用 closeFinancialBudgetPeriod 端点并返回后端统一 data 载荷。 */
  closeFinancialBudgetPeriod: (budgetId) =>
    data(request.post(`/financial-budget-periods/${budgetId}/close`)),

  // ----------------------------------------------------------
  // 供应商账单与对账
  // ----------------------------------------------------------
  /** 调用 providerStatementItems 端点并返回后端统一 data 载荷。 */
  providerStatementItems: (params) =>
    data(request.get('/provider-statement-items', { params })),
  /** 调用 createProviderStatementItem 端点并返回后端统一 data 载荷。 */
  createProviderStatementItem: (body) =>
    data(request.post('/provider-statement-items', body)),
  /** 调用 reconciliationBatches 端点并返回后端统一 data 载荷。 */
  reconciliationBatches: (params) =>
    data(request.get('/reconciliation-batches', { params })),
  /** 调用 createReconciliationBatch 端点并返回后端统一 data 载荷。 */
  createReconciliationBatch: (body) =>
    data(request.post('/reconciliation-batches', body)),
  /** 调用 reconciliationMatches 端点并返回后端统一 data 载荷。 */
  reconciliationMatches: (batchId, params) =>
    data(request.get(`/reconciliation/batches/${batchId}/matches`, { params })),
  /** 调用 matchReconciliationBatch 端点并返回后端统一 data 载荷。 */
  matchReconciliationBatch: (batchId, body) =>
    data(request.post(`/reconciliation/batches/${batchId}/match`, body || null)),
  /** 对账差异只追加净调整分录，不修改旧成本事实。 */
  applyCostAdjustments: (batchId, body) =>
    data(request.post(`/reconciliation/batches/${batchId}/apply-cost-adjustments`, body || null)),
  /** 预览正式账单的控制总额与精确差额。 */
  previewStatementSettlement: (batchId, body) =>
    data(request.post(`/reconciliation/batches/${batchId}/settlement-preview`, body)),
  /** 确认服务端生成的预览快照，随后沿用批次应用调整。 */
  confirmStatementSettlement: (batchId, body) =>
    data(request.post(`/reconciliation/batches/${batchId}/settlement-match`, body)),
  /** 在已保存的批次中恢复账单对账。 */
  batchStatementItems: (batchId, params) =>
    data(request.get(`/reconciliation/batches/${batchId}/statement-items`, { params }))
}

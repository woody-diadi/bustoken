/**
 * ============================================
 * QUOTA-EQ 重构后的前端受控枚举与公共类型常量
 * ============================================
 *
 * 本文件是前端唯一的枚举来源。所有取值与后端目标 Schema 的
 * CHECK 约束（app/domains/*\/models.py、rate_models.py）逐项一致，
 * 以冻结 OpenAPI（docs/openapi/quota_eq_backend_openapi.json）为唯一契约入口。
 *
 * 使用规则：
 *   1. 页面/表单只允许从这里引用枚举，不得散落硬编码字符串。
 *   2. 金额、QUOTA-EQ、费率一律以字符串（Decimal 序列化形式）传输，
 *      不得使用 binary float 参与运算。
 *   3. 时间字段为 UTC ISO（%Y-%m-%dT%H:%M:%S.%fZ），显示层再转本地时区。
 */

/** 治理额度唯一计量单位（重构后不存在其他治理单位）。 */
export const QUOTA_EQ_UNIT = 'QUOTA-EQ'

/** 系统角色（与后端 BUILTIN_ROLE_CAPABILITIES 的键一致）。 */
export const ROLES = Object.freeze([
  'admin',
  'enterprise_owner',
  'finance_admin',
  'operations_admin',
  'department_admin',
  'project_manager',
  'employee'
])

// ============================================================
// governance：治理额度与组织授权
// ============================================================

/** quota_accounts.scope_type */
export const QUOTA_ACCOUNT_SCOPE_TYPES = Object.freeze([
  'enterprise',
  'department',
  'project_manager',
  'project',
  'project_department',
  'access_key'
])

/** quota_accounts.status */
export const QUOTA_ACCOUNT_STATUSES = Object.freeze(['active', 'disabled', 'closed'])

/** quota_transactions.transaction_type */
export const QUOTA_TRANSACTION_TYPES = Object.freeze([
  'period_credit',
  'manual_credit',
  'allocation',
  'usage_settlement',
  'late_usage_settlement',
  'reclaim',
  'expiry',
  'adjustment',
  'reversal'
])

/** quota_ledger_entries.direction */
export const LEDGER_DIRECTIONS = Object.freeze(['credit', 'debit'])

/** quota_cycle_policies.period_type */
export const CYCLE_PERIOD_TYPES = Object.freeze([
  'daily',
  'weekly',
  'monthly',
  'quarterly',
  'yearly',
  'custom'
])

/** quota_cycles.status */
export const QUOTA_CYCLE_STATUSES = Object.freeze([
  'scheduled',
  'funding_blocked',
  'opening',
  'active',
  'closing',
  'closed',
  'closed_with_pending_liability',
  'failed'
])

/** quota_cycle_waiting_requests.state */
export const WAITING_REQUEST_STATES = Object.freeze([
  'waiting',
  'released',
  'retry_required',
  'timed_out',
  'cancelled',
  'failed'
])

/** quota_reservations.status */
export const QUOTA_RESERVATION_STATUSES = Object.freeze([
  'active',
  'partially_settled',
  'settled',
  'released',
  'expired',
  'late_settled'
])

/** quota_reservation_events.event_type */
export const QUOTA_RESERVATION_EVENT_TYPES = Object.freeze([
  'reserved',
  'reservation_increased',
  'settlement_applied',
  'settlement_reversed',
  'unused_released',
  'expired',
  'late_settlement_applied'
])

/** access_key_issuances.status */
export const ACCESS_KEY_ISSUANCE_STATUSES = Object.freeze([
  'pending',
  'claimed',
  'cancelled',
  'expired'
])

/** access_keys.status */
export const ACCESS_KEY_STATUSES = Object.freeze([
  'pending_claim',
  'active',
  'disabled',
  'revoking',
  'revoked',
  'expired'
])

/** projects.lifecycle */
export const PROJECT_LIFECYCLES = Object.freeze([
  'planned',
  'active',
  'closing',
  'completed',
  'cancelled',
  'archived'
])

/** project_quota_closures.status */
export const PROJECT_CLOSURE_STATUSES = Object.freeze([
  'pending',
  'draining',
  'processing',
  'completed',
  'failed'
])

// ============================================================
// supply：供应能力与路由
// ============================================================

/** providers / account_pools / provider_accounts 等 scope */
export const SUPPLY_SCOPES = Object.freeze(['system', 'enterprise'])

/** 远程供应商适配器类型（本地推理供应商由独立向导维护）。 */
export const REMOTE_PROVIDER_TYPES = Object.freeze([
  'openai_api',
  'anthropic_api'
])

/** provider_accounts.availability_mode */
export const AVAILABILITY_MODES = Object.freeze([
  'quota_windows',
  'prepaid_balance',
  'unlimited'
])

/** account_quota_windows.window_type */
export const WINDOW_TYPES = Object.freeze(['five_hour', 'weekly', 'monthly', 'balance'])

/** account_quota_windows.source */
export const WINDOW_SOURCES = Object.freeze(['active_http', 'response_header', 'manual'])

/** account_quota_windows.quality */
export const WINDOW_QUALITIES = Object.freeze(['exact', 'partial', 'derived', 'manual', 'unknown'])

/** account_window_guardrail_policies.reserve_mode */
export const RESERVE_MODES = Object.freeze([
  'observed_only',
  'native_balance_only'
])

/** provider_usage_cap_policies.scope_type */
export const PROVIDER_CAP_SCOPE_TYPES = Object.freeze(['enterprise', 'department', 'access_key'])

/** provider_usage_cap_policies.status */
export const PROVIDER_CAP_POLICY_STATUSES = Object.freeze(['draft', 'published', 'retired'])

/** account_window_reservations.status */
export const WINDOW_RESERVATION_STATUSES = Object.freeze([
  'reserved',
  'settled',
  'released',
  'expired',
  'late_settled'
])

/** provider_usage_cap_reservations.status */
export const PROVIDER_CAP_RESERVATION_STATUSES = Object.freeze([
  'reserved',
  'settled',
  'released',
  'late_settled'
])

// ============================================================
// accounting：标准模型与 QUOTA-EQ 价目表
// ============================================================

/** model_collections.status */
export const MODEL_COLLECTION_STATUSES = Object.freeze(['draft', 'active', 'disabled'])



/** quota_eq_rate_catalogs.status */
export const RATE_CATALOG_STATUSES = Object.freeze(['draft', 'published', 'retired'])

/** quota_eq_rate_catalogs.source_type */
export const RATE_CATALOG_SOURCE_TYPES = Object.freeze(['official', 'internal_standard', 'mixed'])

/** billing_dimensions.quantity_unit */
export const QUANTITY_UNITS = Object.freeze(['token', 'request', 'image', 'second'])

// ============================================================
// costing：实际成本
// ============================================================

/** provider_account_cost_versions.cost_mode */
export const COST_MODES = Object.freeze(['payg', 'subscription', 'zero_cost'])

/** provider_account_cost_versions.pricing_strategy（仅 PAYG） */
export const PRICING_STRATEGIES = Object.freeze([
  'dimension_rates',
  'statement_only'
])

/** provider_account_cost_versions.status */
export const COST_VERSION_STATUSES = Object.freeze(['draft', 'active', 'retired'])

/** provider_account_cost_versions.billing_interval（仅订阅） */
export const BILLING_INTERVALS = Object.freeze([
  'daily',
  'weekly',
  'monthly',
  'quarterly',
  'yearly',
  'custom'
])

/** provider_account_cost_versions.recognition_method（仅订阅） */
export const RECOGNITION_METHODS = Object.freeze([
  'billing_cycle',
  'calendar_month_straight_line',
  'custom_cost_period'
])

/** provider_account_cost_versions.recognition_proration_basis */
export const RECOGNITION_PRORATION_BASES = Object.freeze([
  'equal_calendar_months',
  'actual_service_days',
  'custom'
])

/** enterprise_fx_rate_versions.status */
export const FX_VERSION_STATUSES = Object.freeze(['draft', 'published', 'retired'])

/** enterprise_fx_rate_versions.source_type */
export const FX_SOURCE_TYPES = Object.freeze(['manual', 'provider_statement', 'finance_system'])

/** 成本表单常用 ISO 4217 币种；下拉框仍允许录入其他合法三字母币种。 */
export const SETTLEMENT_CURRENCIES = Object.freeze([
  'CNY',
  'USD',
  'EUR',
  'GBP',
  'JPY',
  'HKD',
  'SGD',
  'AUD',
  'CAD',
  'CHF'
])

/** subscription_billing_cycles.status */
export const SUBSCRIPTION_BILLING_CYCLE_STATUSES = Object.freeze([
  'open',
  'ready',
  'closing',
  'closed',
  'failed'
])

/** usage_cost_entries.entry_type */
export const USAGE_COST_ENTRY_TYPES = Object.freeze([
  'payg_usage',
  'statement_usage',
  'subscription_allocation',
  'subscription_idle',
  'zero_quota_eq_unallocated',
  'late_allocation_variance',
  'reconciliation_adjustment',
  'reversal'
])

/** usage_cost_entries.direction */
export const COST_ENTRY_DIRECTIONS = Object.freeze(['debit', 'credit'])

/** usage_cost_entries.recognition_basis */
export const RECOGNITION_BASES = Object.freeze([
  'contract_accrual',
  'subscription_allocation',
  'provider_statement'
])

/** usage/request 投影的 costing_status */
export const COSTING_STATUSES = Object.freeze(['pending', 'valued', 'failed', 'not_applicable'])

/** usage/request 投影的 reconciliation_status */
export const RECONCILIATION_STATUSES = Object.freeze([
  'pending',
  'matched',
  'confirmed',
  'disputed',
  'not_applicable'
])

/** financial_budget_periods.scope_type */
export const FINANCIAL_BUDGET_SCOPE_TYPES = Object.freeze(['enterprise', 'department', 'project'])

/** financial_budget_periods.period_type */
export const FINANCIAL_BUDGET_PERIOD_TYPES = Object.freeze([
  'daily',
  'weekly',
  'monthly',
  'quarterly',
  'yearly',
  'custom'
])

/** financial_budget_periods.status */
export const FINANCIAL_BUDGET_PERIOD_STATUSES = Object.freeze(['draft', 'active', 'closed'])

/** provider_statement_items.item_kind */
export const STATEMENT_ITEM_KINDS = Object.freeze([
  'usage',
  'charge',
  'refund',
  'adjustment',
  'balance_observation'
])

/** alerts.status */
export const ALERT_STATUSES = Object.freeze(['open', 'ack', 'resolved'])

/**
 * 校验某个值是否属于受控枚举。
 * @param {readonly string[]} enumValues 受控枚举数组
 * @param {*} value 待校验值
 * @returns {boolean}
 */
// 定义 isEnumValue 的前端行为与交互边界。
export function isEnumValue(enumValues, value) {
  // 结束当前分支并向调用方传递结果或错误。
  return Object.values(enumValues).includes(value)
}

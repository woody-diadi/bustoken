/**
 * ============================================
 * 审计日志动作 / 资源 / 目标展示映射
 * ============================================
 *
 * 审计页与操作历史页共用动作枚举，但文案命名空间不同：
 *   - audit：审计合规页
 *   - operationHistory：操作历史页
 * 标签颜色按动作类型固定，未知动作回退 info / 原始字符串。
 *
 * 导出：AUDIT_ACTION_TYPES / AUDIT_RESOURCE_LABELS / AUDIT_TARGET_LABELS
 *       auditActionType / auditActionLabel / auditResourceLabel / auditTargetLabel
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const AUDIT_ACTION_TYPES = {
  'user.create': 'success',
  'user.update': 'warning',
  'user.delete': 'danger',
  'user.2fa.enable': 'success',
  'user.2fa.disable': 'danger',
  'user.2fa.reset': 'warning',
  'enterprise.create': 'success',
  'enterprise.update': 'warning',
  'enterprise.enable': 'success',
  'enterprise.disable': 'danger',
  'provider.create': 'success',
  'provider.update': 'warning',
  'quota.assign': 'primary',
  'quota.update': 'warning',
  'config.update': 'info'
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const ACTION_LABELS = {
  audit: {
    'user.create': 'audit.actions.userCreate',
    'user.update': 'audit.actions.userUpdate',
    'user.delete': 'audit.actions.userDelete',
    'provider.create': 'audit.actions.providerCreate',
    'provider.update': 'audit.actions.providerUpdate',
    'quota.assign': 'audit.actions.quotaAssign',
    'quota.update': 'audit.actions.quotaUpdate',
    'config.update': 'audit.actions.configUpdate',
    'user.import': 'audit.actions.userImport',
    'user.2fa.setup': 'audit.actions.userTwoFactorSetup',
    'user.2fa.enable': 'audit.actions.userTwoFactorEnable',
    'user.2fa.disable': 'audit.actions.userTwoFactorDisable',
    'user.2fa.reset': 'audit.actions.userTwoFactorReset',
    'user.rate_limit.update': 'audit.actions.userRateLimitUpdate',
    'user.rate_limit.batch_update': 'audit.actions.userRateLimitBatchUpdate',
    'enterprise.create': 'audit.actions.enterpriseCreate',
    'enterprise.update': 'audit.actions.enterpriseUpdate',
    'enterprise.enable': 'audit.actions.enterpriseEnable',
    'enterprise.disable': 'audit.actions.enterpriseDisable',
    'role.create': 'audit.actions.roleCreate',
    'role.update': 'audit.actions.roleUpdate',
    'role.delete': 'audit.actions.roleDelete',
    'ip_whitelist.create': 'audit.actions.ipWhitelistCreate',
    'ip_whitelist.update': 'audit.actions.ipWhitelistUpdate',
    'provider_configuration.apply': 'audit.actions.providerConfigurationApply',
    'service_tier_policy.update': 'audit.actions.serviceTierPolicyUpdate',
    'operation_reason.create': 'audit.actions.operationReasonCreate',
    'operation_reason.update': 'audit.actions.operationReasonUpdate',
    'LICENSING_INITIALIZED': 'audit.actions.licensingInitialized',
    'LICENSE_IMPORTED': 'audit.actions.licenseImported',
    'brand.draft.update': 'audit.actions.brandDraftUpdate',
    'brand.asset.upload': 'audit.actions.brandAssetUpload',
    'brand.asset.retire': 'audit.actions.brandAssetRetire',
    'brand.publish': 'audit.actions.brandPublish',
    'brand.rollback': 'audit.actions.brandRollback',
    'brand.restore_default': 'audit.actions.brandRestoreDefault',
    'brand.domain.create': 'audit.actions.brandDomainCreate',
    'brand.domain.verify': 'audit.actions.brandDomainVerify',
    'brand.domain.delete': 'audit.actions.brandDomainDelete',
    'audit.integrity_verification.create': 'audit.actions.integrityVerificationCreate',
    'audit.compliance_report.create': 'audit.actions.complianceReportCreate',
    'audit.compliance_report.download': 'audit.actions.complianceReportDownload',
    'sla.probe.create': 'audit.actions.slaProbeCreate',
    'sla.report.schedule': 'audit.actions.slaReportSchedule',
    'sla.report.create': 'audit.actions.slaReportCreate',
    'sla.report.download': 'audit.actions.slaReportDownload',
    'content_safety.draft.update': 'audit.actions.contentSafetyDraftUpdate',
    'content_safety.publish': 'audit.actions.contentSafetyPublish',
    'content_safety.rollback': 'audit.actions.contentSafetyRollback',
    'content_safety.preview.text': 'audit.actions.contentSafetyPreviewText',
    'content_safety.preview.file': 'audit.actions.contentSafetyPreviewFile',
    'content_safety.provider.diagnose': 'audit.actions.contentSafetyProviderDiagnose',
    'content_safety.provider.credential': 'audit.actions.contentSafetyProviderCredential',
    'content_safety.cache.refresh': 'audit.actions.contentSafetyCacheRefresh',
    'local_inference.network_policy.create': 'audit.actions.localNetworkPolicyCreate',
    'local_inference.network_policy.update': 'audit.actions.localNetworkPolicyUpdate',
    'local_inference.provider.create': 'audit.actions.localProviderCreate',
    'local_inference.provider.update': 'audit.actions.localProviderUpdate',
    'local_inference.account.create': 'audit.actions.localAccountCreate',
    'local_inference.account.update': 'audit.actions.localAccountUpdate',
    'local_inference.diagnostic.run': 'audit.actions.localDiagnosticRun',
    'local_inference.probe.run': 'audit.actions.localProbeRun',
    'local_inference.model_sync.create': 'audit.actions.localModelSyncCreate',
    'local_inference.model_sync.completed': 'audit.actions.localModelSyncCompleted',
    'local_inference.model_sync.partial': 'audit.actions.localModelSyncPartial',
    'local_inference.model_sync.failed': 'audit.actions.localModelSyncFailed',
    'local_inference.model_mapping.update': 'audit.actions.localModelMappingUpdate',
    'local_inference.inference_test.run': 'audit.actions.localInferenceTestRun'
  },
  operationHistory: {
    'quota.assign': 'operationHistory.actions.quotaAssign',
    'quota.update': 'operationHistory.actions.quotaUpdate',
    'user.create': 'operationHistory.actions.userCreate',
    'user.update': 'operationHistory.actions.userUpdate',
    'config.update': 'operationHistory.actions.configUpdate'
  }
}

// Shared by both filters, so newly supported labels are also selectable.
export const AUDIT_ACTIONS = Object.keys(ACTION_LABELS.audit)

// 执行当前页面逻辑，保持状态变化可追踪。
export const AUDIT_RESOURCE_LABELS = {
  enterprise: 'audit.resources.enterprise',
  role: 'audit.resources.role',
  ip_whitelist: 'audit.resources.ipWhitelist',
  user: 'audit.resources.user',
  api_key: 'audit.resources.apiKey',
  quota: 'audit.resources.quota',
  config: 'audit.resources.config',
  provider: 'audit.resources.provider',
  subscription: 'audit.targets.subscription'
}

// 执行当前页面逻辑，保持状态变化可追踪。
export const AUDIT_TARGET_LABELS = {
  enterprise: 'audit.resources.enterprise',
  role: 'audit.resources.role',
  ip_whitelist: 'audit.resources.ipWhitelist',
  user: 'audit.targets.user',
  provider: 'audit.targets.provider',
  subscription: 'audit.targets.subscription',
  quota: 'audit.targets.quota'
}

/**
 * 审计动作对应的 el-tag type。
 * @param {string} action 动作码，如 user.create
 * @returns {string}
 */
// 定义 auditActionType 的前端行为与交互边界。
export function auditActionType(action) {
  // 结束当前分支并向调用方传递结果或错误。
  return AUDIT_ACTION_TYPES[action] || 'info'
}

/**
 * 审计动作文案。namespace 区分审计页与操作历史页。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} action 动作码
 * @param {string} [namespace='audit'] audit | operationHistory
 * @returns {string}
 */
// 定义 auditActionLabel 的前端行为与交互边界。
export function auditActionLabel(t, action, namespace = 'audit') {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = ACTION_LABELS[namespace]?.[action] || ACTION_LABELS.audit[action]
  // 结束当前分支并向调用方传递结果或错误。
  return key ? t(key) : action
}

/**
 * 审计资源类型文案。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} type 资源类型
 * @returns {string}
 */
// 定义 auditResourceLabel 的前端行为与交互边界。
export function auditResourceLabel(t, type) {
  // 结束当前分支并向调用方传递结果或错误。
  return AUDIT_RESOURCE_LABELS[type] ? t(AUDIT_RESOURCE_LABELS[type]) : type
}

/**
 * 审计目标类型文案。
 * @param {Function} t vue-i18n 翻译函数
 * @param {string} type 目标类型
 * @returns {string}
 */
// 定义 auditTargetLabel 的前端行为与交互边界。
export function auditTargetLabel(t, type) {
  // 结束当前分支并向调用方传递结果或错误。
  return AUDIT_TARGET_LABELS[type] ? t(AUDIT_TARGET_LABELS[type]) : type
}

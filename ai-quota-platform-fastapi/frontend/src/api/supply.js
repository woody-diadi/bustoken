/**
 * ============================================
 * 供应域 API（supply）
 * ============================================
 *
 * 承接重构方案 14.1/14.5 的供应接口：供应商、账号（availability_mode）、
 * 号池与成员、上游窗口最新投影、护栏策略、供应商比例硬上限
 * （provider usage cap）及企业余额与额度配置。
 *
 * 供应接口属于 supply 权限域，不得伪装成治理额度子账户接口；
 * 窗口区保存并展示上游原始值；reset_at 不触发本地重置。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const supply = {
  accountHealthPolicy: (params) => data(request.get('/account-health-policy', { params })),
  saveAccountHealthPolicy: (body, params) => data(request.put('/account-health-policy', body, { params })),
  // ----------------------------------------------------------
  // 供应商与账号
  // ----------------------------------------------------------
  /** 调用 providers 端点并返回后端统一 data 载荷。 */
  providers: (params) => data(request.get('/providers', { params })),
  /** 调用 builtinProviderPresets 端点并返回后端统一 data 载荷。 */
  builtinProviderPresets: () => data(request.get('/providers/builtin-presets')),
  /** 调用 createProvider 端点并返回后端统一 data 载荷。 */
  createProvider: (body) => data(request.post('/providers', body)),
  /** 调用 updateProvider 端点并返回后端统一 data 载荷。 */
  updateProvider: (providerId, body, params) =>
    data(request.patch(`/providers/${providerId}`, body, { params })),
  /** 调用 deleteProvider 端点并返回后端统一 data 载荷。 */
  deleteProvider: (providerId, params) =>
    data(request.delete(`/providers/${providerId}`, { params })),
  /** 调用 providerAccounts 端点并返回后端统一 data 载荷。 */
  providerAccounts: (params) => data(request.get('/provider-accounts', { params })),
  /** 调用 createProviderAccount 端点并返回后端统一 data 载荷。 */
  createProviderAccount: (body) => data(request.post('/provider-accounts', body)),
  /** 调用 updateProviderAccount 端点并返回后端统一 data 载荷。 */
  updateProviderAccount: (accountId, body, params) =>
    data(request.patch(`/provider-accounts/${accountId}`, body, { params })),
  /** 调用 deleteProviderAccount 端点并返回后端统一 data 载荷。 */
  deleteProviderAccount: (accountId, params) =>
    data(request.delete(`/provider-accounts/${accountId}`, { params })),
  /** 调用 accountPoolMemberships 端点并返回后端统一 data 载荷。 */
  accountPoolMemberships: (accountId, params) =>
    data(request.get(`/provider-accounts/${accountId}/pool-memberships`, { params })),
  /** 调用 replaceAccountPoolMemberships 端点并返回后端统一 data 载荷。 */
  replaceAccountPoolMemberships: (accountId, body) =>
    data(request.put(`/provider-accounts/${accountId}/pool-memberships`, body)),
  /** 调用 subscriptionProducts 端点并返回后端统一 data 载荷。 */
  subscriptionProducts: (params) =>
    data(request.get('/subscription-products', { params })),
  /** 调用 subscriptionProduct 端点并返回后端统一 data 载荷。 */
  subscriptionProduct: (productId, params) =>
    data(request.get(`/subscription-products/${productId}`, { params })),
  /** 调用 createSubscriptionProduct 端点并返回后端统一 data 载荷。 */
  createSubscriptionProduct: (body) =>
    data(request.post('/subscription-products', body)),
  /** 调用 createSubscriptionProductVersion 端点并返回后端统一 data 载荷。 */
  createSubscriptionProductVersion: (productId, body) =>
    data(request.post(`/subscription-products/${productId}/versions`, body)),
  /** 调用 publishSubscriptionProductVersion 端点并返回后端统一 data 载荷。 */
  publishSubscriptionProductVersion: (productId, versionId, body) =>
    data(request.post(`/subscription-products/${productId}/versions/${versionId}/publish`, body)),
  /** 调用 bindSubscriptionProduct 端点并返回后端统一 data 载荷。 */
  bindSubscriptionProduct: (accountId, body) =>
    data(request.put(`/provider-accounts/${accountId}/subscription-product`, body)),
  // Save capacity selection in the same account drawer that displays its upstream quota and estimates.
  configureCapacity: (accountId, body, params) =>
    data(request.put(`/provider-accounts/${accountId}/capacity-estimation`, body, { params })),

  /** 调用 localInferenceProviders 端点并返回后端统一 data 载荷。 */
  localInferenceProviders: (params) =>
    data(request.get('/management/local-inference/providers', { params })),
  /** 调用 localInferenceProvider 端点并返回后端统一 data 载荷。 */
  localInferenceProvider: (providerId, params) =>
    data(request.get(`/management/local-inference/providers/${providerId}`, { params })),
  /** 调用 createLocalInferenceProvider 端点并返回后端统一 data 载荷。 */
  createLocalInferenceProvider: (body) =>
    data(request.post('/management/local-inference/providers', body)),
  /** 调用 updateLocalInferenceProvider 端点并返回后端统一 data 载荷。 */
  updateLocalInferenceProvider: (providerId, body) =>
    data(request.put(`/management/local-inference/providers/${providerId}`, body)),
  /** 调用 localInferenceAccounts 端点并返回后端统一 data 载荷。 */
  localInferenceAccounts: (providerId, params) =>
    data(request.get(`/management/local-inference/providers/${providerId}/accounts`, { params })),
  /** 调用 createLocalInferenceAccount 端点并返回后端统一 data 载荷。 */
  createLocalInferenceAccount: (providerId, body) =>
    data(request.post(`/management/local-inference/providers/${providerId}/accounts`, body)),
  /** 调用 updateLocalInferenceAccount 端点并返回后端统一 data 载荷。 */
  updateLocalInferenceAccount: (accountId, body) =>
    data(request.put(`/management/local-inference/accounts/${accountId}`, body)),
  /** 调用 localInferenceNetworkPolicies 端点并返回后端统一 data 载荷。 */
  localInferenceNetworkPolicies: (params) =>
    data(request.get('/management/local-inference/network-policies', { params })),
  /** 调用 createLocalInferenceNetworkPolicy 端点并返回后端统一 data 载荷。 */
  createLocalInferenceNetworkPolicy: (body) =>
    data(request.post('/management/local-inference/network-policies', body)),
  /** 调用 updateLocalInferenceNetworkPolicy 端点并返回后端统一 data 载荷。 */
  updateLocalInferenceNetworkPolicy: (policyId, body) =>
    data(request.put(`/management/local-inference/network-policies/${policyId}`, body)),
  /** 调用 diagnoseLocalInferenceAccount 端点并返回后端统一 data 载荷。 */
  diagnoseLocalInferenceAccount: (accountId, params) =>
    data(request.post(`/management/local-inference/accounts/${accountId}/diagnostics`, null, { params })),
  /** 调用 probeLocalInferenceAccount 端点并返回后端统一 data 载荷。 */
  probeLocalInferenceAccount: (accountId, params) =>
    data(request.post(`/management/local-inference/accounts/${accountId}/probe`, null, { params })),
  /** 调用 syncLocalInferenceAccount 端点并返回后端统一 data 载荷。 */
  syncLocalInferenceAccount: (accountId, params, idempotencyKey) =>
    data(request.post(`/management/local-inference/accounts/${accountId}/model-syncs`, null, {
      params,
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined
    })),
  /** 调用 syncLocalInferenceProvider 端点并返回后端统一 data 载荷。 */
  syncLocalInferenceProvider: (providerId, params, idempotencyKey) =>
    data(request.post(`/management/local-inference/providers/${providerId}/model-syncs`, null, {
      params,
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined
    })),
  /** 调用 syncLocalInferencePool 端点并返回后端统一 data 载荷。 */
  syncLocalInferencePool: (poolId, params, idempotencyKey) =>
    data(request.post(`/management/local-inference/account-pools/${poolId}/model-syncs`, null, {
      params,
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined
    })),
  /** 调用 localInferenceSync 端点并返回后端统一 data 载荷。 */
  localInferenceSync: (syncId, params) =>
    data(request.get(`/management/local-inference/model-syncs/${syncId}`, { params })),
  /** 调用 localInferenceModelMatrix 端点并返回后端统一 data 载荷。 */
  localInferenceModelMatrix: (providerId, params) =>
    data(request.get(`/management/local-inference/providers/${providerId}/model-matrix`, { params })),
  /** 调用 updateLocalInferenceModelBinding 端点并返回后端统一 data 载荷。 */
  updateLocalInferenceModelBinding: (bindingId, body) =>
    data(request.put(`/management/local-inference/model-bindings/${bindingId}`, body)),
  /** 调用 testLocalInference 端点并返回后端统一 data 载荷。 */
  testLocalInference: (body) =>
    data(request.post('/management/local-inference/inference-tests', body)),

  // ----------------------------------------------------------
  // 上游原生窗口与护栏
  // ----------------------------------------------------------
  /** 上游原始窗口最新观测值（含 source/quality）。 */
  quotaWindows: (accountId, params) =>
    data(request.get(`/provider-accounts/${accountId}/quota-windows`, { params })),
  /** 调用 windowGuardrailPolicies 端点并返回后端统一 data 载荷。 */
  windowGuardrailPolicies: (accountId, params) =>
    data(request.get(`/provider-accounts/${accountId}/window-guardrail-policies`, { params })),
  /** 调用 createWindowGuardrailPolicy 端点并返回后端统一 data 载荷。 */
  createWindowGuardrailPolicy: (accountId, body) =>
    data(request.post(`/provider-accounts/${accountId}/window-guardrail-policies`, body)),
  /** 调用 updateWindowGuardrailPolicy 端点并返回后端统一 data 载荷。 */
  updateWindowGuardrailPolicy: (accountId, body) =>
    data(request.patch(`/provider-accounts/${accountId}/window-guardrail-policies`, body)),
  /** 调用 refreshQuota 端点并返回后端统一 data 载荷。 */
  refreshQuota: (accountId, body, params) =>
    data(request.post(`/provider-accounts/${accountId}/quota/refresh`, body, { params })),

  // ----------------------------------------------------------
  // 余额与滚动限额来源
  // ----------------------------------------------------------
  /** 调用 quotaSourcePresets 端点并返回后端统一 data 载荷。 */
  quotaSourcePresets: () => data(request.get('/provider-quota-source-presets')),
  /** 调用 quotaSources 端点并返回后端统一 data 载荷。 */
  quotaSources: (params) => data(request.get('/provider-quota-sources', { params })),
  /** 调用 createQuotaSource 端点并返回后端统一 data 载荷。 */
  createQuotaSource: (body) => data(request.post('/provider-quota-sources', body)),
  /** 调用 updateQuotaSource 端点并返回后端统一 data 载荷。 */
  updateQuotaSource: (sourceId, body) =>
    data(request.patch(`/provider-quota-sources/${sourceId}`, body)),
  /** 调用 testQuotaSource 端点并返回后端统一 data 载荷。 */
  testQuotaSource: (sourceId, body) =>
    data(request.post(`/provider-quota-sources/${sourceId}/test`, body)),
  /** 调用 deleteQuotaSource 端点并返回后端统一 data 载荷。 */
  deleteQuotaSource: (sourceId, params) =>
    data(request.delete(`/provider-quota-sources/${sourceId}`, { params })),
  /** 调用 bindQuotaSource 端点并返回后端统一 data 载荷。 */
  bindQuotaSource: (accountId, body, params) =>
    data(request.put(`/provider-accounts/${accountId}/quota-source`, body, { params })),

  // ----------------------------------------------------------
  // 号池与成员
  // ----------------------------------------------------------
  /** 调用 accountPools 端点并返回后端统一 data 载荷。 */
  accountPools: (params) => data(request.get('/account-pools', { params })),
  /** 调用 createAccountPool 端点并返回后端统一 data 载荷。 */
  createAccountPool: (body) => data(request.post('/account-pools', body)),
  /** 调用 updateAccountPool 端点并返回后端统一 data 载荷。 */
  updateAccountPool: (poolId, body) => data(request.patch(`/account-pools/${poolId}`, body)),
  /** 调用 deleteAccountPool 端点并返回后端统一 data 载荷。 */
  deleteAccountPool: (poolId, params) =>
    data(request.delete(`/account-pools/${poolId}`, { params })),
  /** 调用 poolMemberships 端点并返回后端统一 data 载荷。 */
  poolMemberships: (poolId, params) =>
    data(request.get(`/account-pools/${poolId}/memberships`, { params })),
  /** 调用 addPoolMembership 端点并返回后端统一 data 载荷。 */
  addPoolMembership: (poolId, body, params) =>
    data(request.post(`/account-pools/${poolId}/memberships`, body, { params })),
  /** 调用 updatePoolMembership 端点并返回后端统一 data 载荷。 */
  updatePoolMembership: (poolId, membershipId, body) =>
    data(request.patch(`/account-pools/${poolId}/memberships/${membershipId}`, body)),
  /** 调用 deletePoolMembership 端点并返回后端统一 data 载荷。 */
  deletePoolMembership: (poolId, membershipId, params) =>
    data(request.delete(`/account-pools/${poolId}/memberships/${membershipId}`, { params })),
  /** 号池可用性汇总（替代旧跨单位 capacity 汇总）。 */
  poolAvailabilitySummary: (poolId, params) =>
    data(request.get(`/account-pools/${poolId}/availability-summary`, { params })),

  // ----------------------------------------------------------
  // 供应商比例硬上限（provider usage cap）
  // ----------------------------------------------------------
  /** 调用 providerUsageCapPolicies 端点并返回后端统一 data 载荷。 */
  providerUsageCapPolicies: (params) =>
    data(request.get('/provider-usage-cap-policies', { params })),
  /** 调用 providerUsageCapPolicy 端点并返回后端统一 data 载荷。 */
  providerUsageCapPolicy: (policyId, params) =>
    data(request.get(`/provider-usage-cap-policies/${policyId}`, { params })),
  /** 调用 createProviderUsageCapPolicy 端点并返回后端统一 data 载荷。 */
  createProviderUsageCapPolicy: (body) =>
    data(request.post('/provider-usage-cap-policies', body)),
  /** 调用 updateProviderUsageCapPolicy 端点并返回后端统一 data 载荷。 */
  updateProviderUsageCapPolicy: (policyId, body) =>
    data(request.patch(`/provider-usage-cap-policies/${policyId}`, body)),
  /** 调用 addProviderUsageCapPolicyLines 端点并返回后端统一 data 载荷。 */
  addProviderUsageCapPolicyLines: (policyId, body) =>
    data(request.post(`/provider-usage-cap-policies/${policyId}/lines`, body)),
  /** 发布前校验 ratio 精确求和为 1，普通版本下一周期生效。 */
  publishProviderUsageCapPolicy: (policyId, body) =>
    data(request.post(`/provider-usage-cap-policies/${policyId}/publish`, body || null)),
  /** 调用 providerUsageCapProjections 端点并返回后端统一 data 载荷。 */
  providerUsageCapProjections: (params) =>
    data(request.get('/provider-usage-cap-projections', { params })),
  /** 调用 providerUsageCapReservations 端点并返回后端统一 data 载荷。 */
  providerUsageCapReservations: (params) =>
    data(request.get('/provider-usage-cap-reservations', { params })),
  /** 调用 resolveProviderUsageCapPolicy 端点并返回后端统一 data 载荷。 */
  resolveProviderUsageCapPolicy: (params) =>
    data(request.get('/provider-usage-cap-policy-resolution', { params })),

  // ----------------------------------------------------------
  /** Detail and local usage are loaded only for the selected account. */
  accountQuota: (accountId, params) => data(request.get(`/provider-accounts/${accountId}/quota-detail`, { params })),
  accountUsage: (accountId, params) => data(request.get(`/provider-accounts/${accountId}/usage-summary`, { params })),
  previewQuotaSource: (body) => data(request.post('/provider-quota-sources/preview', body))

}

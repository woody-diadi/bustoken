/**
 * ============================================
 * 治理域 API（governance）
 * ============================================
 *
 * 承接重构方案 14.3 的治理接口：QUOTA-EQ 额度账户、流水、周期策略、
 * 周期与等待队列、Key 签发/领取/吊销/轮换，以及组织（企业/部门/项目）
 * 与项目资金链写操作。
 *
 * 约定：
 *   - 所有金额字段为 amount_quota_eq / quota_eq_amount 的 Decimal 字符串。
 *   - 所有资金写操作携带 Idempotency-Key（未传入时自动生成；
 *     同一用户操作的安全重试必须复用同一个 key）。
 *   - expected_source_quota_account_id 仅作并发断言，不是资金路由指令。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data, idempotencyConfig } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const governance = {
  // ----------------------------------------------------------
  // 额度账户与余额（QUOTA-EQ）
  // ----------------------------------------------------------
  /** 调用 quotaAccounts 端点并返回后端统一 data 载荷。 */
  quotaAccounts: (params) => data(request.get('/quota-accounts', { params })),
  /** 调用 quotaAccountBalance 端点并返回后端统一 data 载荷。 */
  quotaAccountBalance: (accountId, params) =>
    data(request.get(`/quota-accounts/${accountId}/balance`, { params })),

  // ----------------------------------------------------------
  // 额度流水
  // ----------------------------------------------------------
  /** 调用 quotaTransactions 端点并返回后端统一 data 载荷。 */
  quotaTransactions: (params) => data(request.get('/quota-transactions', { params })),
  /** 调用 allocateQuota 端点并返回后端统一 data 载荷。 */
  allocateQuota: (body, idempotencyKey) =>
    data(request.post('/quota-transactions/allocate', body, idempotencyConfig(idempotencyKey, 'quota-allocate'))),
  /** 调用 adjustQuota 端点并返回后端统一 data 载荷。 */
  adjustQuota: (body, idempotencyKey) =>
    data(request.post('/quota-transactions/adjust', body, idempotencyConfig(idempotencyKey, 'quota-adjust'))),
  /** 调用 reclaimQuota 端点并返回后端统一 data 载荷。 */
  reclaimQuota: (body, idempotencyKey) =>
    data(request.post('/quota-transactions/reclaim', body, idempotencyConfig(idempotencyKey, 'quota-reclaim'))),

  // ----------------------------------------------------------
  // 周期策略与周期
  // ----------------------------------------------------------
  /** 调用 quotaCyclePolicies 端点并返回后端统一 data 载荷。 */
  quotaCyclePolicies: (params) => data(request.get('/quota-cycle-policies', { params })),
  /** 调用 createQuotaCyclePolicy 端点并返回后端统一 data 载荷。 */
  createQuotaCyclePolicy: (body) => data(request.post('/quota-cycle-policies', body)),
  /** 调用 updateQuotaCyclePolicy 端点并返回后端统一 data 载荷。 */
  updateQuotaCyclePolicy: (policyId, body, params) =>
    data(request.patch(`/quota-cycle-policies/${policyId}`, body, { params })),
  /** 调用 quotaCycles 端点并返回后端统一 data 载荷。 */
  quotaCycles: (params) => data(request.get('/quota-cycles', { params })),
  /** 调用 closeQuotaCycle 端点并返回后端统一 data 载荷。 */
  closeQuotaCycle: (cycleId, body, idempotencyKey, params) =>
    data(request.post(`/quota-cycles/${cycleId}/close`, body || null, { ...idempotencyConfig(idempotencyKey, 'cycle-close'), params })),
  /** 调用 quotaCycleWaitingRequests 端点并返回后端统一 data 载荷。 */
  quotaCycleWaitingRequests: (params) =>
    data(request.get('/quota-cycle-waiting-requests', { params })),

  // ----------------------------------------------------------
  // Key 签发与生命周期
  // ----------------------------------------------------------
  /** 调用 accessKeyOwnerCandidates 端点并返回后端统一 data 载荷。 */
  accessKeyOwnerCandidates: (params) =>
    data(request.get('/access-key-owner-candidates', { params })),
  /** 调用 accessKeyIssuances 端点并返回后端统一 data 载荷。 */
  accessKeyIssuances: (params, key) => data(request.get('/access-key-issuances', {
    params, ...(key ? { headers: { 'Idempotency-Key': key } } : {})
  })),
  /** 调用 createAccessKeyIssuance 端点并返回后端统一 data 载荷。 */
  createAccessKeyIssuance: (body, idempotencyKey) =>
    data(request.post('/access-key-issuances', body, idempotencyConfig(idempotencyKey, 'key-issuance'))),
  /** 调用 claimAccessKeyIssuance 端点并返回后端统一 data 载荷。 */
  claimAccessKeyIssuance: (issuanceId, idempotencyKey, params) =>
    data(request.post(`/access-key-issuances/${issuanceId}/claim`, null, { ...idempotencyConfig(idempotencyKey, 'key-claim'), params })),
  /** 调用 cancelAccessKeyIssuance 端点并返回后端统一 data 载荷。 */
  cancelAccessKeyIssuance: (issuanceId, params) =>
    data(request.post(`/access-key-issuances/${issuanceId}/cancel`, null, { params })),
  /** 调用 accessKeys 端点并返回后端统一 data 载荷。 */
  accessKeys: (params) => data(request.get('/access-keys', { params })),
  /** 调用 revokeAccessKey 端点并返回后端统一 data 载荷。 */
  revokeAccessKey: (keyId, params) =>
    data(request.post(`/access-keys/${keyId}/revoke`, null, { params })),
  /** 调用 rotateAccessKey 端点并返回后端统一 data 载荷。 */
  rotateAccessKey: (keyId, body, idempotencyKey, params) =>
    data(request.post(`/access-keys/${keyId}/rotate`, body || null, { ...idempotencyConfig(idempotencyKey, 'key-rotate'), params })),

  // ----------------------------------------------------------
  // 组织：企业、部门、项目
  // ----------------------------------------------------------
  /** 调用 enterprises 端点并返回后端统一 data 载荷。 */
  enterprises: (params) => data(request.get('/enterprises', { params })),
  /** 调用 createEnterprise 端点并返回后端统一 data 载荷。 */
  createEnterprise: (body) => data(request.post('/enterprises', body)),
  /** 调用 updateEnterprise 端点并返回后端统一 data 载荷。 */
  updateEnterprise: (enterpriseId, body) =>
    data(request.put(`/enterprises/${enterpriseId}`, body)),
  /** 调用 toggleEnterprise 端点并返回后端统一 data 载荷。 */
  toggleEnterprise: (enterpriseId, body) =>
    data(request.put(`/enterprises/${enterpriseId}/toggle`, body)),
  /** 调用 departments 端点并返回后端统一 data 载荷。 */
  departments: (params) => data(request.get('/departments', { params })),
  /** 调用 createDepartment 端点并返回后端统一 data 载荷。 */
  createDepartment: (body) => data(request.post('/departments', body)),
  /** 调用 updateDepartment 端点并返回后端统一 data 载荷。 */
  updateDepartment: (departmentId, body) =>
    data(request.patch(`/departments/${departmentId}`, body)),
  /** 调用 projects 端点并返回后端统一 data 载荷。 */
  projects: (params) => data(request.get('/projects', { params })),
  /** 调用 createProject 端点并返回后端统一 data 载荷。 */
  createProject: (body) => data(request.post('/projects', body)),
  /** Only a planned project may start accepting employee authorizations. */
  activateProject: (projectId, params) =>
    data(request.post(`/projects/${projectId}/activate`, null, { params })),
  /** 调用 endProject 端点并返回后端统一 data 载荷。 */
  endProject: (projectId, params) =>
    data(request.post(`/projects/${projectId}/end`, null, { params })),
  /**
   * 关闭项目：无 destination 参数，目标由后端按固定 parent 推导；
   * 幂等返回同一 closure。
   */
  closeProject: (projectId, body, idempotencyKey, params) =>
    data(request.post(`/projects/${projectId}/close`, body || null, { ...idempotencyConfig(idempotencyKey, 'project-close'), params })),
  /** 调用 successorProject 端点并返回后端统一 data 载荷。 */
  successorProject: (projectId, body, params) =>
    data(request.post(`/projects/${projectId}/successor`, body, { params })),
  /** 调用 projectDepartmentAllocations 端点并返回后端统一 data 载荷。 */
  projectDepartmentAllocations: (projectId, params) =>
    data(request.get(`/projects/${projectId}/department-allocations`, { params })),
  /** 调用 allocateProjectDepartment 端点并返回后端统一 data 载荷。 */
  allocateProjectDepartment: (projectId, body, idempotencyKey) =>
    data(request.post(`/projects/${projectId}/department-allocations`, body, idempotencyConfig(idempotencyKey, 'project-dept-allocate'))),
  /** 调用 allocateProjectQuota 端点并返回后端统一 data 载荷。 */
  allocateProjectQuota: (projectId, body, idempotencyKey) =>
    data(request.post(`/projects/${projectId}/quota-allocations`, body, idempotencyConfig(idempotencyKey, 'project-allocate'))),
  /** 调用 adjustProjectQuota 端点并返回后端统一 data 载荷。 */
  adjustProjectQuota: (projectId, body, idempotencyKey) =>
    data(request.post(`/projects/${projectId}/quota-adjustments`, body, idempotencyConfig(idempotencyKey, 'project-adjust')))
}

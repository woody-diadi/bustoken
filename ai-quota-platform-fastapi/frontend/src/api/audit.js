/**
 * ============================================
 * 审计完整性校验与合规报告 API
 * ============================================
 *
 * 覆盖合规汇总、完整性校验任务、合规报告生成与下载。
 * 写操作通过 idempotencyConfig 注入 Idempotency-Key。
 *
 * 导出：auditCompliance
 */
/** Typed client for audit logs, integrity verification, and compliance reports. */
import request from '../utils/request'
// 复用 ../utils/download 的正式接口，避免在本模块复制其实现
import { downloadBlob } from '../utils/download'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data, idempotencyConfig } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const auditCompliance = {
  /** 合规汇总。 @param {Object} params @returns {Promise<*>} */
  summary: (params) => data(request.get('/audit/compliance/summary', { params })),
  /** @param {Object} params @returns {Promise<*>} */
  listVerifications: (params) => data(request.get('/audit/integrity-verifications', { params })),
  /** @param {number|string} runId @returns {Promise<*>} */
  getVerification: (runId) => data(request.get(`/audit/integrity-verifications/${runId}`)),
  /** @param {Object} body @param {string} [idempotencyKey] @returns {Promise<*>} */
  createVerification: (body, idempotencyKey) =>
    data(request.post('/audit/integrity-verifications', body, idempotencyConfig(idempotencyKey, 'audit-verify'))),
  /** @param {number|string} runId @param {string} [idempotencyKey] @returns {Promise<*>} */
  retryVerification: (runId, idempotencyKey) =>
    data(request.post(`/audit/integrity-verifications/${runId}/retry`, null, idempotencyConfig(idempotencyKey, 'audit-verify-retry'))),
  /** 合规报告列表。 @param {Object} params @returns {Promise<*>} */
  listReports: (params) => data(request.get('/audit/compliance-reports', { params })),
  /** @param {number|string} reportId @returns {Promise<*>} */
  getReport: (reportId) => data(request.get(`/audit/compliance-reports/${reportId}`)),
  /** @param {Object} body @param {string} [idempotencyKey] @returns {Promise<*>} */
  createReport: (body, idempotencyKey) =>
    data(request.post('/audit/compliance-reports', body, idempotencyConfig(idempotencyKey, 'audit-report'))),
  /** 下载报告二进制，不解包 {data}。 @param {number|string} reportId @returns {Promise} */
  downloadReport: (reportId, signal) =>
    downloadBlob(`/audit/compliance-reports/${reportId}/download`, undefined, signal)
}

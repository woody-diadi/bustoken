/**
 * ============================================
 * SLA 运营看板与探测 / 报告 API
 * ============================================
 *
 * 汇总、趋势、账号健康、主动探测与报告下载。
 * 生成类写操作自动带 Idempotency-Key。
 *
 * 导出：slaOperations
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ../utils/download 的正式接口，避免在本模块复制其实现
import { downloadBlob } from '../utils/download'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'
// 复用 ../utils/idempotency 的正式接口，避免在本模块复制其实现
import { createIdempotencyKey } from '../utils/idempotency'

/**
 * SLA 运营接口集合。
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const slaOperations = {
  /** @param {Object} params @returns {Promise<*>} */
  summary: (params) => data(request.get('/operations/sla/summary', { params })),
  /** SLA 趋势序列。 @param {Object} params @returns {Promise<*>} */
  trends: (params) => data(request.get('/operations/sla/trends', { params })),
  /** 供应账号健康度。 @param {Object} params @returns {Promise<*>} */
  accountHealth: (params) => data(request.get('/operations/sla/account-health', { params })),
  /** 创建探测任务，必须带幂等键。 @param {Object} body @returns {Promise<*>} */
  createProbe: (body) => data(request.post('/operations/sla/probes', body, { headers: { 'Idempotency-Key': createIdempotencyKey('sla-probe') } })),
  /** @param {number|string} probeId @returns {Promise<*>} */
  probe: (probeId) => data(request.get(`/operations/sla/probes/${probeId}`)),
  /** 探测/SLA 事件流水。 @param {Object} params @returns {Promise<*>} */
  events: (params) => data(request.get('/operations/sla/events', { params })),
  /**
   * 创建报告。mode=generate 时才注入幂等键，避免预览/草稿误占键。
   * @param {{ mode?: string }} body
   * @returns {Promise<*>}
   */
  createReport: (body) => data(request.post('/operations/sla/reports', body, body.mode === 'generate' ? { headers: { 'Idempotency-Key': createIdempotencyKey('sla-report') } } : undefined)),
  /** 报告列表。 @param {Object} params @returns {Promise<*>} */
  reports: (params) => data(request.get('/operations/sla/reports', { params })),
  /** @param {number|string} reportId @returns {Promise<*>} */
  report: (reportId) => data(request.get(`/operations/sla/reports/${reportId}`)),
  /** 下载报告二进制，不解包 {data}。 @param {number|string} reportId @returns {Promise} */
  downloadReport: (reportId, signal) => downloadBlob(`/operations/sla/reports/${reportId}/download`, undefined, signal)
}

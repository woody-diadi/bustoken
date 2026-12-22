/**
 * ============================================
 * 企业告警场景 / 策略 / 事件 API
 * ============================================
 *
 * 覆盖企业自有告警：场景、接收人候选、策略 CRUD、事件与站内信。
 *
 * 导出：enterpriseAlerts
 */
/** Enterprise-owned alert scenario and policy API. */
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

/**
 * 企业告警接口集合。
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const enterpriseAlerts = {
  /** @param {Object} [params] @returns {Promise<*>} 告警场景列表 */
  scenarios: (params = {}) => data(request.get('/enterprise-alerting/scenarios', { params })),
  /** @param {Object} [params] @returns {Promise<*>} 可接收告警的用户/渠道候选 */
  recipientCandidates: (params = {}) => data(request.get('/enterprise-alerting/recipient-candidates', { params })),
  /** @param {Object} [params] @returns {Promise<*>} 告警策略列表 */
  policies: (params = {}) => data(request.get('/enterprise-alerting/policies', { params })),
  /** @param {Object} body @returns {Promise<*>} */
  createPolicy: (body) => data(request.post('/enterprise-alerting/policies', body)),
  /** @param {number|string} policyId @param {Object} body @returns {Promise<*>} */
  updatePolicy: (policyId, body) => data(request.put(`/enterprise-alerting/policies/${policyId}`, body)),
  /** @param {number|string} policyId @param {Object} [params] @returns {Promise<*>} */
  removePolicy: (policyId, params = {}) => data(request.delete(`/enterprise-alerting/policies/${policyId}`, { params })),
  /** @param {Object} [params] @returns {Promise<*>} 告警事件流水 */
  events: (params = {}) => data(request.get('/enterprise-alerting/events', { params })),
  /** @param {Object} [params] @returns {Promise<*>} 站内信收件箱 */
  inbox: (params = {}) => data(request.get('/enterprise-alerting/inbox', { params })),
  /** @param {number|string} itemId @returns {Promise<*>} */
  markInboxRead: (itemId) => data(request.post(`/enterprise-alerting/inbox/${itemId}/read`))
}

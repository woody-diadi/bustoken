/**
 * ============================================
 * 内容安全工作台 API
 * ============================================
 *
 * 工作区配置、发布/回滚、文本/文件预检、事件统计、供应商诊断与缓存刷新。
 * 预检超时拉长到 120s，避免大文件/外审供应商慢响应被前端掐断。
 *
 * 导出：contentSafety
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'

/** 解包内容安全接口的统一 data 响应。 */
import { data } from './client'

/**
 * 内容安全接口集合。
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const contentSafety = {
  /** @param {Object} [params] @returns {Promise<*>} */
  workspace: (params = {}) => data(request.get('/content-safety/workspace', { params })),
  /** @param {Object} body @returns {Promise<*>} */
  saveWorkspace: (body) => data(request.put('/content-safety/workspace', body)),
  /**
   * 发布工作区配置；有幂等键时才注入请求头。
   * @param {Object} body
   * @param {string} [idempotencyKey]
   * @returns {Promise<*>}
   */
  publish: (body, idempotencyKey) => data(request.post('/content-safety/publish', body, {
    headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {}
  })),
  /** @param {Object} body @returns {Promise<*>} */
  rollback: (body) => data(request.post('/content-safety/rollback', body)),
  /** 文本预检，超时 120s。 @param {Object} body @returns {Promise<*>} */
  previewText: (body) => data(request.post('/content-safety/previews/text', body, { timeout: 120000 })),
  /** 文件预检，multipart + 120s。 @param {Object} body FormData @returns {Promise<*>} */
  previewFile: (body) => data(request.post('/content-safety/previews/files', body, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000
  })),
  /** 内容安全事件流水。 @param {Object} [params] @returns {Promise<*>} */
  events: (params = {}) => data(request.get('/content-safety/events', { params })),
  /** Read-only evidence-chain and checkpoint verification. */
  integrity: (params = {}) => data(request.get('/content-safety/integrity', { params })),
  /** 拦截/放行统计。 @param {Object} [params] @returns {Promise<*>} */
  statistics: (params = {}) => data(request.get('/content-safety/statistics', { params })),
  /** Internal review consumption, separate from customer billing. */
  reviewUsage: (params = {}) => data(request.get('/content-safety/review-usage', { params })),
  /** @param {number|string} providerId @param {Object} body @returns {Promise<*>} */
  diagnoseProvider: (providerId, body) => data(request.post(`/content-safety/providers/${providerId}/diagnostics`, body, { timeout: 120000 })),
  /** @param {number|string} providerId @param {Object} body @returns {Promise<*>} */
  updateProviderCredential: (providerId, body) => data(request.put(`/content-safety/providers/${providerId}/credential`, body)),
  /** @param {Object} body @returns {Promise<*>} */
  refreshCache: (body) => data(request.post('/content-safety/cache-refreshes', body))
}

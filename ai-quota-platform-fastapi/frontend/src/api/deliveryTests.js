/**
 * ============================================
 * 通知渠道 / 导出计划投递测试 API
 * ============================================
 *
 * 对已保存配置或草稿做试投递，并查询历史测试记录。
 *
 * 导出：deliveryTests
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

/**
 * 投递测试接口集合。
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const deliveryTests = {
  /** @param {number|string} id 渠道 ID @param {Object} [body] @returns {Promise<*>} */
  testChannel: (id, body = {}) => data(request.post(`/notifications/channels/${id}/tests`, body)),
  /** @param {Object} body 未保存的渠道草稿 @returns {Promise<*>} */
  testChannelDraft: (body) => data(request.post('/notifications/channel-drafts/tests', body)),
  /** @param {number|string} id 导出计划 ID @param {Object} [body] @returns {Promise<*>} */
  testSchedule: (id, body = {}) => data(request.post(`/exports/schedules/${id}/tests`, body)),
  /** @param {Object} body 未保存的计划草稿 @returns {Promise<*>} */
  testScheduleDraft: (body) => data(request.post('/exports/schedule-drafts/tests', body)),
  /** @param {Object} [params] @returns {Promise<*>} */
  list: (params = {}) => data(request.get('/delivery-tests', { params })),
  /** @param {number|string} id @param {Object} [params] @returns {Promise<*>} */
  get: (id, params = {}) => data(request.get(`/delivery-tests/${id}`, { params }))
}

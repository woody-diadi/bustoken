/**
 * ============================================
 * 模型路由策略与发布 API
 * ============================================
 *
 * 策略 CRUD、校验/仿真、发布与回滚、以及路由分析。
 *
 * 导出：routing
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'

/** 解包路由治理接口的统一 data 响应。 */
import { data } from './client'

/**
 * 路由治理接口集合。
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const routing = {
  /** @param {Object} params @returns {Promise<*>} */
  policies: params => data(request.get('/routing/policies', { params })),
  /** @param {Object} body @returns {Promise<*>} */
  createPolicy: body => data(request.post('/routing/policies', body)),
  /** @param {number|string} id @param {Object} body @returns {Promise<*>} */
  updatePolicy: (id, body) => data(request.put(`/routing/policies/${id}`, body)),
  simulate: body => data(request.post('/routing/simulations', body)),
}

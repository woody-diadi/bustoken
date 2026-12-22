/**
 * ============================================
 * 平台管理配置与归档 API
 * ============================================
 *
 * 通用 /management/{resource} CRUD，以及存储策略/归档批次。
 * 写操作会补 comment，满足后端操作历史审计字段。
 *
 * 导出：management
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'

/** 解包后端统一响应，供管理域接口复用。 */
import { data } from './client'

/** 在写操作请求体中补充审计所需的操作说明。 */
const withComment = (body, comment) => ({
  ...(body || {}),
  comment: body?.comment || comment
})

/**
 * 管理域接口集合。
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const management = {
  /**
   * 分页列出某类管理资源。
   * @param {string} resource 资源名，如 provider-models
   * @param {Object} [params]
   * @returns {Promise<*>}
   */
  list: (resource, params = {}) => data(request.get(`/management/${resource}`, { params })),
  /** @param {string} resource @param {Object} body @returns {Promise<*>} */
  create: (resource, body) => data(request.post(
    `/management/${resource}`,
    withComment(body, `新建管理配置：${resource}`)
  )),
  /** @param {string} resource @param {number|string} id @param {Object} body @returns {Promise<*>} */
  update: (resource, id, body) => data(request.put(
    `/management/${resource}/${id}`,
    withComment(body, `更新管理配置：${resource}`)
  )),
  /** @param {string} resource @param {number|string} id @returns {Promise<*>} */
  remove: (resource, id) => data(request.delete(`/management/${resource}/${id}`, {
    data: { comment: `删除管理配置：${resource}` }
  })),
  /** 从供应商账户同步模型目录。 @param {Object} body @returns {Promise<*>} */
  syncProviderModels: (body) => data(request.post(
    '/management/provider-models/sync',
    withComment(body, '从供应商账户同步模型目录')
  )),
  /** @param {number|string} [enterpriseId] @returns {Promise<*>} */
  getStorageSettings: (enterpriseId) => data(request.get('/management/storage-settings', {
    params: enterpriseId ? { enterprise_id: enterpriseId } : {}
  })),
  /** @param {number|string} [enterpriseId] @param {Object} body @returns {Promise<*>} */
  updateStorageSettings: (enterpriseId, body) => data(request.put('/management/storage-settings', {
    comment: '更新数据存储归档策略',
    ...body
  }, {
    params: enterpriseId ? { enterprise_id: enterpriseId } : {}
  })),
  /** @param {number|string} [enterpriseId] @returns {Promise<*>} */
  getArchiveStatus: (enterpriseId) => data(request.get('/management/archive-status', {
    params: enterpriseId ? { enterprise_id: enterpriseId } : {}
  })),
  /** 手动跑归档，超时 120s。 @param {number|string} [enterpriseId] @returns {Promise<*>} */
  runArchiveNow: (enterpriseId) => data(request.post('/management/archive-runs', {
    comment: '手动执行数据归档批次'
  }, {
    params: enterpriseId ? { enterprise_id: enterpriseId } : {},
    timeout: 120000
  }))
}

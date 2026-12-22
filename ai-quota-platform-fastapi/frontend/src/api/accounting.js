// 复用 ../utils/download 的正式接口，避免在本模块复制其实现
import { downloadBlob } from '../utils/download'
/**
 * ============================================
 * 请求事实与分析查询 API（accounting）
 * ============================================
 *
 * 重构后 accounting 域只保留用量/请求事实与看板分析查询：
 *   - analytics（QUOTA-EQ 治理用量与实际成本已在后端分离，trendMode
 *     使用 quota_eq / actual_cost，不同单位不相加）
 *   - usage、gateway request、provider attempt 事实查询
 *   - dashboard 偏好（retain）
 *
 * 供应、治理、价目表和成本/对账接口分别在 supply.js、governance.js、
 * rates.js、costing.js；旧的 pool/grant/source-lot/budget-account/
 * rate/balance/quota-reset/close-to-* 端点已随后端删除，不提供别名。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const accounting = {
  cacheSummary: (params, signal) => data(request.get('/analytics/cache', { params, signal })),
  // ----------------------------------------------------------
  // 看板分析（治理用量与实际成本分组返回）
  // ----------------------------------------------------------
  /** 调用 overview 端点并返回后端统一 data 载荷。 */
  overview: (params) => data(request.get('/analytics/overview', { params })),
  /** 调用 trend 端点并返回后端统一 data 载荷。 */
  trend: (params) => data(request.get('/analytics/trend', { params })),
  /** 调用 breakdown 端点并返回后端统一 data 载荷。 */
  breakdown: (params) => data(request.get('/analytics/breakdown', { params })),
  /** 调用 sla 端点并返回后端统一 data 载荷。 */
  sla: (params) => data(request.get('/analytics/sla', { params })),

  // ----------------------------------------------------------
  // 看板偏好（retain）
  // ----------------------------------------------------------
  /** 调用 dashboardPreference 端点并返回后端统一 data 载荷。 */
  dashboardPreference: () =>
    data(request.get('/user/preferences/dashboard', { skipErrorMessage: true, timeout: 3000 })),
  /** 调用 saveDashboardPreference 端点并返回后端统一 data 载荷。 */
  saveDashboardPreference: (value) =>
    data(request.put('/user/preferences/dashboard', value, { skipErrorMessage: true, timeout: 3000 })),

  // ----------------------------------------------------------
  // 用量与请求事实
  // ----------------------------------------------------------
  /** usage 事实：QUOTA-EQ、token 明细与 cost 状态分列。 */
  usage: (params) => data(request.get('/usage', { params })),
  /** 用量导出允许完成后端 60 秒有界任务；保留 Blob，且可由页面取消。 */
  usageExport: (params, signal) => downloadBlob('/usage/export', params, signal),
  reconcileUsage: (usageId, body) => data(request.post(`/usage/${usageId}/reconcile`, body)),
  /** 调用 gatewayRequest 端点并返回后端统一 data 载荷。 */
  gatewayRequest: (requestId, params) =>
    data(request.get(`/gateway-requests/${requestId}`, { params })),
}

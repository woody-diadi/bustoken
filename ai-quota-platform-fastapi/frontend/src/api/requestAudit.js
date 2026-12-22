/** Dedicated request arrivals and safe linked evidence. */
import request from '../utils/request'

// 执行当前页面逻辑，保持状态变化可追踪。
export const requestAudit = {
  recordingStatus: () => request.get('/request-audit/recording-status', { timeout: 5000, skipErrorMessage: true }).then(response => response.data),
  list: (params = {}) => request.get('/request-audit', { params }).then(response => response.data),
  detail: (entryId, params = {}) => request.get(`/request-audit/${encodeURIComponent(entryId)}`, { params }).then(response => response.data)
}

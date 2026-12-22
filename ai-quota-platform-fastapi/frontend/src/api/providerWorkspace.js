/** Persist, preview and apply a provider's configuration in an explicit enterprise. */
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const providerWorkspace = {
  readiness: (id, body) => data(request.post(`/providers/${id}/configuration-workspace/readiness`, body)),
  read: (id, params) => data(request.get(`/providers/${id}/configuration-workspace`, { params })),
  save: (id, body) => data(request.post(`/providers/${id}/configuration-workspace/drafts`, body)),
  preview: (id, draftId, body) => data(request.post(`/providers/${id}/configuration-workspace/drafts/${draftId}/preview`, body)),
  apply: (id, draftId, body) => data(request.post(`/providers/${id}/configuration-workspace/drafts/${draftId}/apply`, body)),
  operation: (id, operationId, params) => data(request.get(`/providers/${id}/configuration-workspace/operations/${operationId}`, { params }))
}

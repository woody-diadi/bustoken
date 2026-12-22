/** Owner-only provider message rules; all HTTP calls use the shared audit/auth client. */
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 字段契约仅含 message 匹配与替换，不接受 code/type/HTTP 状态映射。
export const errorMappings = {
  providers: () => data(request.get('/provider-error-mappings/providers')),
  list: (params) => data(request.get('/provider-error-mappings', { params })),
  create: (body) => data(request.post('/provider-error-mappings', body)),
  update: (id, body) => data(request.put(`/provider-error-mappings/${id}`, body)),
  remove: (id) => data(request.delete(`/provider-error-mappings/${id}`)),
  preview: (body) => data(request.post('/provider-error-mappings/preview', body))
}

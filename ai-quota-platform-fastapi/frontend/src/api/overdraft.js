// 复用 ../utils/request 的正式接口，避免在本模块复制其实现
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 导出接口：固定 overdraft 的成员与顺序，使后续处理有明确输入范围
export const overdraft = {
  get: params => data(request.get('/enterprise-overdraft-policy', { params })),
  // The settings page renders localized conflicts and all other save failures inline.
  save: (body, params) => data(request.put('/enterprise-overdraft-policy', body, { params, skipErrorMessage: true })),
  accounts: params => data(request.get('/enterprise-overdraft-policy/accounts', { params })),
}

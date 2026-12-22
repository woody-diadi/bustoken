/** 部署许可 API；人数与文件管理只由后端管理员权限决定。 */
// 响应解包沿用统一客户端，页面不自行解析签名或计算权益。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 所有预览与导入使用同一个完整文件；版本和摘要由服务端重新验证。
export const licensingApi = {
  components: () => data(request.get('/licensing/components')),
  // 公共提醒可取消旧账号请求，并用页面内重试替代轮询错误弹窗。
  status: (config) => data(request.get('/licensing/status', config)),
  capabilities: () => data(request.get('/licensing/capabilities')),
  initialize: () => data(request.post('/licensing/installation')),
  preview: (document) => data(request.post('/licensing/preview', { document })),
  import: (document, preview) => data(request.post('/licensing/import', {
    document, expected_version: preview.installation_version, preview_hash: preview.preview_hash
  }))
}

/** 用户导入文件只发送到受认证的后端，模板下载共用 Blob 清理约定。 */
import request from '../utils/request'
// 复用 ../utils/download 的正式接口，避免在本模块复制其实现
import { downloadBlob } from '../utils/download'

// 导出接口：固定 userImportApi 的成员与顺序，使后续处理有明确输入范围
export const userImportApi = {
  // 模板按当前角色生成，不需要查询或导出已有用户。
  template: () => downloadBlob('/users/import/template'),
  // 200 行密码散列与事务提交需要较长时间；行级错误由对话框统一呈现。
  upload: form => request.post('/users/import', form, { timeout: 120000, skipErrorMessage: true })
}

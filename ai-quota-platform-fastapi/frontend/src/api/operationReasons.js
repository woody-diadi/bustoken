/**
 * 操作原因字典 API。
 *
 * 场景接口提供可用枚举，列表/选项接口供分页和下拉选择使用，
 * 写操作统一通过后端的操作原因校验与审计链路落库。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

/** 操作原因接口集合。 */
export const operationReasons = {
  /** 查询操作原因场景枚举。 */
  scenes: () => data(request.get('/operation-reasons/scenes')),
  /** 按筛选条件分页查询操作原因。 */
  list: (params) => data(request.get('/operation-reasons', { params })),
  /** 查询适用于表单下拉框的操作原因选项。 */
  options: (params) => data(request.get('/operation-reasons/options', { params })),
  /** 创建操作原因字典项。 */
  create: (body) => data(request.post('/operation-reasons', body)),
  /** 更新指定操作原因字典项。 */
  update: (id, body, params) => data(request.patch(`/operation-reasons/${id}`, body, { params }))
}

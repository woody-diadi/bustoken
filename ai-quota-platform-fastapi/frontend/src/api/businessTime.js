// Business calendars are resolved by the authorized enterprise on the server.
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

/** Read the authoritative calendar and natural-period UTC boundaries. */
export const getBusinessTime = enterpriseId => data(request.get('/business-time', {
  params: enterpriseId ? { enterprise_id: enterpriseId } : {}
}))

// 新建企业使用服务端的完整 IANA 目录；默认选项保持部署配置语义。
export const getBusinessTimezones = () => data(request.get('/enterprises/timezones'))

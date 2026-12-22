/**
 * ============================================
 * 远程下拉数据源（LazyRemoteSelect）
 * ============================================
 *
 * 统一分页远程查询与选项 label 生成。大数据量选择器必须走本模块，
 * 禁止改回一次性加载。选项 value 用数据库 ID，label 不得包含裸 ID。
 *
 * 导出：createLookupLoader / enterpriseLookup / lookupLoaders
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { rememberEnterpriseNames } from '../utils/entityDisplay'
// 复用 ../i18n 的正式接口，避免在本模块复制其实现
import i18n from '../i18n'

/**
 * 远程下拉查询（LazyRemoteSelect 数据源）。
 *
 * 重构后变更：
 *   - 旧 budgetAccounts（/budget-accounts）已删除，替换为
 *     quotaAccounts（/quota-accounts，QUOTA-EQ 治理额度账户）。
 *   - 新增 modelCollections、quotaEqRateCatalogs 与账号成本版本查询。
 * 所有大数据量选择器继续使用分页远程查询和 selected-options 缓存，
 * 不允许改回一次性加载。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const endpoints = {
  enterprises: '/enterprises',
  departments: '/departments',
  users: '/users',
  projects: '/projects',
  providers: '/providers',
  providerAccounts: '/provider-accounts',
  accountPools: '/account-pools',
  quotaAccounts: '/quota-accounts',
  modelCollections: '/model-collections',
  quotaEqRateCatalogs: '/quota-eq-rate-catalogs',
  accessKeys: '/access-keys'
}

/** 从 Axios 响应中提取后端统一 data 载荷。 */
function responseData(response) {
  // 结束当前分支并向调用方传递结果或错误。
  return response?.data || {}
}

/**
 * 生成用户可见 label。ID 只作为 option.value，不得拼进文案。
 * @param {string} type
 * @param {Object} item
 * @returns {string}
 */
// 定义 labelFor 的前端行为与交互边界。
function labelFor(type, item) {
  // Database identifiers remain option values only. They must never be
  // included in user-visible labels.
  // 按资源类型选择业务名称字段，并在缺失时回退到本地化占位文案。
  if (type === 'users') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.username || item.email || i18n.global.t('common.unnamedUser')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'projects') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.name || i18n.global.t('common.unnamedProject')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'providers') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.name || i18n.global.t('common.unnamedProvider')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'providerAccounts') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.account_label || item.label || i18n.global.t('common.unnamedProviderAccount')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'accountPools') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.name || i18n.global.t('common.unnamedAccountPool')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'providerModels') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.display_name || item.model_name || i18n.global.t('common.unnamedModel')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'notificationChannels') {
    // 结束当前分支并向调用方传递结果或错误。
    return item.name || i18n.global.t('common.unnamedNotificationChannel')
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'enterprises') {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const name = item.name || i18n.global.t('common.unnamedEnterprise')
    // 结束当前分支并向调用方传递结果或错误。
    return item.is_active === false ? `${name}（${i18n.global.t('common.enterpriseInactive')}）` : name
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'departments') return item.name || i18n.global.t('common.unnamedDepartment')
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'quotaAccounts') return item.name || item.code || i18n.global.t('common.unnamedQuotaAccount')
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'modelCollections') return item.display_name || item.code || i18n.global.t('common.unnamedCollection')
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'quotaEqRateCatalogs') {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const code = item.catalog_code || i18n.global.t('common.unnamedCatalog')
    // 结束当前分支并向调用方传递结果或错误。
    return item.version_no ? `${code} v${item.version_no}` : code
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (type === 'accessKeys') return item.name || i18n.global.t('common.unnamedAccessKey')
  // 结束当前分支并向调用方传递结果或错误。
  return item.name || item.label || item.username || i18n.global.t('common.unnamedOption')
}

/**
 * 创建标准分页远程加载器。
 * @param {string} type endpoints 中的资源类型
 * @param {Object|Function} [fixedParams={}] 固定查询参数或返回参数的函数
 * @returns {(query: Object) => Promise<{items: Array, total: number}>}
 */
// 定义 createLookupLoader 的前端行为与交互边界。
export function createLookupLoader(type, fixedParams = {}) {
  // 结束当前分支并向调用方传递结果或错误。
  return async ({ keyword = '', page = 1, pageSize = 20, ...requestParams } = {}) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const baseParams = typeof fixedParams === 'function' ? fixedParams() : fixedParams
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { ...baseParams, ...requestParams, page, per_page: pageSize }
    // 企业下拉由服务端在分页前排除初始化占位项，总数与结果保持一致。
    if (type === 'enterprises') params.selectable = true
    // 只有非空关键词才加入查询，避免发送无意义的过滤字段。
    if (String(keyword).trim()) params.keyword = String(keyword).trim()
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const response = await request.get(endpoints[type], { params })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = responseData(response)
    // The users API names its page "users". All other directory APIs return "items".
    const rows = type === 'users' ? data.users : data.items
    // 企业选项同时写入名称缓存，供列表中的轻量展示使用。
    if (type === 'enterprises') rememberEnterpriseNames(rows)
    // 结束当前分支并向调用方传递结果或错误。
    return {
      items: rows.map((item) => ({ ...item, value: item.id, label: labelFor(type, item) })),
      total: Number(data.total ?? rows.length)
    }
  }
}

// 执行当前页面逻辑，保持状态变化可追踪。
export const enterpriseLookup = createLookupLoader('enterprises')

/**
 * /management/{resource} 下的分页加载器。
 * @param {string} resource
 * @param {string} type labelFor 使用的类型
 * @returns {(query: Object) => Promise<{items: Array, total: number}>}
 */
// 定义 createManagementLookupLoader 的前端行为与交互边界。
function createManagementLookupLoader(resource, type) {
  // 结束当前分支并向调用方传递结果或错误。
  return async ({ keyword = '', page = 1, pageSize = 20, enterprise_id } = {}) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { page, per_page: pageSize }
    // 根据当前状态选择对应的界面或交互分支。
    if (enterprise_id) params.enterprise_id = enterprise_id
    // 根据当前状态选择对应的界面或交互分支。
    if (String(keyword).trim()) params.keyword = String(keyword).trim()
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const response = await request.get(`/management/${resource}`, { params })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = responseData(response)
    const rows = data.items
    // 结束当前分支并向调用方传递结果或错误。
    return {
      items: rows.map((item) => ({
        ...item,
        value: item.id,
        label: labelFor(type, item)
      })),
      total: Number(data.total ?? rows.length)
    }
  }
}

/** 页面可直接引用的标准远程加载器表。 */
export const lookupLoaders = {
  enterprises: enterpriseLookup,
  providers: createLookupLoader('providers'),
  providerAccounts: createLookupLoader('providerAccounts'),
  accountPools: createLookupLoader('accountPools'),
  quotaAccounts: createLookupLoader('quotaAccounts'),
  modelCollections: createLookupLoader('modelCollections'),
  quotaEqRateCatalogs: createLookupLoader('quotaEqRateCatalogs'),
  accessKeys: createLookupLoader('accessKeys'),
  users: createLookupLoader('users'),
  projects: createLookupLoader('projects'),
  modelCollections: createLookupLoader('modelCollections'),
  providerModels: createManagementLookupLoader('provider-models', 'providerModels'),
  notificationChannels: createManagementLookupLoader('notification-channels', 'notificationChannels')
}

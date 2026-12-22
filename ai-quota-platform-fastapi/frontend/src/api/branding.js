/**
 * ============================================
 * 品牌配置 / 资源 / 域名 API
 * ============================================
 *
 * 按 scope 分流：platform、指定 enterpriseId、或当前登录企业。
 * 草稿保存与发布带幂等键；公开接口 skipErrorMessage，避免未登录页弹错。
 *
 * 导出：branding
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data, idempotencyConfig } from './client'

/**
 * 按作用域选择品牌接口前缀。
 * platform → /platform/branding*
 * 指定企业 → /enterprises/{id}/branding*
 * 否则 → /enterprise/branding*
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const branding = {
  /**
   * 匿名可见品牌（登录页/公开页）。
   * @param {string} [slug] 品牌 slug，空则走默认公开品牌
   * @returns {Promise<*>}
   */
  public: (slug) => data(request.get(slug ? `/public/branding/${encodeURIComponent(slug)}` : '/public/branding', { skipErrorMessage: true })),
  /** 当前登录用户生效品牌。 @returns {Promise<*>} */
  current: () => data(request.get('/branding/current', { skipErrorMessage: true })),
  /** SSO 提供商对应的品牌。 @param {string} providerCode @returns {Promise<*>} */
  ssoProvider: (providerCode) => data(request.get(`/public/branding/sso-provider/${encodeURIComponent(providerCode)}`, { skipErrorMessage: true })),
  /**
   * 读取品牌配置。
   * @param {'platform'|'enterprise'} scope
   * @param {number|string} [enterpriseId]
   * @returns {Promise<*>}
   */
  get: (scope, enterpriseId) => {
    // 平台作用域直接访问平台品牌配置。
    if (scope === 'platform') return data(request.get('/platform/branding'))
    // 提供企业 ID 时访问该企业的品牌配置。
    if (enterpriseId) return data(request.get(`/enterprises/${enterpriseId}/branding`))
    // 其余情况沿用当前登录企业的作用域接口。
    return data(request.get('/enterprise/branding'))
  },
  /**
   * 保存草稿（幂等）。
   * @param {'platform'|'enterprise'} scope
   * @param {number|string} [enterpriseId]
   * @param {Object} body
   * @returns {Promise<*>}
   */
  saveDraft: (scope, enterpriseId, body, key) => {
    const config = idempotencyConfig(key, 'brand-draft')
    // 草稿写入沿用与读取相同的三层作用域分流。
    if (scope === 'platform') return data(request.put('/platform/branding/draft', body, config))
    // 根据当前状态选择对应的界面或交互分支。
    if (enterpriseId) return data(request.put(`/enterprises/${enterpriseId}/branding/draft`, body, config))
    // 结束当前分支并向调用方传递结果或错误。
    return data(request.put('/enterprise/branding/draft', body, config))
  },
  /**
   * 发布品牌（幂等）。
   * @param {'platform'|'enterprise'} scope
   * @param {number|string} [enterpriseId]
   * @param {Object} body
   * @returns {Promise<*>}
   */
  publish: (scope, enterpriseId, body, key) => {
    const config = idempotencyConfig(key, 'brand-publish')
    // 发布请求同样按平台、指定企业、当前企业依次选择端点。
    if (scope === 'platform') return data(request.post('/platform/branding/publish', body, config))
    // 根据当前状态选择对应的界面或交互分支。
    if (enterpriseId) return data(request.post(`/enterprises/${enterpriseId}/branding/publish`, body, config))
    // 结束当前分支并向调用方传递结果或错误。
    return data(request.post('/enterprise/branding/publish', body, config))
  },
  /**
   * 回滚到历史版本。
   * @param {'platform'|'enterprise'} scope
   * @param {number|string} [enterpriseId]
   * @param {Object} body
   * @returns {Promise<*>}
   */
  rollback: (scope, enterpriseId, body) => {
    // 回滚只选择目标作用域，不额外生成幂等配置。
    if (scope === 'platform') return data(request.post('/platform/branding/rollback', body))
    // 根据当前状态选择对应的界面或交互分支。
    if (enterpriseId) return data(request.post(`/enterprises/${enterpriseId}/branding/rollback`, body))
    // 结束当前分支并向调用方传递结果或错误。
    return data(request.post('/enterprise/branding/rollback', body))
  },
  /**
   * 恢复默认品牌。
   * @param {number|string} [enterpriseId]
   * @param {Object} body
   * @returns {Promise<*>}
   */
  restoreDefault: (enterpriseId, body) => enterpriseId
    ? data(request.post(`/enterprises/${enterpriseId}/branding/restore-default`, body))
    : data(request.post('/enterprise/branding/restore-default', body)),
  /**
   * 品牌版本列表。
   * @param {'platform'|'enterprise'} scope
   * @param {number|string} [enterpriseId]
   * @param {Object} params
   * @returns {Promise<*>}
   */
  versions: (scope, enterpriseId, params) => {
    // 版本查询按作用域分流，查询参数原样交给后端。
    if (scope === 'platform') return data(request.get('/platform/branding/versions', { params }))
    // 根据当前状态选择对应的界面或交互分支。
    if (enterpriseId) return data(request.get(`/enterprises/${enterpriseId}/branding/versions`, { params }))
    // 结束当前分支并向调用方传递结果或错误。
    return data(request.get('/enterprise/branding/versions', { params }))
  },
  /**
   * 上传 logo/favicon/背景等资源。
   * @param {'platform'|'enterprise'} scope
   * @param {number|string} [enterpriseId]
   * @param {string} assetType
   * @param {File} file
   * @returns {Promise<*>}
   */
  uploadAsset: (scope, enterpriseId, assetType, file) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const form = new FormData()
    // 通过 form.append 完成 branding 此阶段的边界操作
    form.append('asset_type', assetType)
    // 通过 form.append 完成 branding 此阶段的边界操作
    form.append('file', file)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const config = { headers: { 'Content-Type': 'multipart/form-data' } }
    // 资源上传使用 multipart，并沿用品牌作用域分流。
    if (scope === 'platform') return data(request.post('/platform/branding/assets', form, config))
    // 根据当前状态选择对应的界面或交互分支。
    if (enterpriseId) return data(request.post(`/enterprises/${enterpriseId}/branding/assets`, form, config))
    // 结束当前分支并向调用方传递结果或错误。
    return data(request.post('/enterprise/branding/assets', form, config))
  },
  /** @param {number|string} enterpriseId @returns {Promise<*>} */
  domains: (enterpriseId) => data(request.get(`/enterprises/${enterpriseId}/brand-domains`)),
  /** @param {number|string} enterpriseId @param {Object} body @returns {Promise<*>} */
  createDomain: (enterpriseId, body) => data(request.post(`/enterprises/${enterpriseId}/brand-domains`, body)),
  /** @param {number|string} enterpriseId @param {number|string} domainId @param {Object} body @returns {Promise<*>} */
  verifyDomain: (enterpriseId, domainId, body) => data(request.post(`/enterprises/${enterpriseId}/brand-domains/${domainId}/verify`, body)),
  /** @param {number|string} enterpriseId @param {number|string} domainId @returns {Promise<*>} */
  deleteDomain: (enterpriseId, domainId) => data(request.delete(`/enterprises/${enterpriseId}/brand-domains/${domainId}`))
}

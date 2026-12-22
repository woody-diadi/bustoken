/** Enterprise model collections, direct original prices and optional advanced pricing rules. */
// 引入当前页面所需依赖，保持模块边界清晰。
import request from '../utils/request'
// 复用 ./client 的正式接口，避免在本模块复制其实现
import { data } from './client'

// 执行当前页面逻辑，保持状态变化可追踪。
export const rates = {
  modelsDevProviders: (enterpriseId, params = {}) => data(request.get('/quota-eq-rate-catalogs/models-dev/providers', { params: { ...params, enterprise_id: enterpriseId } })),
  modelsDevModels: (enterpriseId, params) => data(request.get('/quota-eq-rate-catalogs/models-dev/models', { params: { ...params, enterprise_id: enterpriseId } })),
  importModelsDev: (enterpriseId, body) => data(request.post('/quota-eq-rate-catalogs/models-dev/import', { ...body, enterprise_id: enterpriseId })),
  serviceTierPolicy: (enterpriseId) => data(request.get('/management/service-tier-policy', { params: { enterprise_id: enterpriseId } })),
  saveServiceTierPolicy: (enterpriseId, body) => data(request.put('/management/service-tier-policy', body, { params: { enterprise_id: enterpriseId } })),
  dryRunServiceTierPolicy: (enterpriseId, body) => data(request.post('/management/service-tier-policy/dry-run', body, { params: { enterprise_id: enterpriseId } })),
  /** 调用 quotaEqSettings 端点并返回后端统一 data 载荷。 */
  quotaEqSettings: () => data(request.get('/quota-eq-settings')),
  /** 调用 quotaEqValuation 端点并返回后端统一 data 载荷。 */
  quotaEqValuation: () => data(request.get('/quota-eq-valuation')),
  /** 调用 updateQuotaEqValuationPolicy 端点并返回后端统一 data 载荷。 */
  updateQuotaEqValuationPolicy: (body) =>
    data(request.put('/quota-eq-valuation/policy', body)),
  /** 调用 publishQuotaEqConversionRate 端点并返回后端统一 data 载荷。 */
  publishQuotaEqConversionRate: (body) =>
    data(request.post('/quota-eq-valuation/rates', body)),
  previewCollectionSources: (body) => data(request.post('/model-collections/source-preview', body)),
  collectionSources: (params) => data(request.get('/account-model-bindings', { params })),
  modelCollections: (params) => data(request.get('/model-collections', { params })),
  modelCollection: (id, params) => data(request.get(`/model-collections/${id}`, { params })),
  createModelCollection: (body) => data(request.post('/model-collections', body)),
  updateModelCollection: (id, body) => data(request.put(`/model-collections/${id}`, body)),

  // ----------------------------------------------------------
  // 企业模型原价目录：仅维护原币种价格，折算在准入阶段统一冻结。
  // ----------------------------------------------------------
  /** 调用 rateCatalogs 端点并返回后端统一 data 载荷。 */
  rateCatalogs: (enterpriseId, params) => data(request.get('/quota-eq-rate-catalogs', {
    params: { ...params, enterprise_id: enterpriseId }
  })),
  /** 调用 createRateCatalog 端点并返回后端统一 data 载荷。 */
  createRateCatalog: (enterpriseId, body) => data(request.post('/quota-eq-rate-catalogs', {
    ...body,
    enterprise_id: enterpriseId
  })),
  /** 调用 catalogRates 端点并返回后端统一 data 载荷。 */
  catalogRates: (enterpriseId, catalogId, params) =>
    data(request.get(`/quota-eq-rate-catalogs/${catalogId}/rates`, {
      params: { ...params, enterprise_id: enterpriseId }
    })),
  // A parsed document uses the same atomic upsert for manual editing and file import.
  importCatalogPrices: (enterpriseId, body) => data(request.post('/quota-eq-rate-catalogs/import', { ...body, enterprise_id: enterpriseId })),
  // 服务端校验草稿完整性及所基于的目录版本，通过后原子切换企业生效目录。
  publishRateCatalog: (enterpriseId, catalogId) =>
    data(request.post(`/quota-eq-rate-catalogs/${catalogId}/publish`, null, {
      params: { enterprise_id: enterpriseId }
    })),
  /** 调用 retireRateCatalog 端点并返回后端统一 data 载荷。 */
  retireRateCatalog: (enterpriseId, catalogId) =>
    data(request.post(`/quota-eq-rate-catalogs/${catalogId}/retire`, null, {
      params: { enterprise_id: enterpriseId }
    })),

  // 供应商规则维护倍率和日历；按量试算通过企业原价目录与统一折算组成完整价格。
  /** 调用 pricingRules 端点并返回后端统一 data 载荷。 */
  pricingRules: (enterpriseId, params) =>
    data(request.get('/quota-eq-pricing-rules', {
      params: { ...params, enterprise_id: enterpriseId }
    })),
  /** 调用 pricingRule 端点并返回后端统一 data 载荷。 */
  pricingRule: (enterpriseId, ruleId) =>
    data(request.get(`/quota-eq-pricing-rules/${ruleId}`, {
      params: { enterprise_id: enterpriseId }
    })),
  /** 调用 createPricingRule 端点并返回后端统一 data 载荷。 */
  createPricingRule: (enterpriseId, body) =>
    data(request.post('/quota-eq-pricing-rules', { ...body, enterprise_id: enterpriseId })),
  /** 调用 simulatePricingRule 端点并返回后端统一 data 载荷。 */
  simulatePricingRule: (enterpriseId, ruleId, body) =>
    data(request.post(`/quota-eq-pricing-rules/${ruleId}/simulate`, {
      ...body,
      enterprise_id: enterpriseId
    })),
  /** 调用 publishPricingRule 端点并返回后端统一 data 载荷。 */
  publishPricingRule: (enterpriseId, ruleId) =>
    data(request.post(`/quota-eq-pricing-rules/${ruleId}/publish`, null, {
      params: { enterprise_id: enterpriseId }
    })),
  // 预览摘要绑定目录价格、规则内容和当前生效版本，确认后由一个事务发布。
  previewPricingPublication: (enterpriseId, body) =>
    data(request.post('/quota-eq-pricing-rules/publication/preview', body, { params: { enterprise_id: enterpriseId } })),
  // 组合或单项均只发一次写请求，不能在浏览器串联两个独立发布接口。
  publishPricingPublication: (enterpriseId, body) =>
    data(request.post('/quota-eq-pricing-rules/publication/publish', body, { params: { enterprise_id: enterpriseId } })),
  /** 调用 retirePricingRule 端点并返回后端统一 data 载荷。 */
  retirePricingRule: (enterpriseId, ruleId) =>
    data(request.post(`/quota-eq-pricing-rules/${ruleId}/retire`, null, {
      params: { enterprise_id: enterpriseId }
    }))
}

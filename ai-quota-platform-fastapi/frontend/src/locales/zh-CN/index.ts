// 复用 ./overdraft.json 的正式接口，避免在本模块复制其实现
import overdraft from './overdraft.json'
// 复用 ./account_health.json 的正式接口，避免在本模块复制其实现
import accountHealth from './account_health.json'
// 复用 ./cacheAnalytics.json 的正式接口，避免在本模块复制其实现
import cacheAnalytics from './cacheAnalytics.json'
// 复用 ./protocolHeaders.json 的正式接口，避免在本模块复制其实现
import protocolHeaders from './protocolHeaders.json'
// 复用 ./simplification.json 的正式接口，避免在本模块复制其实现
import simplification from './simplification.json'
// Usage-based billing shares one vocabulary across original prices and supplier calendars.
import payg from "./payg.json"
// 授权目录、动作状态与管理流程共用完整的中英文提示。
import licensing from './licensing.json'
// 企业主错误映射与响应快照共用同一组文案。
import errorMapping from './error_mapping.json'
// 模块说明：实现当前前端模块的职责、状态和交互边界。
import workspace from './workspace.json'
// 复用 ./common.json 的正式接口，避免在本模块复制其实现
import common from './common.json'
// 复用 ./menu.json 的正式接口，避免在本模块复制其实现
import menu from './menu.json'
// 复用 ./errors.json 的正式接口，避免在本模块复制其实现
import errors from './errors.json'
// 复用 ./dashboard.json 的正式接口，避免在本模块复制其实现
import dashboard from './dashboard.json'
// 复用 ./users.json 的正式接口，避免在本模块复制其实现
import users from './users.json'
// 复用 ./rate_limits.json 的正式接口，避免在本模块复制其实现
import rateLimits from './rate_limits.json'
// 复用 ./departments.json 的正式接口，避免在本模块复制其实现
import departments from './departments.json'
// 复用 ./tenants.json 的正式接口，避免在本模块复制其实现
import tenants from './tenants.json'
// 复用 ./role_management.json 的正式接口，避免在本模块复制其实现
import roleManagement from './role_management.json'
// 复用 ./providers.json 的正式接口，避免在本模块复制其实现
import providers from './providers.json'
// 复用 ./providers_more.json 的正式接口，避免在本模块复制其实现
import providersMore from './providers_more.json'
// 复用 ./quotas.json 的正式接口，避免在本模块复制其实现
import quotas from './quotas.json'
// 复用 ./routing.json 的正式接口，避免在本模块复制其实现
import routing from './routing.json'
// 复用 ./audit.json 的正式接口，避免在本模块复制其实现
import audit from './audit.json'
// 复用 ./operation_history.json 的正式接口，避免在本模块复制其实现
import operationHistory from './operation_history.json'
// 复用 ./system_config.json 的正式接口，避免在本模块复制其实现
import systemConfig from './system_config.json'
// 复用 ./api_keys.json 的正式接口，避免在本模块复制其实现
import apiKeys from './api_keys.json'
// 复用 ./usage.json 的正式接口，避免在本模块复制其实现
import usage from './usage.json'
// 复用 ./approvals.json 的正式接口，避免在本模块复制其实现
import approvals from './approvals.json'
// 复用 ./security.json 的正式接口，避免在本模块复制其实现
import security from './security.json'
// 复用 ./ip_whitelist.json 的正式接口，避免在本模块复制其实现
import ipWhitelist from './ip_whitelist.json'
// 复用 ./ip_whitelist_more.json 的正式接口，避免在本模块复制其实现
import ipWhitelistMore from './ip_whitelist_more.json'
// 复用 ./projects.json 的正式接口，避免在本模块复制其实现
import projects from './projects.json'
// 复用 ./model_pricing.json 的正式接口，避免在本模块复制其实现
import modelPricing from './model_pricing.json'
// 复用 ./masking.json 的正式接口，避免在本模块复制其实现
import masking from './masking.json'
// 复用 ./brand.json 的正式接口，避免在本模块复制其实现
import brand from './brand.json'
// 复用 ./enterprise_settings.json 的正式接口，避免在本模块复制其实现
import enterpriseSettings from './enterprise_settings.json'
// 复用 ./tenant_params.json 的正式接口，避免在本模块复制其实现
import tenantParams from './tenant_params.json'
// 复用 ./notifications.json 的正式接口，避免在本模块复制其实现
import notifications from './notifications.json'
// 复用 ./notifications_help.json 的正式接口，避免在本模块复制其实现
import notificationsHelp from './notifications_help.json'
// 复用 ./oa_logs.json 的正式接口，避免在本模块复制其实现
import oaLogs from './oa_logs.json'
// 复用 ./reports.json 的正式接口，避免在本模块复制其实现
import reports from './reports.json'
// 复用 ./compliance.json 的正式接口，避免在本模块复制其实现
import compliance from './compliance.json'
// 复用 ./oa.json 的正式接口，避免在本模块复制其实现
import oa from './oa.json'
// 复用 ./oa_help.json 的正式接口，避免在本模块复制其实现
import oaHelp from './oa_help.json'
// 复用 ./reconciliation.json 的正式接口，避免在本模块复制其实现
import reconciliation from './reconciliation.json'
// 复用 ./content_safety.json 的正式接口，避免在本模块复制其实现
import contentSafety from './content_safety.json'
// 复用 ./sla.json 的正式接口，避免在本模块复制其实现
import sla from './sla.json'
// 复用 ./runtime.json 的正式接口，避免在本模块复制其实现
import runtime from './runtime.json'
// 复用 ./local_inference.json 的正式接口，避免在本模块复制其实现
import localInference from './local_inference.json'
// 复用 ./enterprise_alerting.json 的正式接口，避免在本模块复制其实现
import enterpriseAlerting from './enterprise_alerting.json'
// 复用 ./operation_reasons.json 的正式接口，避免在本模块复制其实现
import operationReasons from './operation_reasons.json'
// 复用 ./subscriptions.json 的正式接口，避免在本模块复制其实现
import subscriptions from './subscriptions.json'

// 合并中文领域语言包；同名键由后续专属模块覆盖通用定义。
export default {
  ...accountHealth,
  ...cacheAnalytics,
  ...protocolHeaders,
  ...simplification,
  // 按量工作区使用独立命名空间，不覆盖订阅或公共菜单文案。
  ...payg,
  // 商业授权语言不覆盖角色权限名称或已有业务模块。
  ...licensing,
  ...errorMapping,
  ...workspace,
  ...common,
  ...menu,
  ...errors,
  ...dashboard,
  ...users,
  ...rateLimits,
  ...departments,
  ...tenants,
  ...roleManagement,
  ...providers,
  providers: { ...providers.providers, ...providersMore.providers },
  ...quotas,
  ...routing,
  ...audit,
  ...operationHistory,
  ...systemConfig,
  ...apiKeys,
  ...usage,
  ...approvals,
  ...security,
  ...ipWhitelist,
  ipWhitelist: { ...ipWhitelist.ipWhitelist, ...ipWhitelistMore.ipWhitelist },
  ...projects,
  ...modelPricing,
  ...masking,
  ...brand,
  ...enterpriseSettings,
  ...overdraft,
  ...tenantParams,
  ...notifications,
  notifications: { ...notifications.notifications, ...notificationsHelp.notifications },
  ...oaLogs,
  ...reports,
  ...compliance,
  ...oa,
  oa: { ...oa.oa, ...oaHelp.oa },
  ...reconciliation,
  ...contentSafety,
  ...sla,
  ...runtime,
  ...localInference,
  ...enterpriseAlerting,
  ...operationReasons,
  ...subscriptions,
}

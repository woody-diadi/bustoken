// 将 API 路径中的业务资源翻译为用户可辨认的名称；权限编码和路径仍原样保留。
const resources = {
  users: '用户', roles: '角色', permissions: '权限目录', enterprises: '企业', enterprise: '企业',
  departments: '部门', projects: '项目', auth: '登录认证', profile: '个人资料', '2fa': '双因素认证',
  'access-keys': '访问密钥', 'access-key-issuances': '密钥授权', 'access-key-owner-candidates': '密钥所有人候选',
  'quota-accounts': '额度账户', 'quota-transactions': '额度流水', 'quota-cycle-policies': '周期策略',
  'quota-cycles': '额度周期', 'quota-cycle-waiting-requests': '周期排队', 'quota-eq-rate-catalogs': '额度价目表',
  'quota-eq-valuation': '额度折算率', 'quota-eq-settings': '额度设置', 'quota-eq-pricing-rules': '额度计价规则',
  'department-allocations': '部门分配', 'quota-adjustments': '额度调整', 'quota-allocations': '额度分配',
  providers: '供应商', 'provider-accounts': '供应商账号', accounts: '账号', 'account-pools': '账号池',
  'provider-attempts': '上游调用', 'provider-quota-sources': '额度查询源', 'provider-quota-source-presets': '查询源预设',
  'provider-usage-cap-policies': '供给占比策略', 'provider-usage-cap-policy-resolution': '供给策略解析',
  'provider-usage-cap-projections': '供给用量投影', 'provider-usage-cap-reservations': '供给预留',
  'provider-statement-items': '供应商账单项', 'model-collections': '企业模型集合',
  'model-provider-center': '模型中心',
  'configuration-workspace': '配置工作台', models: '模型', 'provider-models': '供应商模型',
  'model-matrix': '模型矩阵', 'model-syncs': '模型同步', 'model-bindings': '模型绑定', 'inference-tests': '推理测试',
  'quota-windows': '额度窗口', 'quota-detail': '额度详情', 'quota-source': '额度来源', quota: '额度',
  'usage-summary': '用量摘要', 'window-guardrail-policies': '窗口保护策略', memberships: '成员',
  'pool-memberships': '账号池成员', 'availability-summary': '可用性摘要', 'builtin-presets': '内置预设',
  'subscription-products': '订阅产品', 'subscription-product': '订阅产品', 'subscription-billing-cycles': '订阅账期',
  'subscription-cost-periods': '订阅成本期间', 'cost-versions': '成本版本', costs: '成本',
  'usage-cost-entries': '用量成本流水', 'enterprise-fx-rate-versions': '企业汇率版本', 'financial-budget-periods': '财务预算',
  reconciliation: '对账', 'reconciliation-batches': '对账批次', batches: '批次', matches: '匹配结果',
  'statement-items': '账单项', 'settlement-preview': '结算预览', 'settlement-match': '结算匹配',
  analytics: '用量分析', routing: '智能路由', overview: '总览', trend: '趋势', trends: '趋势', breakdown: '分组分析',
  usage: '用量', logs: '日志', 'gateway-requests': '网关请求', 'request-audit': '请求审计',
  audit: '审计', 'audit-logs': '审计日志', 'compliance-reports': '合规报告', 'integrity-verifications': '完整性验证',
  compliance: '合规', integrity: '完整性', 'operation-history': '操作历史', 'operation-reasons': '操作原因',
  operations: '运营', sla: '服务质量', 'account-health': '账号健康', probes: '探测任务',
  'content-safety': '内容安全', workspace: '工作区', 'network-policies': '网络策略', 'review-usage': '审核用量',
  previews: '预览', files: '文件', text: '文本', 'enterprise-alerting': '企业预警', scenarios: '预警场景',
  'recipient-candidates': '收件人候选', 'delivery-tests': '投递测试', notifications: '通知', channels: '通知通道',
  'channel-drafts': '通知草稿', inbox: '消息收件箱', events: '事件', statistics: '统计',
  approval: '审批', templates: '模板', requests: '申请', tasks: '任务', my: '我的待办', pending: '待处理',
  workflows: '工作流', 'ip-whitelist': 'IP白名单', management: '系统管理', 'local-inference': '本地推理',
  'storage-settings': '存储设置', 'archive-status': '归档状态', 'archive-runs': '归档任务',
  'sso-configs': '单点登录配置', 'oa-configs': '办公系统配置', 'export-schedules': '导出计划',
  'notification-channels': '通知通道', 'employee-oauth-identities': '员工身份绑定', 'oa-offboard-logs': '离职记录',
  branding: '品牌', platform: '平台', assets: '品牌素材', 'brand-domains': '品牌域名',
  'cache-refreshes': '缓存刷新', exports: '导出', schedules: '计划', 'schedule-drafts': '计划草稿',
  integrations: '集成', sso: '单点登录', oa: '办公系统', user: '个人', preferences: '偏好', language: '语言',
  languages: '语言', dashboard: '工作台', reports: '报告', policy: '策略', policies: '策略',
  publications: '发布版本', versions: '版本', drafts: '草稿', draft: '草稿', rollbacks: '回滚记录',
  'rate-lines': '费率明细', rates: '费率', dimensions: '计费维度', 'time-modifiers': '时段倍率',
  limits: '限流配置', balance: '余额', diagnostics: '诊断', credential: '凭据', options: '选项', scenes: '业务场景',
  summary: '摘要', status: '状态', readiness: '就绪状态', health: '健康状态', tests: '测试记录'
}

// 后端路由标签用于目录分组；中文表单不再将英文模块标签直接当作业务名称。
const groups = {
  'QUOTA-EQ Pricing': '额度计价', 'Accounting Facts': '用量与结算事实', 'Local Inference Supply': '本地推理供给',
  'domain-management': '系统配置', 'Accounting Supply': '供给与账号池', 'QUOTA-EQ Catalog': '额度价目表',
  'Accounting Gateway': '推理网关', 'Model and provider center': '模型与供应商中心',
  'Subscription Products': '订阅产品', 'Provider configuration': '供应商配置', 'Accounting Analytics': '用量分析',
  'Request audit': '请求审计', 'Actual Cost': '实际成本', integrations: '集成管理',
  'Enterprise Management': '企业管理', 'Enterprise Branding': '企业品牌', 'Local authentication': '本地认证',
  'Enterprise Alerting': '企业预警', 'Delivery verification': '投递验证', Governance: '额度治理',
  'Smart Routing': '智能路由', 'Two-factor authentication': '双因素认证', 'Operation Reasons': '操作原因',
  'QUOTA-EQ Valuation': '额度折算率'
}

/** 保留父级“功能操作”前缀，仅翻译后端模块名称，不改变模块标识。 */
export const permissionGroupLabel = (label, locale = 'zh-CN') => {
  // 英文界面沿用原目录标签；分隔前缀由调用方现有 i18n 提供。
  if (!locale.startsWith('zh')) return label
  // 经 label.split 准备 parts，供后续状态判断或输出复用
  const parts = label.split(' · ')
  // 同步 parts[parts.length - 1] 的阶段状态，使后续读取反映本次处理结果
  parts[parts.length - 1] = groups[parts.at(-1)] || parts.at(-1)
  // 将 parts、join 交还调用方，结束本次处理路径
  return parts.join(' · ')
}

// 特定操作优先于 HTTP 方法，避免把领取、审批或关账都描述成“新增”。
const actions = {
  claim: '领取', cancel: '取消', revoke: '撤销', rotate: '轮换', publish: '发布', retire: '停用',
  approve: '批准', reject: '拒绝', close: '关闭', end: '结束', successor: '转交负责人',
  allocate: '分配', adjust: '调整', grant: '发放', reclaim: '回收', verify: '验证', retry: '重试',
  preview: '预览', simulate: '仿真', simulations: '仿真', validate: '校验', download: '下载', export: '导出',
  refresh: '刷新', sync: '同步', toggle: '切换启停', enable: '启用', disable: '停用', test: '测试',
  probe: '探测', apply: '应用', rollback: '回滚', 'restore-default': '恢复默认', read: '标为已读',
  'change-password': '修改密码', 'reset-lock': '解除锁定', setup: '设置', reset: '重置',
  login: '登录', logout: '退出登录', match: '匹配', 'apply-cost-adjustments': '应用成本调整', offboard: '处理离职'
}

/** 根据真实接口资源与动作提供简短中文业务标签，避免直接暴露英文 docstring。 */
export const permissionDisplay = (permission, groupLabel, locale = 'zh-CN') => {
  // 菜单沿用导航标签；英文界面保留服务端内容及编码。
  if (permission.kind !== 'function' || !locale.startsWith('zh')) return permission
  // 经 String(permission.path || '').replace(/^\/api\/v\d+\/?… 准备 segments，供后续状态判断或输出复用
  const segments = String(permission.path || '').replace(/^\/api\/v\d+\/?/, '').split('/').filter(Boolean)
  // 经 segments.filter 准备 literals，供后续状态判断或输出复用
  const literals = segments.filter(segment => !segment.startsWith('{'))
  // 经 literals.at 准备 last，供后续状态判断或输出复用
  const last = literals.at(-1)
  // 固定 methodActions 的成员与顺序，使后续处理有明确输入范围
  const methodActions = { GET: '查看', POST: '新增或执行', PUT: '更新', PATCH: '修改', DELETE: '删除' }
  // 业务名称按路径顺序组合并去重；未知扩展仍显示编码及路径，不伪造具体授权语义。
  const names = [...new Set(literals.map(segment => resources[segment]).filter(Boolean))]
  // 保存 resource 的阶段状态，供 permissionDisplay 后续判断与输出使用
  const resource = names.join(' / ') || (/[一-鿿]/.test(groupLabel) ? groupLabel : '业务资源')
  // 保存 action 的阶段状态，供 permissionDisplay 后续判断与输出使用
  const action = actions[last] || methodActions[permission.method] || '操作'
  // 将 permission、label、action、resource、description 交还调用方，结束本次处理路径
  return {
    ...permission,
    label: `${action} · ${resource}`,
    description: `允许对${resource}执行${action}操作；数据范围仍受所属企业、部门及后端权限限制。`
  }
}

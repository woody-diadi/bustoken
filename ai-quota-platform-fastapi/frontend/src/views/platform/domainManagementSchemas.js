/**
 * ============================================
 * 域管理页分组与表单 schema
 * ============================================
 *
 * DomainManagement 按 groups 渲染左侧资源树，schemas 描述各资源字段。
 * tableLabels / fieldLabel 用于表格列头回退。
 *
 * 导出：groups / schemas / tableLabels / fieldLabel
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const option = (label, value) => ({ label, value })

// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseField = {
  path: 'enterprise_id',
  label: '所属企业',
  type: 'lookup',
  lookup: 'enterprises',
  requiredOnCreate: true,
  adminOnly: true,
  disabledOnEdit: true,
  placeholder: '请选择企业',
  help: '平台管理员请选择配置归属的企业；企业管理员自动使用当前企业。',
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const scopeOptions = [
  option('企业', 'enterprise'),
  option('部门', 'department'),
  option('项目', 'project'),
  option('用户', 'user'),
  option('访问密钥', 'access_key'),
  option('供应商', 'provider'),
  option('供应商账户', 'provider_account'),
  option('账户池', 'account_pool'),
  option('治理额度账户', 'quota_account'),
]

// 初始化或更新当前状态，供后续渲染和交互使用。
const statusOptions = [
  option('启用', 'active'),
  option('停用', 'disabled'),
]

// 执行当前页面逻辑，保持状态变化可追踪。
export const groups = [
  {
    key: 'general',
    label: '基础设置',
    resources: [
      { value: 'branding-settings', label: '品牌与外观', panel: 'branding', adminOnly: true },
      { value: 'storage-settings', label: '数据存储', panel: 'storage' },
    ],
  },
  {
    key: 'identity',
    label: '身份与 OA',
    resources: [
      { value: 'sso-configs', label: 'SSO 配置', writable: true },
      { value: 'oa-configs', label: 'OA 配置', writable: true },
    ],
  },
  {
    key: 'data',
    label: '数据与导出',
    resources: [
      { value: 'export-schedules', label: '导出计划', writable: true },
    ],
  },
]

// 执行当前页面逻辑，保持状态变化可追踪。
export const schemas = {
  'sso-configs': {
    description: '配置员工登录使用的 OAuth2 / OIDC 身份提供方。在“新建/编辑”中设置各提供方的“SSO 登录验证已绑定的 2FA”，默认开启；此设置不是全局双因素开关。密钥留空时不会覆盖已有密钥。',
    summary: ['name', 'provider_type', 'code', 'enabled', 'require_two_factor', 'priority'],
    fields: [
      enterpriseField,
      { path: 'provider_type', label: '协议类型', type: 'select', required: true, default: 'oidc', options: [
        option('OpenID Connect (OIDC)', 'oidc'),
        option('OAuth 2.0', 'oauth2'),
        option('OAuth', 'oauth'),
      ] },
      { path: 'code', label: '配置编码', required: true, placeholder: '例如：company-oidc' },
      { path: 'name', label: '显示名称', required: true, placeholder: '例如：企业统一登录' },
      // 放在常用登录设置中，避免被端点与密钥字段埋没。
      { path: 'require_two_factor', label: 'SSO 登录验证已绑定的 2FA', type: 'switch', default: true, span: 2, help: '开启：已绑定 2FA 的账号在本提供方 SSO 登录后继续验证。关闭：仅本提供方 SSO 跳过本地 2FA。不强制未绑定账号进行绑定；账号密码登录仍验证已绑定的 2FA。' },
      { path: 'client_id', label: 'Client ID', required: true },
      { path: 'client_secret', label: 'Client Secret', type: 'password', secret: true, span: 2, help: '仅在新建或需要更换密钥时填写。' },
      { path: 'scopes', label: '授权范围', required: true, default: 'openid profile email', span: 2 },
      { path: 'redirect_uri', label: '回调地址', required: true, span: 2, placeholder: 'https://example.com/oauth/callback' },
      { path: 'issuer_url', label: 'Issuer 地址', span: 2, advanced: true },
      { path: 'discovery_url', label: 'Discovery 地址', span: 2, advanced: true },
      { path: 'authorization_endpoint', label: '授权端点', span: 2, advanced: true },
      { path: 'token_endpoint', label: 'Token 端点', span: 2, advanced: true },
      { path: 'userinfo_endpoint', label: '用户信息端点', span: 2, advanced: true },
      { path: 'jwks_uri', label: 'JWKS 地址', span: 2, advanced: true },
      { path: 'subject_claim', label: '用户标识字段', default: 'sub', advanced: true },
      { path: 'email_claim', label: '邮箱字段', default: 'email', advanced: true },
      { path: 'priority', label: '优先级', type: 'number', default: 0, min: 0 },
      { path: 'enabled', label: '启用此登录方式', type: 'switch', default: true },
    ],
  },
  'oa-configs': {
    // 与回调的来源校验保持一致，避免用户留空后误以为已放行 OA 请求。
    description: '配置 OA 离职事件 Webhook 的校验密钥和来源 IP。必须填写允许的 IP 或 CIDR；留空会拒绝所有回调。',
    summary: ['name', 'is_active', 'allowed_ips'],
    fields: [
      enterpriseField,
      { path: 'name', label: '配置名称', required: true, placeholder: '例如：企业 OA' },
      { path: 'webhook_secret', label: 'Webhook 签名密钥', type: 'password', secret: true, span: 2, help: '编辑时留空不会修改已有密钥。' },
      { path: 'allowed_ips', label: '允许的 IP / CIDR', type: 'tags', span: 2, placeholder: '输入后按回车，例如 10.0.0.1' },
      { path: 'is_active', label: '启用 OA 集成', type: 'switch', default: false },
    ],
  },
  'notification-channels': {
    description: '配置站内、SMTP 邮件或 HTTPS Webhook 通知。SMTP 密码和 Webhook 密钥会加密保存。',
    summary: ['name', 'channel_type', 'channel_code', 'status', 'event_types'],
    fields: [
      enterpriseField,
      { path: 'channel_code', label: '通道编码', required: true, placeholder: '例如：ops-email' },
      { path: 'name', label: '通道名称', required: true },
      { path: 'channel_type', label: '通道类型', type: 'select', required: true, default: 'in_app', options: [
        option('站内通知', 'in_app'),
        option('SMTP 邮件', 'smtp'),
        option('HTTPS Webhook', 'webhook'),
        option('即时通讯机器人', 'im'),
      ] },
      { path: 'status', label: '状态', type: 'select', default: 'disabled', options: [
        ...statusOptions, option('异常', 'unhealthy'),
      ] },
      { path: 'public_config.host', label: 'SMTP 服务器', required: true, when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.port', label: '端口', type: 'number', default: 465, min: 1, max: 65535, when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.username', label: '登录用户名', required: true, when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.sender', label: '发件人地址', required: true, when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.subject', label: '邮件标题', default: 'Platform alert', when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.use_ssl', label: '使用 SSL', type: 'switch', default: true, when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.starttls', label: '使用 STARTTLS', type: 'switch', default: true, advanced: true, when: { field: 'channel_type', values: ['smtp'] } },
      { path: 'public_config.url', label: 'Webhook 地址', required: true, span: 2, placeholder: 'https://example.com/webhook', when: { field: 'channel_type', values: ['webhook', 'im'] } },
      { path: 'secret', label: '密码 / 签名密钥', type: 'password', secret: true, span: 2, help: '编辑时留空不会修改已有凭据。', when: { field: 'channel_type', values: ['smtp', 'webhook', 'im'] } },
    ],
  },
  'export-schedules': {
    description: '配置周期性用量导出。常用条件可直接填写，复杂条件可在“高级 JSON”中补充。',
    // 显示后台拒绝原因供续期后恢复，诊断字段仍为只读且不进入保存载荷。
    summary: ['name', 'frequency', 'format', 'timezone', 'status', 'next_run_at', 'last_error_code'],
    fields: [
      enterpriseField,
      { path: 'schedule_code', label: '计划编码', required: true },
      { path: 'name', label: '计划名称', required: true },
      { path: 'scope_type', label: '导出范围', type: 'select', required: true, default: 'enterprise', options: scopeOptions },
      { path: 'scope_key', label: '范围标识', required: true, placeholder: '例如：enterprise:1' },
      { path: 'frequency', label: '执行频率', type: 'select', required: true, default: 'daily', options: [
        option('每小时', 'hourly'), option('每天', 'daily'), option('每周', 'weekly'), option('每月', 'monthly'),
      ] },
      // Internal schedules inherit their enterprise timezone; existing snapshots remain visible in the table.
      { path: 'format', label: '文件格式', type: 'select', required: true, default: 'xlsx', options: [
        option('Excel', 'xlsx'), option('CSV', 'csv'), option('JSON', 'json'),
      ] },
      {
        path: 'notification_channel_id',
        label: '通知通道',
        type: 'lookup',
        lookup: 'notificationChannels',
      },
      { path: 'next_run_at', label: '下次执行时间', type: 'datetime', help: '启用计划时必填。' },
      { path: 'status', label: '状态', type: 'select', default: 'disabled', options: [
        option('启用', 'active'), option('暂停', 'paused'), option('停用', 'disabled'), option('异常', 'error'),
      ] },
      { path: 'filter_spec', label: '数据筛选条件', type: 'keyValue', span: 2, default: {}, advanced: true, help: '可填写 project_id、provider_id、requested_model 等字段。' },
      { path: 'schedule_spec', label: '调度补充参数', type: 'keyValue', span: 2, default: {}, advanced: true },
    ],
  },
  'provider-models': {
    description: '维护上游供应商提供的模型目录。',
    summary: ['display_name', 'model_name', 'provider_id', 'availability_status', 'is_active'],
    fields: [
      { path: 'provider_id', label: '供应商', type: 'lookup', lookup: 'providers', required: true },
      { path: 'model_name', label: '模型标识', required: true, placeholder: '例如：gpt-4.1' },
      { path: 'display_name', label: '显示名称' },
      { path: 'availability_status', label: '可用状态', type: 'select', default: 'available', options: [
        option('可用', 'available'), option('不可用', 'unavailable'), option('预览', 'preview'), option('已下线', 'retired'),
      ] },
      { path: 'is_active', label: '启用模型', type: 'switch', default: true },
      { path: 'model_metadata', label: '模型能力参数', type: 'keyValue', span: 2, advanced: true, help: '例如 context_window = 128000。' },
    ],
  },
  'provider-account-models': {
    description: '配置某个供应商账户可以使用哪些模型。',
    summary: ['provider_account_id', 'provider_model_id', 'is_active'],
    fields: [
      {
        path: 'provider_account_id',
        label: '供应商账户',
        type: 'lookup',
        lookup: 'providerAccounts',
        required: true,
      },
      {
        path: 'provider_model_id',
        label: '供应商模型',
        type: 'lookup',
        lookup: 'providerModels',
        required: true,
      },
      { path: 'is_active', label: '允许使用', type: 'switch', default: true },
    ],
  },
}

// 执行当前页面逻辑，保持状态变化可追踪。
export const tableLabels = {
  id: 'ID',
  enterprise_id: '所属企业',
  name: '名称',
  code: '编码',
  status: '状态',
  enabled: '启用',
  is_active: '启用',
  created_at: '创建时间',
  updated_at: '更新时间',
}

/**
 * 解析字段展示名：schema.label > 通用 tableLabels > 原始 key。
 * @param {string} resource
 * @param {string} key
 * @returns {string}
 */
// 定义 fieldLabel 的前端行为与交互边界。
export function fieldLabel(resource, key) {
  // 结束当前分支并向调用方传递结果或错误。
  return schemas[resource]?.fields.find((field) => field.path === key)?.label || tableLabels[key] || key
}

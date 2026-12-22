/**
 * ============================================
 * 记录查询页资源 schema
 * ============================================
 *
 * 定义 RecordQuery 可切换的资源：离职记录和员工身份绑定。
 * 列 type 决定表格单元格渲染（datetime/enterprise/status）。
 *
 * 导出：recordResources
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const option = (label, value) => ({ label, value })

// 执行当前页面逻辑，保持状态变化可追踪。
export const recordResources = [
  {
    value: 'oa-offboard-logs',
    label: '离职记录',
    description: '查询 OA 离职事件的处理结果、额度释放和密钥禁用情况。',
    statusLabel: '处理状态',
    statusOptions: [
      option('成功', 'success'),
      // 区分已保存的离职排空进度与处理失败，便于筛选需继续通知的事件。
      option('等待结算', 'draining'),
      option('用户不存在', 'user_not_found'),
      option('已停用', 'already_disabled'),
      option('异常', 'error'),
    ],
    columns: [
      { key: 'created_at', label: '处理时间', type: 'datetime', width: 180 },
      { key: 'enterprise_id', label: '所属企业', type: 'enterprise', minWidth: 180 },
      { key: 'email', label: '员工邮箱', minWidth: 190 },
      { key: 'employee_no', label: '工号', minWidth: 120 },
      { key: 'dept_code', label: '部门编码', minWidth: 120 },
      { key: 'status', label: '状态', type: 'status', width: 120 },
      { key: 'released_quota', label: '释放额度', width: 110 },
      { key: 'keys_disabled', label: '禁用密钥', width: 100 },
      { key: 'reason', label: '离职原因', minWidth: 180 },
    ],
  },
  {
    value: 'employee-oauth-identities',
    label: '员工身份绑定',
    description: '查询员工账号与企业 SSO 身份的绑定和最近验证时间。',
    columns: [
      { key: 'bound_at', label: '绑定时间', type: 'datetime', width: 180 },
      { key: 'email', label: '员工邮箱', minWidth: 200 },
      { key: 'subject', label: '身份主体', minWidth: 220 },
      { key: 'user_id', label: '用户编号', width: 110 },
      { key: 'sso_config_id', label: 'SSO 配置编号', width: 130 },
      { key: 'last_verified_at', label: '最近验证', type: 'datetime', width: 180 },
    ],
  },
]

/** Audit task actions require an eligible role and the action's current function grant. */
export function canLaunchAuditTask(user, routeName) {
  // 根据 user、role 区分处理路径，只推进当前适用的逻辑
  if (user?.role === 'admin') return true
  // 保存 granted 的阶段状态，供 auditTaskPermissions 后续判断与输出使用
  const granted = Boolean(user?.custom_role_id)
    && (user.custom_permissions || []).includes(`function.${routeName}`)
  // 根据 user、role 区分处理路径，只推进当前适用的逻辑
  if (user?.role === 'enterprise_owner') return !user.custom_role_id || granted
  // 将 user、role、granted 交还调用方，结束本次处理路径
  return user?.role === 'operations_admin' && granted
}

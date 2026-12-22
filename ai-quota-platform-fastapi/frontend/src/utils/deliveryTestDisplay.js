/** 将测试结果转换为业务可理解的文案；渠道接受不代表最终收件验收。 */
export function deliveryTestDisplay(result, t) {
  // 未完成和未知状态必须独立显示，不能因为不是 succeeded 就误报失败。
  if (result?.status === 'running') return { type: 'info', label: t('notifications.verification.running'), detail: '' }
  // 根据 result、status 区分处理路径，只推进当前适用的逻辑
  if (result?.status === 'failed') {
    // 将 type、label、t、detail、result 交还调用方，结束本次处理路径
    return { type: 'danger', label: t('notifications.verification.failed'), detail: result.failure_detail || result.failure_code || '' }
  }
  // 根据 result、status 区分处理路径，只推进当前适用的逻辑
  if (result?.status !== 'succeeded') return { type: 'warning', label: t('notifications.verification.unknown'), detail: '' }
  // 站内测试没有生成真实收件通知；SMTP/Webhook 成功仍需接收方确认。
  const channel = result.channel_type
  // 保存 kind 的阶段状态，供 deliveryTestDisplay 后续判断与输出使用
  const kind = channel === 'smtp' ? 'smtp' : ['webhook', 'im'].includes(channel) ? 'webhook' : channel === 'in_app' ? 'inApp' : 'technical'
  // 将 type、label、t、kind、detail 交还调用方，结束本次处理路径
  return { type: 'success', label: t(`notifications.verification.${kind}`), detail: t(`notifications.verification.${kind}Detail`) }
}

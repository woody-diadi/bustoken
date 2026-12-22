// 导出接口：经 Object.freeze 准备 fastTasks，供后续状态判断或输出复用
export const fastTasks = Object.freeze([
  { key: 'allow', tier: 'priority', action: 'pass' },
  { key: 'block', tier: 'priority', action: 'block' },
  { key: 'filter', tier: 'priority', action: 'filter' },
  { key: 'default', tier: 'missing', action: 'force_priority' }
])

// No lossy projection: conditions, ordering, fallback and custom rejection text
// remain owned by the full editor. An empty policy is also editable by task cards.
export function simpleFastTask(rules, defaultMessages = []) {
  // 根据 rules、length 区分处理路径，只推进当前适用的逻辑
  if (!rules.length) return ''
  // 根据 rules、length 区分处理路径，只推进当前适用的逻辑
  if (rules.length !== 1) return null
  // 保存 rule 的阶段状态，供 simpleFastPolicy 后续判断与输出使用
  const rule = rules[0]
  // 根据 rule、account_type、user_ids、length、model_patterns 区分处理路径，只推进当前适用的逻辑
  if (rule.account_type !== 'all' || rule.user_ids.length || rule.model_patterns.length || rule.fallback_action !== 'pass') return null
  // 根据 rule、block_message、defaultMessages、includes 区分处理路径，只推进当前适用的逻辑
  if (rule.block_message && !defaultMessages.includes(rule.block_message)) return null
  // 将 fastTasks、find、task、tier、rule 交还调用方，结束本次处理路径
  return fastTasks.find(task => task.tier === rule.tier && task.action === rule.action)?.key ?? null
}

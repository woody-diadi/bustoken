/** Pure workspace transformations; identities and decimal text survive round trips. */
export const clone = value => JSON.parse(JSON.stringify(value))
// 初始化或更新当前状态，供后续渲染和交互使用。
// 初始化或更新当前状态，供后续渲染和交互使用。
const instant = value => Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : value + 'Z')
// 初始化或更新当前状态，供后续渲染和交互使用。
// 初始化或更新当前状态，供后续渲染和交互使用。

/** Resolve one whole rule; an account contract overrides provider defaults. */
export function currentRule(state, accountId, scope = 'account_contract', now = Date.now()) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const owner of scope === 'provider_default' ? [null] : [accountId, null]) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const rule = state.rules.find(row => row.status === 'published' && row.pricing_mode === 'payg' &&
      row.scope_type === (owner == null ? 'provider_default' : 'account_contract') && row.provider_account_id === owner &&
      instant(row.effective_from) <= now &&
      (!row.effective_to || instant(row.effective_to) > now))
    // 根据当前状态选择对应的界面或交互分支。
    if (rule) return rule
  }
  // 结束当前分支并向调用方传递结果或错误。
  return null
}

/** Start with current source settings, leaving price publication opt-in. */
export function initialForm(state, accountId = null, scope = 'account_contract') {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const sourceId = state.accounts.some(row => row.id === accountId) ? accountId : state.accounts[0]?.id ?? null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const pricingScope = sourceId ? scope : 'provider_default'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const rule = currentRule(state, sourceId, pricingScope)
  // 结束当前分支并向调用方传递结果或错误。
  return {
    source_account_id: sourceId, pricing_scope: pricingScope,
    models: state.models.map(row => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const binding = state.bindings.find(item => item.provider_account_id === sourceId && item.provider_model_id === row.id)
      // 结束当前分支并向调用方传递结果或错误。
      return { selected: Boolean(binding), model_name: row.model_name,
        display_name: row.display_name || row.model_name,
        enabled: Boolean(binding?.is_active), provider_enabled: row.is_active }
    }),
    include_pricing: false, subscription_version_id: null,
    pricing: {
      // Model originals are enterprise-owned; the workspace carries only multiplier/calendar input.
      upstream_billing_multiplier: rule?.upstream_billing_multiplier || '1',
      tier_pricing: pricingScope === 'provider_default' ? clone(rule?.tier_pricing || {}) : null,
      payg_schedule: clone(rule?.payg_schedule || { timezone: 'UTC', models: [] })
    },
    target_account_ids: [], all_accounts: false, copy_models: true, copy_prices: true,
    strategy: 'fill_missing', retry_operation_id: null
  }
}

/** Build only explicitly selected writes. Draft-only display fields never reach the API. */
export function workspacePayload(form) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const models = form.models.filter(row => row.selected).map(({ selected, ...row }) => row)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const pricing = form.include_pricing && !form.subscription_version_id ? clone(form.pricing) : null
  // 未勾选价格更新或绑定订阅时不提交按量倍率，避免覆盖既有独立计费配置。
  return {
    source_account_id: form.source_account_id, pricing_scope: form.pricing_scope, models, pricing,
    subscription_version_id: form.subscription_version_id, target_account_ids: form.all_accounts ? [] : [...form.target_account_ids],
    all_accounts: form.all_accounts, copy_models: form.copy_models, copy_prices: form.copy_prices,
    strategy: form.strategy, retry_operation_id: form.retry_operation_id
  }
}

/** Restore saved selected models and keep unselected discovery rows visible. */
export function restoreForm(state, payload) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const form = initialForm(state, payload.source_account_id, payload.pricing_scope)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const selected = payload.models.map(row => ({ ...clone(row), selected: true }))
  // 结束当前分支并向调用方传递结果或错误。
  return { ...form, ...clone(payload), models: [...selected, ...form.models.filter(row => !selected.some(item => item.model_name === row.model_name)).map(row => ({ ...row, selected: false }))],
    include_pricing: Boolean(payload.pricing), pricing: payload.pricing ? clone(payload.pricing) : form.pricing }
}

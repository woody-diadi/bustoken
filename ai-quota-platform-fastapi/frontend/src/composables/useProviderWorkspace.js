/** Own editing, optimistic draft revisions, preview invalidation and safe receipt replay. */
import { computed, ref } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../api/providerWorkspace 的正式接口，避免在本模块复制其实现
import { providerWorkspace } from '../api/providerWorkspace'
// 复用 ../utils/providerWorkspace 的正式接口，避免在本模块复制其实现
import { initialForm, restoreForm, workspacePayload } from '../utils/providerWorkspace'
// 复用 ../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../utils/errors'


// 定义 useProviderWorkspace 的前端行为与交互边界。
export function useProviderWorkspace(t) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const state = ref(null), form = ref(null), draft = ref(null), preview = ref(null), receipt = ref(null)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const pricingChanged = ref(false)
  // 将 busy 纳入响应式状态，使界面跟随其变化更新；将 error 纳入响应式状态，使界面跟随其变化更新；将 savedForm 纳入响应式状态，使界面跟随其变化更新；将 previewForm 纳入响应式状态，使界面跟随其变…
  const busy = ref(false), error = ref(''), savedForm = ref(''), previewForm = ref(''), retryIds = ref([])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const dirty = computed(() => Boolean(form.value && JSON.stringify(form.value) !== savedForm.value))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const canApply = computed(() => Boolean(!pricingChanged.value && preview.value && JSON.stringify(form.value) === previewForm.value && !receipt.value))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const context = () => ({ enterprise_id: state.value.provider.enterprise_id })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const providerId = () => state.value.provider.id
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const operationKey = () => `provider-workspace:${providerId()}:${draft.value.id}:${draft.value.version}`

  /** All request failures remain visible while preserving the user's current edits. */
  async function run(action) {
    // 根据当前状态选择对应的界面或交互分支。
    if (busy.value) return
    // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
    busy.value = true
    // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
    error.value = ''
    // 统一处理异步操作失败和资源收尾。
    try { return await action() }
    // 统一处理异步操作失败和资源收尾。
    catch (failure) { error.value = errorMessage(failure, t('workspace.requestFailed')) }
    // 统一处理异步操作失败和资源收尾。
    finally { busy.value = false }
  }
  /** Confirm before replacing in-memory edits or leaving the page. */
  async function mayDiscard() {
    // 根据当前状态选择对应的界面或交互分支。
    if (!dirty.value) return true
    // 统一处理异步操作失败和资源收尾。
    try { await ElMessageBox.confirm(t('workspace.unsaved'), t('workspace.title'), { type: 'warning' }); return true }
    // 统一处理异步操作失败和资源收尾。
    catch { return false }
  }
  /** Load a provider only after scope selection; ignore stale UI drafts. */
  async function load(id, enterpriseId, accountId, pricingScope = 'account_contract') {
    // 结束当前分支并向调用方传递结果或错误。
    return run(async () => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const data = await providerWorkspace.read(id, { enterprise_id: enterpriseId })
      // 同步 state.value 的阶段状态，使后续读取反映本次处理结果
      state.value = data
      // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
      form.value = initialForm(data, accountId, pricingScope)
      // 同步 draft.value 的阶段状态，使后续读取反映本次处理结果
      draft.value = null; preview.value = null; receipt.value = null; retryIds.value = []; pricingChanged.value = false
      // 同步 savedForm.value 的阶段状态，使后续读取反映本次处理结果
      savedForm.value = JSON.stringify(form.value)
    })
  }
  /** Metadata refresh preserves the aggregate being edited. */
  async function refreshMetadata() {
    // 结束当前分支并向调用方传递结果或错误。
    return run(async () => { state.value = await providerWorkspace.read(providerId(), context()) })
  }
  // 定义异步函数 externalPricingPublished，接收 无显式参数
  async function externalPricingPublished() {
    // Invalidate before refreshing; a failed read must never authorize the old preview.
    pricingChanged.value = true; preview.value = null; previewForm.value = ''
    // 通过 refreshMetadata 完成 useProviderWorkspace 此阶段的边界操作
    await refreshMetadata()
  }
  // 定义异步函数 resolvePricingChange，接收 useLatest
  async function resolvePricingChange(useLatest) {
    // 根据 useLatest 区分处理路径，只推进当前适用的逻辑
    if (useLatest) {
      // 经 run 准备 data，供后续状态判断或输出复用
      const data = await run(async () => providerWorkspace.read(providerId(), context()))
      // 根据 data 区分处理路径，只推进当前适用的逻辑
      if (!data) return
      // 同步 state.value 的阶段状态，使后续读取反映本次处理结果
      state.value = data
      // 同步 form.value.pricing 的阶段状态，使后续读取反映本次处理结果
      form.value.pricing = initialForm(data, form.value.source_account_id, form.value.pricing_scope).pricing
      // 同步 form.value.include_pricing 的阶段状态，使后续读取反映本次处理结果
      form.value.include_pricing = false
    }
    // 同步 pricingChanged.value 的阶段状态，使后续读取反映本次处理结果
    pricingChanged.value = false; preview.value = null; previewForm.value = ''
  }
  /** Merge new discovery rows without replacing unsaved mappings and prices. */
  async function refreshDiscovered() {
    // 结束当前分支并向调用方传递结果或错误。
    return run(async () => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const data = await providerWorkspace.read(providerId(), context())
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const existing = new Set(form.value.models.map(row => row.model_name))
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const additions = initialForm(data, form.value.source_account_id).models.filter(row => !existing.has(row.model_name))
      // 经 form.value.models.push 累积本轮成员，让后续处理使用完整列表
      form.value.models.push(...additions.map(row => ({ ...row, selected: false })))
      // 同步 state.value 的阶段状态，使后续读取反映本次处理结果
      state.value = data
      // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
      preview.value = null; previewForm.value = ''
    })
  }
  /** Source changes rebuild a complete source snapshot. */
  async function changeSource(id) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!(await mayDiscard())) return
    // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
    form.value = initialForm(state.value, id, form.value.pricing_scope)
    // 同步 draft.value 的阶段状态，使后续读取反映本次处理结果
    draft.value = null; preview.value = null; receipt.value = null
    // 同步 savedForm.value 的阶段状态，使后续读取反映本次处理结果
    savedForm.value = JSON.stringify(form.value)
  }
  /** Restore a persisted revision, including its still-reviewable preview. */
  async function openDraft(id) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!(await mayDiscard())) return
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const row = state.value.drafts.find(item => item.id === id)
    // 根据当前状态选择对应的界面或交互分支。
    if (!row) return
    // 同步 draft.value 的阶段状态，使后续读取反映本次处理结果
    draft.value = row; form.value = restoreForm(state.value, row.payload)
    // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
    preview.value = row.status === 'draft' ? row.preview : null
    // 同步 receipt.value 的阶段状态，使后续读取反映本次处理结果
    receipt.value = state.value.operations?.find(item => item.draft_id === id && item.draft_version === row.version) || null
    // 同步 savedForm.value 的阶段状态，使后续读取反映本次处理结果
    savedForm.value = JSON.stringify(form.value)
    // 同步 previewForm.value 的阶段状态，使后续读取反映本次处理结果
    previewForm.value = preview.value ? savedForm.value : ''
    // 根据当前状态选择对应的界面或交互分支。
    if (form.value.retry_operation_id) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const original = state.value.operations?.find(item => item.id === form.value.retry_operation_id)
      // 同步 retryIds.value 的阶段状态，使后续读取反映本次处理结果
      retryIds.value = original?.result.accounts.filter(item => item.status === 'failed').map(item => item.account_id) || [...form.value.target_account_ids]
    }
  }
  /** Save a new revision and invalidate any preview of the previous payload. */
  async function saveInternal() {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const payload = workspacePayload(form.value)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = { ...context(), payload }
    // 根据当前状态选择对应的界面或交互分支。
    if (draft.value?.status === 'draft') Object.assign(body, { draft_id: draft.value.id, expected_version: draft.value.version })
    // 同步 draft.value 的阶段状态，使后续读取反映本次处理结果
    draft.value = await providerWorkspace.save(providerId(), body)
    // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
    preview.value = null; receipt.value = null; previewForm.value = ''
    // 同步 savedForm.value 的阶段状态，使后续读取反映本次处理结果
    savedForm.value = JSON.stringify(form.value)
    // 同步 state.value.drafts 的阶段状态，使后续读取反映本次处理结果
    state.value.drafts = [draft.value, ...state.value.drafts.filter(row => row.id !== draft.value.id)]
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const save = () => run(async () => { await saveInternal(); ElMessage.success(t('workspace.draftSaved')) })
  /** Preview runs the server's transactional write validation after saving. */
  const makePreview = () => run(async () => {
    // 根据当前状态选择对应的界面或交互分支。
    if (pricingChanged.value) return
    // 根据 dirty、value、draft、status 区分处理路径，只推进当前适用的逻辑
    if (dirty.value || !draft.value || draft.value.status !== 'draft') await saveInternal()
    // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
    preview.value = await providerWorkspace.preview(providerId(), draft.value.id, { ...context(), expected_version: draft.value.version })
    // 同步 previewForm.value 的阶段状态，使后续读取反映本次处理结果
    previewForm.value = JSON.stringify(form.value)
  })
  /** Retain the exact operation key after a timeout so retries cannot duplicate writes. */
  const apply = () => run(async () => {
    // 根据当前状态选择对应的界面或交互分支。
    if (!canApply.value) return
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const key = operationKey()
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const operationId = sessionStorage.getItem(key) || globalThis.crypto.randomUUID()
    // 执行外部调用或状态同步，并保持失败反馈可见。
    sessionStorage.setItem(key, operationId)
    // 同步 receipt.value 的阶段状态，使后续读取反映本次处理结果
    receipt.value = await providerWorkspace.apply(providerId(), draft.value.id, {
      ...context(), expected_version: draft.value.version, operation_id: operationId, state_digest: preview.value.state_digest
    })
    // 同步 draft.value.status 的阶段状态，使后续读取反映本次处理结果
    draft.value.status = receipt.value.status
    // 同步 state.value 的阶段状态，使后续读取反映本次处理结果
    state.value = await providerWorkspace.read(providerId(), context())
    // 同步 savedForm.value 的阶段状态，使后续读取反映本次处理结果
    savedForm.value = JSON.stringify(form.value)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('workspace.applied'))
  })
  /** Retry only failed account transactions, preserving the original selected settings. */
  function retryFailed() {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const previous = receipt.value
    // 同步 retryIds.value 的阶段状态，使后续读取反映本次处理结果
    retryIds.value = previous.result.accounts.filter(row => row.status === 'failed' && row.account_id != null).map(row => row.account_id)
    // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
    form.value = restoreForm(state.value, { ...previous.result.payload, all_accounts: false, target_account_ids: [...retryIds.value], retry_operation_id: previous.id })
    // 同步 draft.value 的阶段状态，使后续读取反映本次处理结果
    draft.value = null; preview.value = null; receipt.value = null; savedForm.value = ''
  }
  // 结束当前分支并向调用方传递结果或错误。
  return { pricingChanged, externalPricingPublished, resolvePricingChange, state, form, draft, preview, receipt, busy, error, dirty, canApply, retryIds, load, save, makePreview, apply, openDraft, changeSource, refreshMetadata, refreshDiscovered, mayDiscard, retryFailed }
}

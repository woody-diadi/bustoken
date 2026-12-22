/** Keep one unresolved quota operation per signed-in identity, including across page reloads. */
// Shared Pinia state prevents the two money pages from replacing each other's pending request.
import { defineStore } from 'pinia'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, reactive } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../api/governance 的正式接口，避免在本模块复制其实现
import { governance } from '../api/governance'
// 复用 ./auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from './auth'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'
// 复用 ../utils/idempotency.js 的正式接口，避免在本模块复制其实现
import { createIdempotencyKey } from '../utils/idempotency.js'

// Only these reviewed money operations may be restored and dispatched from session storage.
const PROJECT_ACTIONS = new Set(['allocateProjectQuota', 'adjustProjectQuota', 'allocateProjectDepartment'])
// 经 Set 准备 ACTIONS，供后续状态判断或输出复用
const ACTIONS = new Set(['allocateQuota', 'adjustQuota', 'reclaimQuota', 'createAccessKeyIssuance', ...PROJECT_ACTIONS])
// 为 positiveId 固定可复用的处理边界，调用时再执行函数体
const positiveId = value => Number.isSafeInteger(value) && value > 0

/** Reject unusable recovery records instead of silently issuing a replacement operation. */
function validOperation(value) {
  // Storage is untrusted: null, old versions and incomplete records must fail closed.
  const issuance = value?.action === 'createAccessKeyIssuance'
  const amount = issuance ? value?.body?.allocated_quota_eq : value?.body?.amount_quota_eq
  return value?.version === 1 && ACTIONS.has(value.action)
    && typeof value.key === 'string' && value.key.length > 0 && value.key.length <= 128
    && positiveId(value.enterpriseId) && typeof value.summary === 'string'
    && value.body && typeof value.body === 'object' && !Array.isArray(value.body)
    && typeof amount === 'string' && /^\d+(\.\d+)?$/.test(amount)
    && (!issuance || (positiveId(value.body.owner_user_id) && ['department', 'project'].includes(value.body.scope_type)))
    && (value.body.enterprise_id == null || value.body.enterprise_id === value.enterpriseId)
    && (PROJECT_ACTIONS.has(value.action) ? positiveId(value.targetId) : value.targetId === null)
}

/** Persist recovery before sending money; success, retry and explicit reconciliation own its lifecycle. */
export const useQuotaMutationStore = defineStore('quotaMutation', () => {
  // Identity includes the user's tenant, so logging into another account cannot replay the old request.
  const auth = useAuthStore()
  // 经 useI18n 准备 { t }，供后续状态判断或输出复用
  const { t } = useI18n()
  // 将 states 纳入响应式状态，使界面跟随其变化更新
  const states = reactive(new Map())
  // 从响应式依赖派生 identity，避免维护另一份可漂移状态
  const identity = computed(() => auth.user?.id
    ? `quota-mutation:v1:${auth.user.id}:${auth.enterpriseId ?? 'admin'}` : '')

  /** Load this identity once; malformed or inaccessible storage blocks fresh submissions. */
  function current() {
    // Keep in-flight state attached to its original identity even if authentication changes.
    const storageKey = identity.value
    // 根据 states、has、storageKey 区分处理路径，只推进当前适用的逻辑
    if (!states.has(storageKey)) {
      // 固定 state 的成员与顺序，使后续处理有明确输入范围
      const state = { storageKey, pending: null, busy: false, recoveryError: !storageKey }
      // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
      try {
        // 保存 raw 的阶段状态，供 quotaMutation 后续判断与输出使用
        const raw = storageKey ? globalThis.sessionStorage.getItem(storageKey) : null
        // 根据 raw 区分处理路径，只推进当前适用的逻辑
        if (raw !== null) {
          // 经 JSON.parse 准备 operation，供后续状态判断或输出复用
          const operation = JSON.parse(raw)
          // 根据 validOperation、operation 区分处理路径，只推进当前适用的逻辑
          if (!validOperation(operation)) throw new Error('Invalid quota recovery record')
          // 同步 state.pending 的阶段状态，使后续读取反映本次处理结果
          state.pending = operation
        }
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch { state.recoveryError = true }
      // 通过 states.set 完成 quotaMutation 此阶段的边界操作
      states.set(storageKey, state)
    }
    // 将 states、get、storageKey 交还调用方，结束本次处理路径
    return states.get(storageKey)
  }

  // The component shows the bound operation, not the current mutable form or enterprise selector.
  const pending = computed(() => current().pending)
  // 从响应式依赖派生 busy，避免维护另一份可漂移状态
  const busy = computed(() => current().busy)
  // 从响应式依赖派生 recoveryError，避免维护另一份可漂移状态
  const recoveryError = computed(() => current().recoveryError)
  // 从响应式依赖派生 recoveryToken，避免维护另一份可漂移状态
  const recoveryToken = computed(() => `${identity.value}:${pending.value?.key || 'unreadable'}`)

  /** Clear only the exact operation whose completion or manual reconciliation has been confirmed. */
  function clear(state) {
    // If storage fails, retain the old key: a safe replay is preferable to an accidental new transaction.
    try {
      // 通过 globalThis.sessionStorage.removeItem 同步浏览器持久化状态
      globalThis.sessionStorage.removeItem(state.storageKey)
      // 同步 state.pending 的阶段状态，使后续读取反映本次处理结果
      state.pending = null
      // 同步 state.recoveryError 的阶段状态，使后续读取反映本次处理结果
      state.recoveryError = false
      // 将 此分支约定的值 交还调用方，结束本次处理路径
      return true
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 同步 state.recoveryError 的阶段状态，使后续读取反映本次处理结果
      state.recoveryError = true
      // 将 此分支约定的值 交还调用方，结束本次处理路径
      return false
    }
  }

  /** Replay the immutable request even if the form, balance, project or selected enterprise changed. */
  async function dispatch(state, recovering = false) {
    // Claim the single-flight guard synchronously, before yielding to the transport.
    if (state.busy || !state.pending) return null
    // 同步 state.busy 的阶段状态，使后续读取反映本次处理结果
    state.busy = true
    // 经 JSON.parse 准备 operation，供后续状态判断或输出复用
    const operation = JSON.parse(JSON.stringify(state.pending))
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // Send a copy so transport transformations cannot mutate the saved retry payload.
      const body = JSON.parse(JSON.stringify(operation.body))
      // 保存 result 的阶段状态，供 quotaMutation 后续判断与输出使用
      if (recovering && operation.action === 'createAccessKeyIssuance') {
        const status = await governance.accessKeyIssuances({
          enterprise_id: operation.enterpriseId, page: 1, per_page: 1
        }, operation.key)
        if (status.items.length) {
          const result = status.items[0]
          clear(state)
          return identity.value === state.storageKey ? { operation, result } : null
        }
        if (identity.value !== state.storageKey) return null
      }
      const result = PROJECT_ACTIONS.has(operation.action)
        ? await governance[operation.action](operation.targetId, body, operation.key)
        : await governance[operation.action](body, operation.key)
      // 通过 clear 完成 quotaMutation 此阶段的边界操作
      clear(state)
      // A response from an old login must not close or refresh another user's forms.
      return identity.value === state.storageKey ? { operation, result } : null
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      if (!recovering && operation.action === 'createAccessKeyIssuance'
        && [400, 403, 404, 422].includes(error.response?.status)) {
        clear(state)
        return null
      }
      if (identity.value === state.storageKey) ElMessage.warning(t('common.quotaMutation.pendingNotice'))
      // 将 此分支约定的值 交还调用方，结束本次处理路径
      return null
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { state.busy = false }
  }

  /** Start an operation, or reuse an identical unresolved operation without allocating another key. */
  async function submit({ action, body, targetId = null, summary = '' }) {
    // 经 current 准备 state，供后续状态判断或输出复用
    const state = current()
    // No new writes while recovery is unavailable or another request is in flight.
    if (state.busy) return null
    // 根据 state、recoveryError 区分处理路径，只推进当前适用的逻辑
    if (state.recoveryError) {
      // 通过 ElMessage.warning 展示该操作的反馈信息
      ElMessage.warning(t('common.quotaMutation.storageError'))
      // 将 此分支约定的值 交还调用方，结束本次处理路径
      return null
    }
    // 保存 enterpriseId 的阶段状态，供 quotaMutation 后续判断与输出使用
    const enterpriseId = body?.enterprise_id ?? auth.enterpriseId
    // 固定 operation 的成员与顺序，使后续处理有明确输入范围
    const operation = { version: 1, action, body, targetId, enterpriseId, summary, key: 'pending' }
    // 根据 validOperation、operation 区分处理路径，只推进当前适用的逻辑
    if (!validOperation(operation)) return null
    // 根据 state、pending 区分处理路径，只推进当前适用的逻辑
    if (state.pending) {
      // Changed amount, account, project or enterprise needs an explicit reconciliation decision.
      const signature = item => JSON.stringify([item.action, item.targetId, item.enterpriseId, item.body])
      // 根据 signature、state、pending、operation 区分处理路径，只推进当前适用的逻辑
      if (signature(state.pending) !== signature(operation)) {
        // 通过 ElMessage.warning 展示该操作的反馈信息
        ElMessage.warning(t('common.quotaMutation.pendingNotice'))
        // 将 此分支约定的值 交还调用方，结束本次处理路径
        return null
      }
      // 将 dispatch、state 交还调用方，结束本次处理路径
      return dispatch(state, true)
    }
    operation.key = createIdempotencyKey('quota-operation')
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 经 JSON.stringify 准备 serialized，供后续状态判断或输出复用
      const serialized = JSON.stringify(operation)
      // 通过 globalThis.sessionStorage.setItem 同步浏览器持久化状态
      globalThis.sessionStorage.setItem(state.storageKey, serialized)
      // 同步 state.pending 的阶段状态，使后续读取反映本次处理结果
      state.pending = JSON.parse(serialized)
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 同步 state.recoveryError 的阶段状态，使后续读取反映本次处理结果
      state.recoveryError = true
      // 通过 ElMessage.warning 展示该操作的反馈信息
      ElMessage.warning(t('common.quotaMutation.storageError'))
      // 将 此分支约定的值 交还调用方，结束本次处理路径
      return null
    }
    // 将 dispatch、state 交还调用方，结束本次处理路径
    return dispatch(state)
  }

  /** Explicit retry bypasses changed local balance/reason caches and uses the saved server request. */
  const retry = () => dispatch(current(), true)

  /** The caller must confirm reconciliation; stale dialogs cannot clear another identity or request. */
  function acknowledge(token) {
    // Clearing this record never sends a reversal or cancels an in-flight server request.
    if (busy.value || token !== recoveryToken.value) return false
    // 经 clear 准备 cleared，供后续状态判断或输出复用
    const cleared = clear(current())
    // 根据 cleared 区分处理路径，只推进当前适用的逻辑
    if (!cleared) ElMessage.warning(t('common.quotaMutation.storageError'))
    // 将 cleared 交还调用方，结束本次处理路径
    return cleared
  }

  // No implicit reset on dialog close, selector changes, navigation, failure or logout.
  return { pending, busy, recoveryError, recoveryToken, submit, retry, acknowledge }
})

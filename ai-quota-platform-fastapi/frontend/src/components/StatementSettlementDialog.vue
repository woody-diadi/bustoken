<template>
  <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；处理 update:model-value 事件 --><el-dialog :model-value="modelValue" :title="t('billSettlement.title')" class="bill-dialog" top="5vh" width="min(860px, 96vw)" destroy-on-close @update:model-value="emit('update:modelValue', $event)">
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" show-icon :title="t('billSettlement.notice')" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" class="bill-error" type="error" :closable="false" :title="error" />
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="bill-form" :disabled="busy">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 !workingBatch 时显示 --><template v-if="!workingBatch">
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-form-item :label="t('billSettlement.account')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 form.accountId --><LazyRemoteSelect v-model="form.accountId" :load-options="loadAccounts" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.period')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 form.period --><el-date-picker v-model="form.period" type="datetimerange" :disabled="form.kind === 'subscription_fixed_fee' && !!form.cycleId" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.reference')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.reference --><el-input v-model.trim="form.reference" maxlength="255" /></el-form-item>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="bill-grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.amount')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.amount --><el-input v-model.trim="form.amount" inputmode="decimal" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.currency')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.currency --><el-input v-model.trim="form.currency" maxlength="3" /></el-form-item>
        </div>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.evidence')"><!-- 在此边界接收用户输入，并保持声明的表单属性；处理 change 事件 --><input type="file" :aria-label="t('billSettlement.evidence')" @change="readEvidence" /><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="evidence-name">{{ t('billSettlement.evidenceNotice') }}</span></el-form-item>
        <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 form.official --><el-checkbox v-model="form.official">{{ t('billSettlement.official') }}</el-checkbox>
      </template>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item v-else :label="t('billSettlement.statement')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 statementId --><LazyRemoteSelect v-model="statementId" :key="workingBatch.id" :load-options="loadStatements" /></el-form-item>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="bill-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.kind')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.kind --><el-select v-model="form.kind"><!-- 向所属选择控件声明一个可选值及其展示内容；按 kind in kinds 重复渲染 --><el-option v-for="kind in kinds" :key="kind" :value="kind" :label="t(`reconciliationRuntime.values.${kind}`)" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 form.kind !== 'payg_statement' 时显示 --><el-form-item v-if="form.kind !== 'payg_statement'" :label="t('billSettlement.cycle')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 form.cycleId；处理 change 事件 --><LazyRemoteSelect v-model="form.cycleId" :load-options="loadCycles" :key="form.accountId || workingBatch?.account_id" clearable @change="selectCycle" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.precision')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.scale --><el-input-number v-model="form.scale" :min="0" :max="12" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('billSettlement.fx')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 form.fxId --><LazyRemoteSelect v-model="form.fxId" :load-options="loadFx" clearable /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 form.fxId 时显示 --><el-form-item v-if="form.fxId" :label="t('billSettlement.fxDate')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 form.fxAt --><el-date-picker v-model="form.fxAt" type="datetime" /></el-form-item>
      </div>
    </el-form>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 preview 时显示 --><template v-if="preview">
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <el-descriptions :column="2" border>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.original')">{{ money(preview.original_base, preview.base_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.target')">{{ money(preview.confirmed_base, preview.base_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.native')">{{ money(preview.confirmed_settlement, preview.settlement_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.adjustment')">{{ money(preview.base_currency_difference, preview.base_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.remaining')">{{ money(preview.remaining_base_difference, preview.base_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.lines')">{{ preview.line_count }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.rounding')">{{ money(preview.rounding_difference_base, preview.base_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.price')">{{ money(preview.price_difference_base, preview.base_currency) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('billSettlement.fxDifference')">{{ money(preview.fx_difference_base, preview.base_currency) }}</el-descriptions-item>
      </el-descriptions>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert class="bill-error" type="warning" :closable="false" :title="t('billSettlement.reviewNotice')" />
    </template>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <el-button @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="busy" @click="prepare">{{ t('billSettlement.preview') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="busy" :disabled="!preview" @click="confirmAndApply">{{ t('billSettlement.confirm') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { reactive, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../api/costing 的正式接口，避免在本模块复制其实现
import { costing } from '../api/costing'
// 复用 ../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../api/lookups'
// 复用 ../api/client 的正式接口，避免在本模块复制其实现
import { formatDecimal, normalizeDecimalInput, toUtcIsoString } from '../api/client'
// 复用 ../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n'
// 复用 ../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../utils/errors'
// 复用 ../utils/dateTime 的正式接口，避免在本模块复制其实现
import { formatDateTime } from '../utils/dateTime'
// 复用 ./LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from './LazyRemoteSelect.vue'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ modelValue: Boolean, enterpriseId: Number, batch: { type: Object, default: null } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['update:modelValue', 'saved'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const kinds = ['payg_statement', 'subscription_fixed_fee', 'fx']
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = reactive({ accountId: null, period: [], reference: '', amount: '', currency: 'CNY', official: false, kind: 'payg_statement', cycleId: null, scale: 12, fxId: null, fxAt: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const busy = ref(false); const error = ref(''); const preview = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const workingBatch = ref(null); const statementId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const evidenceName = ref(''); const evidenceHash = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const pendingImport = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accounts = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const cycles = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const scope = () => ({ enterprise_id: props.enterpriseId })
// 初始化或更新当前状态，供后续渲染和交互使用。
const money = (value, currency) => `${formatDecimal(value, 12)} ${currency}`
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountLoader = createLookupLoader('providerAccounts', () => ({ ...scope(), scope: 'enterprise' }))

/** 保留选择项的供应商身份，批次和账号由服务端再次校验。 */
async function loadAccounts(query) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await accountLoader(query)
  // 通过 result.items.forEach 完成 StatementSettlementDialog 此阶段的边界操作
  result.items.forEach(item => accounts.set(item.value, item))
  // 结束当前分支并向调用方传递结果或错误。
  return result
}
/** 从已经保存的批次恢复账单，不重复导入原始凭据。 */
async function loadStatements({ page = 1, pageSize = 20 } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await costing.batchStatementItems(workingBatch.value.id, { page, per_page: pageSize })
  // 结束当前分支并向调用方传递结果或错误。
  return { items: result.items.map(row => ({ value: row.id, label: `${row.external_id} · ${row.upstream_amount} ${row.currency}` })), total: result.total }
}
/** 周期按账号过滤，只展示已经关账的订阅周期。 */
async function loadCycles({ page = 1, pageSize = 20 } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const accountId = workingBatch.value?.account_id || form.accountId
  // 根据当前状态选择对应的界面或交互分支。
  if (!accountId) return { items: [], total: 0 }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await costing.subscriptionBillingCycles({ ...scope(), account_id: accountId, status: 'closed', page, per_page: pageSize })
  // 通过 result.items.forEach 完成 StatementSettlementDialog 此阶段的边界操作
  result.items.forEach(row => cycles.set(row.id, row))
  // 结束当前分支并向调用方传递结果或错误。
  return { items: result.items.map(row => ({ value: row.id, label: `${formatDateTime(row.period_start)} → ${formatDateTime(row.period_end)}` })), total: result.total }
}
/** 使用周期的确切 UTC 边界回填本地选择器，避免手输带来八小时时差。 */
function selectCycle(id) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const cycle = cycles.get(id)
  // 根据当前状态选择对应的界面或交互分支。
  if (cycle && !workingBatch.value) {
    // 同步 form.period 的阶段状态，使后续读取反映本次处理结果
    form.period = [new Date(cycle.period_start), new Date(cycle.period_end)]
    // 同步 form.currency 的阶段状态，使后续读取反映本次处理结果
    form.currency = cycle.original_fee_currency
  }
}
/** 汇率仅从企业已发布版本选择，生效时点由服务端检查。 */
async function loadFx({ page = 1, pageSize = 20 } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await costing.fxRateVersions({ ...scope(), status: 'published', page, per_page: pageSize })
  // 结束当前分支并向调用方传递结果或错误。
  return { items: result.items.filter(row => row.status === 'published').map(row => ({ value: row.id, label: `${row.from_currency}/${row.to_currency} ${row.rate} · v${row.version_no}` })), total: result.total }
}
/** 浏览器计算凭据摘要；服务端保留文件名和摘要供账单审计引用。 */
async function readEvidence(event) {
  // 同步 evidenceName.value 的阶段状态，使后续读取反映本次处理结果
  evidenceName.value = ''; evidenceHash.value = ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const file = event.target.files?.[0]
  // 根据当前状态选择对应的界面或交互分支。
  if (!file) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  // 同步 evidenceName.value 的阶段状态，使后续读取反映本次处理结果
  evidenceName.value = file.name
  // 同步 evidenceHash.value 的阶段状态，使后续读取反映本次处理结果
  evidenceHash.value = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
}
// 定义 spec 的前端行为与交互边界。
function spec() {
  // 结束当前分支并向调用方传递结果或错误。
  return { statement_item_id: statementId.value, difference_type: form.kind, base_rounding_scale: form.scale,
    subscription_cycle_id: form.kind === 'payg_statement' ? null : form.cycleId, fx_rate_version_id: form.fxId,
    fx_effective_at: form.fxId && form.fxAt ? toUtcIsoString(form.fxAt) : null }
}
/** 导入不可变凭据后生成精确预览，失败时保留已创建批次以便重试。 */
async function prepare() {
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true; error.value = ''; preview.value = null
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (!workingBatch.value) {
      // 根据当前状态选择对应的界面或交互分支。
      if (!form.official || !evidenceHash.value || !form.reference || !form.period?.[1] || !accounts.has(form.accountId)) throw new Error(t('billSettlement.required'))
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const amount = normalizeDecimalInput(form.amount, 'amount')
      // 根据当前状态选择对应的界面或交互分支。
      if (amount.startsWith('-') || !/^[A-Za-z]{3}$/.test(form.currency)) throw new Error(t('billSettlement.required'))
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const period = { period_start: toUtcIsoString(form.period[0]), period_end: toUtcIsoString(form.period[1]) }
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const common = { ...scope(), ...period, provider_id: accounts.get(form.accountId).provider_id, account_id: form.accountId, source: 'manual_invoice', source_reference: form.reference }
      // 同步 workingBatch.value 的阶段状态，使后续读取反映本次处理结果
      workingBatch.value = await costing.createReconciliationBatch({ ...common, input_watermark: evidenceHash.value })
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const observedAt = new Date().toISOString()
      // 同步 pendingImport.value 的阶段状态，使后续读取反映本次处理结果
      pendingImport.value = { ...common, batch_id: workingBatch.value.id, external_id: form.reference,
        item_kind: form.kind === 'subscription_fixed_fee' || form.cycleId ? 'charge' : 'usage', upstream_amount: amount, currency: form.currency.toUpperCase(),
        raw_hash: evidenceHash.value, amount_basis: 'official_bill', payload_redacted: { evidence_filename: evidenceName.value },
        evidence_quality: 'exact', observed_at: observedAt, confirmed_at: observedAt }
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (pendingImport.value && !statementId.value) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const statement = await costing.createProviderStatementItem(pendingImport.value)
      // 同步 statementId.value 的阶段状态，使后续读取反映本次处理结果
      statementId.value = statement.id
      // 同步 pendingImport.value 的阶段状态，使后续读取反映本次处理结果
      pendingImport.value = null
      // 执行外部调用或状态同步，并保持失败反馈可见。
      emit('saved')
    }
    // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
    preview.value = await costing.previewStatementSettlement(workingBatch.value.id, spec())
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { error.value = errorMessage(failure, t('billSettlement.failed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { busy.value = false }
}
/** 确认已审阅的快照后应用净差额，防止在预览后悄悄改变总额。 */
async function confirmAndApply() {
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true; error.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 costing.confirmStatementSettlement 完成 StatementSettlementDialog 此阶段的边界操作
    await costing.confirmStatementSettlement(workingBatch.value.id, { ...spec(), expected_plan_hash: preview.value.plan_hash })
    // 通过 costing.applyCostAdjustments 完成 StatementSettlementDialog 此阶段的边界操作
    await costing.applyCostAdjustments(workingBatch.value.id)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('billSettlement.completed')); emit('saved'); emit('update:modelValue', false)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { error.value = errorMessage(failure, t('billSettlement.failed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { busy.value = false }
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [form.kind, form.cycleId, form.scale, form.fxId, form.fxAt, statementId.value], () => { preview.value = null })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => form.accountId, () => { form.cycleId = null })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.modelValue, value => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!value) return
  // 同步 workingBatch.value 的阶段状态，使后续读取反映本次处理结果
  workingBatch.value = props.batch; statementId.value = null; preview.value = null; error.value = ''
  // 同步 evidenceName.value 的阶段状态，使后续读取反映本次处理结果
  evidenceName.value = ''; evidenceHash.value = ''
  // 同步 pendingImport.value 的阶段状态，使后续读取反映本次处理结果
  pendingImport.value = null
  // 通过 Object.assign 完成 StatementSettlementDialog 此阶段的边界操作
  Object.assign(form, { accountId: null, period: [], reference: '', amount: '', currency: 'CNY', official: false, kind: 'payg_statement', cycleId: null, scale: 12, fxId: null, fxAt: null })
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.bill-dialog :deep(.el-dialog__body) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-height: calc(90vh - 150px); /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-y: auto; }
/* 将下列呈现约束限定到 .bill-form，避免影响其他区域 */
.bill-form { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 18px; }
/* 将下列呈现约束限定到 .bill-grid，避免影响其他区域 */
.bill-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr 1fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 0 18px; }
/* 将下列呈现约束限定到 .bill-error，避免影响其他区域 */
.bill-error { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 14px; }
/* 将下列呈现约束限定到 .evidence-name，避免影响其他区域 */
.evidence-name { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ flex-basis: 100%; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 8px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .bill-form :deep(.el-checkbox__label)，避免影响其他区域 */
.bill-form :deep(.el-checkbox__label) { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: normal; }
/* 将下列呈现约束限定到 .bill-form input::file-selector-button，避免影响其他区域 */
.bill-form input::file-selector-button { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 7px 12px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-right: 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--el-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 6px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-primary); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-fill-color-light); /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 600px) { /* 将下列呈现约束限定到 .bill-grid，避免影响其他区域 */ .bill-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } }
</style>

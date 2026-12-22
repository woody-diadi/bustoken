<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section v-loading="busy">
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 lastSuccess 时显示 --><el-alert v-if="lastSuccess" :title="p('lastImportSuccess', { catalog: lastSuccess.catalog, count: lastSuccess.count })" type="success" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 refreshed 时显示 --><el-alert v-if="refreshed" :title="p('snapshotChanged')" type="warning" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('sourceHelp')" type="info" :closable="false" />
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="busy" class="filters">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('sourceProvider')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 provider；处理 change 事件 --><el-select v-model="provider" filterable clearable @change="changeProvider"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in providers 重复渲染 --><el-option v-for="item in providers" :key="item.id" :value="item.id" :label="`${item.name} · ${item.id}`" /></el-select></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('sourceSearch')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 query；处理 keyup 事件 --><el-input v-model="query" clearable @keyup.enter="search" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.tier')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 tier --><el-select v-model="tier" clearable><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="default" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="priority" /></el-select></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('priceStatus')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 status --><el-select v-model="status" clearable><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['ready', 'blocked'] 重复渲染 --><el-option v-for="value in ['ready', 'blocked']" :key="value" :value="value" :label="p(value)" /></el-select></el-form-item>
    </el-form>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!provider || busy" @click="search">{{ p('queryPrices') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="busy" @click="loadProviders(true)">{{ p('refreshSource') }}</el-button><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ p('sourceSnapshot') }}: {{ fetchedAt || '—' }}</span></div>
    <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !provider 时显示 --><el-empty v-if="!provider" :description="p('sourceEmpty')" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!rows.length || busy" @click="selectPage">{{ p('selectPage') }}</el-button>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="rows" border max-height="400"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="expand"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 pre 组织此区域的内容层级与展示边界 --><pre class="source-detail">{{ JSON.stringify(row.source_cost, null, 2) }}</pre><!-- 用 p 组织此区域的内容层级与展示边界；在 row.blockers?.length 时显示 --><p v-if="row.blockers?.length">{{ p('manualPricing') }}</p></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="55"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；处理 change 事件 --><el-checkbox :disabled="busy" :model-value="selected.has(key(row))" :aria-label="row.model_id + ' ' + row.service_tier" @change="toggle(row, $event)" /></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="model_id" :label="p('sourceModel')" min-width="220" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="p('model')" min-width="140" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="service_tier" :label="t('workspace.tier')" width="100" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；按 dimension in priceDimensions 重复渲染 --><el-table-column v-for="dimension in priceDimensions" :key="dimension" :label="t('workspace.dimensions.' + dimension)" min-width="125"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.prices?.[dimension]?.price ?? p('missingPrice') }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('unitSize')" min-width="125"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default>USD / 1000000</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('outcome')" min-width="200"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ (row.blockers || []).join('; ') || p('ready') }}</template></el-table-column>
      </el-table>
      <!-- 把页码与页大小变更交给列表查询边界处理；绑定 page；处理 current-change 事件 --><el-pagination v-model:current-page="page" :page-size="50" :total="total" layout="total, prev, pager, next" :disabled="busy" @current-change="fetchRows" />
    </template>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ p('selectedCount', { count: selected.size }) }}</h3><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('mappingHelp') }}</p>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManageMetadata 时显示；处理 click 事件 --><el-button v-if="canManageMetadata" @click="$emit('metadata')">{{ t('workspace.manageMetadata') }}</el-button></div>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="Array.from(selected.values())" border>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="model_id" :label="p('sourceModel')" min-width="180" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="service_tier" :label="t('workspace.tier')" width="100" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('targetModel')" min-width="220"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 row.target_model --><LazyRemoteSelect :disabled="busy" v-model="row.target_model" :load-options="modelLookup" :selected-options="row.target_model ? [{ value: row.target_model, label: row.target_model }] : []" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('dimensions')" min-width="230"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 el-checkbox-group 组织此区域的内容层级与展示边界；绑定 row.dimensions --><el-checkbox-group v-model="row.dimensions" :disabled="busy"><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；按 dimension in Object.keys(row.prices || {}) 重复渲染 --><el-checkbox v-for="dimension in Object.keys(row.prices || {})" :key="dimension" :value="dimension">{{ t('workspace.dimensions.' + dimension) }}: {{ row.prices[dimension].price }}</el-checkbox></el-checkbox-group><!-- 用 p 组织此区域的内容层级与展示边界；在 !row.dimensions.length 时显示 --><p v-if="!row.dimensions.length">{{ p('noDimensions') }}</p></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link :disabled="busy" @click="selected.delete(key(row))">{{ p('remove') }}</el-button></template></el-table-column>
    </el-table>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 preview 时显示 --><template v-if="preview">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="preview.scope_notice || p('sourceHelp')" :type="preview.blocked ? 'warning' : 'info'" :closable="false" />
      <!-- 用 div 组织此区域的内容层级与展示边界；按 (item, index) in preview.items 重复渲染 --><div v-for="(item, index) in preview.items" :key="index"><!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ item.model_id }} · {{ item.service_tier }} → {{ item.target_model || p('targetModel') }}</h4><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；按 reason in item.blockers || [] 重复渲染 --><el-alert v-for="reason in item.blockers || []" :key="reason" :title="reason" type="warning" :closable="false" /><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；按 warning in item.warnings || [] 重复渲染 --><el-alert v-for="warning in item.warnings || []" :key="warning" :title="warning" type="warning" :closable="false" /><!-- 用 details 组织此区域的内容层级与展示边界；在 item.source?.source_cost 时显示 --><details v-if="item.source?.source_cost"><!-- 用 summary 组织此区域的内容层级与展示边界 --><summary>{{ p('sourceModel') }} · {{ p('changes') }}</summary><!-- 用 pre 组织此区域的内容层级与展示边界 --><pre class="source-detail">{{ JSON.stringify(item.source.source_cost, null, 2) }}</pre></details><!-- 用 PriceImportChanges 组织此区域的内容层级与展示边界 --><PriceImportChanges :items="item.changes || []" /></div>
      <!-- 用 p 组织此区域的内容层级与展示边界；在 preview.blocked 时显示 --><p v-if="preview.blocked">{{ p('manualPricing') }}</p>
    </template>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canDraft || !selected.size || busy" @click="previewImport">{{ p('previewImport') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!canDraft || !preview || preview.blocked || busy" @click="applyImport">{{ p('applyImport') }}</el-button></div>
  </section>
</template>
<script setup>
// 复用 ../../utils/priceImportSession 的正式接口，避免在本模块复制其实现
import { readPriceImportSession, savePriceImportSession } from '../../utils/priceImportSession'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
// 复用 ../../api/rates 的正式接口，避免在本模块复制其实现
import { rates } from '../../api/rates'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 复用 ./PriceImportChanges.vue 的正式接口，避免在本模块复制其实现
import PriceImportChanges from './PriceImportChanges.vue'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ enterpriseId: { type: Number, required: true }, catalogId: { type: Number, default: null }, catalogStatus: { type: String, default: '' }, canDraft: Boolean, canManageMetadata: Boolean, active: { type: Boolean, default: true }, sessionKey: { type: String, default: '' } })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['metadata', 'imported'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体
const { t } = useI18n(), p = (key, args) => t(`payg.${key}`, args)
// 将 providers 纳入响应式状态，使界面跟随其变化更新；将 provider 纳入响应式状态，使界面跟随其变化更新；将 query 纳入响应式状态，使界面跟随其变化更新；将 tier 纳入响应式状态，使界面跟随其变化更新；将…
const providers = ref([]), provider = ref(''), query = ref(''), tier = ref(''), status = ref(''), page = ref(1), total = ref(0), rows = ref([]), snapshot = ref(''), fetchedAt = ref(''), busy = ref(false), error = ref(''), preview = ref(null)
// 将 refreshed 纳入响应式状态，使界面跟随其变化更新；将 lastSuccess 纳入响应式状态，使界面跟随其变化更新
const refreshed = ref(false), lastSuccess = ref(null)
// 经 Map 准备 sourceSessions，供后续状态判断或输出复用
const sourceSessions = new Map()
// 保存 currentProvider 的阶段状态，供 ModelsDevImport 后续判断与输出使用；保存 sessionOwner 的阶段状态，供 ModelsDevImport 后续判断与输出使用
let currentProvider = '', sessionOwner = ''
// 定义函数 rememberSession，接收 无显式参数
function rememberSession() { savePriceImportSession(sessionOwner, { provider: provider.value, query: query.value, tier: tier.value, status: status.value, page: page.value, selections: [...selected.entries()], sources: [...sourceSessions.entries()], lastSuccess: lastSuccess.value }) }
// 将 selected 纳入响应式状态，使界面跟随其变化更新；固定 priceDimensions 的成员与顺序，使后续处理有明确输入范围
const selected = reactive(new Map()), priceDimensions = ['input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_creation_tokens', 'reasoning_tokens']
// 保存 epoch 的阶段状态，供 ModelsDevImport 后续判断与输出使用；保存 previewBody 的阶段状态，供 ModelsDevImport 后续判断与输出使用
let epoch = 0, previewBody = null
// 为 key 固定可复用的处理边界，调用时再执行函数体
const key = row => JSON.stringify([row.model_id, row.service_tier])
// 经 createLookupLoader 准备 lookup，供后续状态判断或输出复用
const lookup = createLookupLoader('modelCollections', () => ({ enterprise_id: props.enterpriseId }))
// 定义异步函数 modelLookup，接收 query
async function modelLookup(query) { const result = await lookup(query); return { ...result, items: result.items.map(item => ({ ...item, value: item.code })) } }
// 从响应式依赖派生 selectionBody，避免维护另一份可漂移状态
const selectionBody = computed(() => ({ catalog_id: props.catalogStatus === 'draft' ? props.catalogId : null, snapshot_id: snapshot.value, provider_id: provider.value, selections: Array.from(selected.values()).map(row => ({ model_id: row.model_id, service_tier: row.service_tier, target_model: row.target_model || '', dimensions: row.dimensions })) }))
// 从响应式依赖派生 fingerprint，避免维护另一份可漂移状态
const fingerprint = computed(() => JSON.stringify(selectionBody.value))
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.catalogId, props.catalogStatus], () => { epoch++; busy.value = false; preview.value = null; previewBody = null }, { flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(fingerprint, () => { preview.value = null; previewBody = null }, { flush: 'sync' })
// 定义异步函数 run，接收 action
async function run(action) { if (busy.value) return; const current = epoch; busy.value = true; error.value = ''; try { await action(current) } catch (failure) { if (current === epoch) error.value = errorMessage(failure, p('failed')) } finally { if (current === epoch) busy.value = false } }
// 定义异步函数 loadProviders，接收 refresh = false
async function loadProviders(refresh = false) { await run(async current => { const result = await rates.modelsDevProviders(props.enterpriseId, { refresh }); if (current !== epoch) return; providers.value = result.items; snapshot.value = result.snapshot_id; fetchedAt.value = result.fetched_at; if (refresh) { refreshed.value = true; preview.value = null; previewBody = null; rows.value = []; total.value = 0 } }) }
// 定义函数 changeProvider，接收 无显式参数
function changeProvider() {
  // 根据 currentProvider 区分处理路径，只推进当前适用的逻辑
  if (currentProvider) sourceSessions.set(currentProvider, { selections: JSON.parse(JSON.stringify([...selected.entries()])), query: query.value, tier: tier.value, status: status.value, page: page.value })
  // 推进 epoch 的累计状态，将本轮处理计入后续判断
  epoch++; busy.value = false; selected.clear(); rows.value = []; total.value = 0; preview.value = null; previewBody = null
  // 经 sourceSessions.get 准备 saved，供后续状态判断或输出复用
  const saved = sourceSessions.get(provider.value)
  // 同步 query.value 的阶段状态，使后续读取反映本次处理结果
  query.value = saved?.query || ''; tier.value = saved?.tier || ''; status.value = saved?.status || ''; page.value = saved?.page || 1
  // 逐项处理 saved、selections，限定本轮处理的输入范围
  for (const [key, row] of saved?.selections || []) selected.set(key, row)
  // 同步 currentProvider 的阶段状态，使后续读取反映本次处理结果
  currentProvider = provider.value
}
// 定义异步函数 search，接收 无显式参数
async function search() { page.value = 1; await fetchRows() }
// 定义异步函数 fetchRows，接收 无显式参数
async function fetchRows() { if (!provider.value) return; const filters = { provider_id: provider.value, q: query.value || undefined, tier: tier.value || undefined, price_status: status.value || undefined, page: page.value, page_size: 50, snapshot_id: snapshot.value }; await run(async current => { const result = await rates.modelsDevModels(props.enterpriseId, filters); if (current !== epoch) return; rows.value = result.items; total.value = result.total; snapshot.value = result.snapshot_id; fetchedAt.value = result.fetched_at }) }
// 定义函数 toggle，接收 row, checked
function toggle(row, checked) { if (checked) selected.set(key(row), { ...row, target_model: row.target_model || '', dimensions: Object.keys(row.prices || {}) }); else selected.delete(key(row)) }
// 定义函数 selectPage，接收 无显式参数
function selectPage() { for (const row of rows.value) if (!selected.has(key(row))) toggle(row, true) }
// 定义异步函数 previewImport，接收 无显式参数
async function previewImport() { if (!props.canDraft || !selected.size) return; await run(async current => {
  // 用户主动重新校验后，失败不得留下上一次可应用的确认；选择本身继续保留。
  preview.value = null; previewBody = null
  // 根据 Array、from、selected、values、some 区分处理路径，只推进当前适用的逻辑
  if (Array.from(selected.values()).some(row => !row.dimensions.length)) throw new Error(p('noDimensions')); const body = JSON.parse(fingerprint.value), stamp = fingerprint.value; const result = await rates.importModelsDev(props.enterpriseId, { ...body, preview: true }); if (current !== epoch || stamp !== fingerprint.value) return; preview.value = result; previewBody = body }) }
// 定义异步函数 applyImport，接收 无显式参数
async function applyImport() { if (!props.canDraft || !preview.value || preview.value.blocked || !previewBody) return; const body = { ...previewBody, preview: false, preview_token: preview.value.preview_token }; await run(async current => { let result
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { result = await rates.importModelsDev(props.enterpriseId, body) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (failure) {
    // 服务端已判定来源/目标冲突时必须重做预览；网络失败仍保留同一 token 供幂等重试。
    if (current === epoch && failure?.response?.status === 409) { preview.value = null; previewBody = null }
    // 将此路径的失败交给调用方处理，避免按成功状态继续推进
    throw failure
  }
  // 根据 current、epoch 区分处理路径，只推进当前适用的逻辑
  if (current !== epoch) return; lastSuccess.value = { catalog: result.catalog_id, count: result.items?.length || 0 }; preview.value = null; previewBody = null; emit('imported', result) }) }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.enterpriseId, props.sessionKey], () => {
  // 通过 rememberSession 完成 ModelsDevImport 此阶段的边界操作
  rememberSession(); sessionOwner = props.sessionKey || ''
  // 推进 epoch 的累计状态，将本轮处理计入后续判断
  epoch++; busy.value = false; provider.value = ''; currentProvider = ''; sourceSessions.clear(); lastSuccess.value = null; selected.clear(); rows.value = []; providers.value = []; snapshot.value = ''; preview.value = null; previewBody = null
  // 经 readPriceImportSession 准备 remembered，供后续状态判断或输出复用
  const remembered = readPriceImportSession(sessionOwner)
  // 根据 remembered 区分处理路径，只推进当前适用的逻辑
  if (remembered) {
    // 同步 provider.value 的阶段状态，使后续读取反映本次处理结果
    provider.value = remembered.provider; currentProvider = remembered.provider
    // 同步 query.value 的阶段状态，使后续读取反映本次处理结果
    query.value = remembered.query; tier.value = remembered.tier; status.value = remembered.status; page.value = remembered.page
    // 逐项处理 remembered、selections，限定本轮处理的输入范围
    for (const [key, row] of remembered.selections || []) selected.set(key, row)
    // 逐项处理 remembered、sources，限定本轮处理的输入范围
    for (const [key, row] of remembered.sources || []) sourceSessions.set(key, row)
    // 同步 lastSuccess.value 的阶段状态，使后续读取反映本次处理结果
    lastSuccess.value = remembered.lastSuccess; refreshed.value = true
  }
  // 通过 loadProviders 完成 ModelsDevImport 此阶段的边界操作
  loadProviders()
}, { immediate: true })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.active, active => { if (active === false) { epoch++; busy.value = false; preview.value = null; previewBody = null; rememberSession() } })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { rememberSession(); epoch++ })
</script>
<style scoped>
/* 将下列呈现约束限定到 .source-detail，避免影响其他区域 */
.source-detail{/* 定义内容超出可用区域时的呈现边界，保持布局可控 */white-space:pre-wrap;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */overflow-wrap:anywhere;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:16px}
/* 将下列呈现约束限定到 .filters，避免影响其他区域 */
.filters{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(auto-fit,minmax(180px,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:16px}/* 将下列呈现约束限定到 .toolbar，避免影响其他区域 */.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0}/* 将下列呈现约束限定到 .el-pagination，避免影响其他区域 */.el-pagination{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0}/* 将下列呈现约束限定到 .el-checkbox-group，避免影响其他区域 */.el-checkbox-group{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid}/* 将下列呈现约束限定到 .el-alert，避免影响其他区域 */.el-alert{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:12px 0}
</style>

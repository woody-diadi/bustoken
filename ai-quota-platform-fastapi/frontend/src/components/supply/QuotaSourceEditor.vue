<template>
  <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；处理 update:model-value 事件 --><el-dialog :model-value="open" :title="item?.id ? t('supply.query.editEnterprise') : t('supply.query.newEnterprise')" width="min(1060px, 96vw)" destroy-on-close @update:model-value="$emit('close')">
    <!-- A template is copied only during creation; all subsequent edits belong to the enterprise. -->
    <el-alert :title="t('supply.query.enterpriseOnly')" type="info" :closable="false" />
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="quota-editor__form">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-editor__grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !item?.id 时显示 --><el-form-item v-if="!item?.id" :label="t('supply.query.reuseTemplate')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 templateCode；处理 change 事件 --><el-select v-model="templateCode" clearable @change="reuse"><!-- 向所属选择控件声明一个可选值及其展示内容；按 preset in presets 重复渲染 --><el-option v-for="preset in presets" :key="preset.code" :label="preset.label" :value="preset.code" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.columns.provider')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 providerId --><LazyRemoteSelect v-model="providerId" :load-options="providerLookup" :selected-options="selectedProvider" :disabled="!!item?.id" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 definition.name --><el-input v-model="definition.name" maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.query.defaultConfig')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 isDefault --><el-switch v-model="isDefault" /><!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ t('supply.query.defaultHelp') }}</small></el-form-item>
      </div>
      <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 tab；处理 tab-change 事件 --><el-tabs v-model="tab" @tab-change="changeTab">
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.query.requestAndFields')" name="form">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-editor__grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.resourceMode')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 definition.resource_mode --><el-select v-model="definition.resource_mode"><!-- 向所属选择控件声明一个可选值及其展示内容；按 mode in ['quota_windows', 'prepaid_balance'] 重复渲染 --><el-option v-for="mode in ['quota_windows', 'prepaid_balance']" :key="mode" :value="mode" :label="t('supply.options.availabilityMode.' + mode)" /></el-select></el-form-item>
          </div>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 definition.request 时显示 --><template v-if="definition.request">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-editor__endpoint"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 definition.request.method --><el-select v-model="definition.request.method"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="GET" label="GET" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="POST" label="POST" /></el-select><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 definition.request.url；处理 change 事件 --><el-input v-model="definition.request.url" @change="definition.host_allowlist = undefined" placeholder="https://api.example.com/usage" /></div>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.sourceAuthScheme')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 definition.request.auth_scheme --><el-select v-model="definition.request.auth_scheme"><!-- 向所属选择控件声明一个可选值及其展示内容；按 scheme in ['none', 'bearer_api_key', 'x_api_key'] 重复渲染 --><el-option v-for="scheme in ['none', 'bearer_api_key', 'x_api_key']" :key="scheme" :value="scheme" :label="t('supply.options.sourceAuthScheme.' + scheme)" /></el-select><!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ t('supply.query.credentialHelp') }}</small></el-form-item>
            <!-- 用 QuotaMappingEditor 组织此区域的内容层级与展示边界；绑定 definition.mapping；处理 valid 事件 --><QuotaMappingEditor v-model="definition.mapping" :mode="definition.resource_mode" @valid="mappingValid = $event" />
          </template>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-editor__grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.pollEnabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 definition.poll_policy.poll_enabled --><el-switch v-model="definition.poll_policy.poll_enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.pollInterval')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 definition.poll_policy.interval_seconds --><el-input-number v-model="definition.poll_policy.interval_seconds" :min="60" :max="604800" /></el-form-item>
          </div>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.query.fullDefinition')" name="json"><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('supply.query.jsonHelp') }}</p><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 jsonText；处理 input 事件 --><el-input v-model="jsonText" type="textarea" :rows="22" spellcheck="false" @input="jsonDirty = true" /></el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.query.preview')" name="preview">
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('supply.query.previewHelp') }}</p><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 sample --><el-input v-model="sample" type="textarea" :rows="8" spellcheck="false" />
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button class="quota-editor__preview" :loading="previewing" @click="preview">{{ t('supply.query.runPreview') }}</el-button>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 previewResult 时显示 --><el-table v-if="previewResult" :data="previewResult.fields" size="small"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="window_type" :label="t('supply.columns.window')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="label" :label="t('supply.query.label')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.upstreamValue')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.found ? reportedText(row.value, t('supply.query.unreported')) : t('supply.query.unreported') }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit" :label="t('supply.query.unit')" /></el-table>
        </el-tab-pane>
      </el-tabs>
    </el-form>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="$emit('close')">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="save">{{ t('supply.actions.validateSave') }}</el-button></template>
  </el-dialog>
</template>

<script setup>
// The editor sends the full copied definition; preset identity never locks enterprise fields.
import { computed, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 复用 ./QuotaMappingEditor.vue 的正式接口，避免在本模块复制其实现
import QuotaMappingEditor from './QuotaMappingEditor.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../utils/quotaFields.js 的正式接口，避免在本模块复制其实现
import { reportedText } from '../../utils/quotaFields.js'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ open: Boolean, item: Object, presets: Array, enterpriseId: Number })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['close', 'saved'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 definition 纳入响应式状态，使界面跟随其变化更新
const definition = ref({})
// 将 providerId 纳入响应式状态，使界面跟随其变化更新
const providerId = ref(null)
// 将 isDefault 纳入响应式状态，使界面跟随其变化更新
const isDefault = ref(false)
// 将 templateCode 纳入响应式状态，使界面跟随其变化更新
const templateCode = ref('')
// 将 tab 纳入响应式状态，使界面跟随其变化更新
const tab = ref('form')
// 将 jsonText 纳入响应式状态，使界面跟随其变化更新
const jsonText = ref('')
// 将 jsonDirty 纳入响应式状态，使界面跟随其变化更新
const jsonDirty = ref(false)
// 将 mappingValid 纳入响应式状态，使界面跟随其变化更新
const mappingValid = ref(true)
// 将 sample 纳入响应式状态，使界面跟随其变化更新
const sample = ref('{}')
// 将 previewResult 纳入响应式状态，使界面跟随其变化更新
const previewResult = ref(null)
// 将 previewing 纳入响应式状态，使界面跟随其变化更新
const previewing = ref(false)
// 将 saving 纳入响应式状态，使界面跟随其变化更新
const saving = ref(false)
// 将 error 纳入响应式状态，使界面跟随其变化更新
const error = ref('')
// 经 createLookupLoader 准备 providerLookup，供后续状态判断或输出复用
const providerLookup = createLookupLoader('providers', () => ({ enterprise_id: props.enterpriseId }))
// 从响应式依赖派生 selectedProvider，避免维护另一份可漂移状态
const selectedProvider = computed(() => props.item?.provider_id ? [{ value: props.item.provider_id, label: props.item.provider_name || '#' + props.item.provider_id }] : [])
// Request defaults contain no credentials; each query injects the selected account's key.
const requestDefaults = () => ({ method: 'GET', url: '', auth_scheme: 'bearer_api_key', headers: { Accept: 'application/json' } })
// 为 defaults 固定可复用的处理边界，调用时再执行函数体
const defaults = () => ({ name: '', resource_mode: 'quota_windows', acquisition_mode: 'active_http', request: requestDefaults(), mapping: {}, poll_policy: { poll_enabled: true, interval_seconds: 1200, freshness_grace_seconds: 300, failure_retry_min_seconds: 60, failure_retry_max_seconds: 3600, jitter_ratio: '0.1' } })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.open, open => {
  // 根据 open 区分处理路径，只推进当前适用的逻辑
  if (!open) return
  // 同步 definition.value 的阶段状态，使后续读取反映本次处理结果
  definition.value = JSON.parse(JSON.stringify(props.item?.definition || defaults()))
  // 同步 providerId.value 的阶段状态，使后续读取反映本次处理结果
  providerId.value = props.item?.provider_id || null
  // 同步 isDefault.value 的阶段状态，使后续读取反映本次处理结果
  isDefault.value = Boolean(props.item?.is_default)
  // 同步 templateCode.value 的阶段状态，使后续读取反映本次处理结果
  templateCode.value = ''; tab.value = 'form'; error.value = ''; sample.value = '{}'
  // 同步 jsonDirty.value 的阶段状态，使后续读取反映本次处理结果
  jsonDirty.value = false; mappingValid.value = true; previewResult.value = null
}, { immediate: true })
// 定义函数 reuse，接收 code
function reuse(code) {
  // Selecting a template copies data and is available only on new enterprise configurations.
  const preset = props.presets.find(item => item.code === code)
  // 根据 preset 区分处理路径，只推进当前适用的逻辑
  if (!preset) return
  // 经 JSON.parse 准备 copy，供后续状态判断或输出复用
  const copy = JSON.parse(JSON.stringify(preset))
  // 同步 definition.value 的阶段状态，使后续读取反映本次处理结果
  definition.value = { ...defaults(), name: definition.value.name || copy.label, resource_mode: copy.resource_mode, acquisition_mode: copy.acquisition_mode, request: copy.request, mapping: copy.mapping, poll_policy: copy.poll_policy }
  // 同步 sample.value 的阶段状态，使后续读取反映本次处理结果
  sample.value = JSON.stringify(copy.sample_response || {}, null, 2); previewResult.value = null
}
// 定义函数 syncJson，接收 无显式参数
function syncJson() {
  // 根据 jsonDirty、value 区分处理路径，只推进当前适用的逻辑
  if (!jsonDirty.value) return
  // 经 JSON.parse 准备 parsed，供后续状态判断或输出复用
  const parsed = JSON.parse(jsonText.value)
  // 根据 parsed、Array、isArray、poll_policy、mapping 区分处理路径，只推进当前适用的逻辑
  if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object' || !parsed.poll_policy || !parsed.mapping) throw new Error(t('supply.query.invalidDefinition'))
  // 同步 definition.value 的阶段状态，使后续读取反映本次处理结果
  definition.value = parsed; jsonDirty.value = false; mappingValid.value = true
}
// 定义函数 changeTab，接收 next
function changeTab(next) {
  // Invalid JSON stays visible instead of silently replacing the user's edits.
  try { syncJson(); error.value = ''; if (next === 'json') jsonText.value = JSON.stringify(definition.value, null, 2) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch { error.value = t('supply.query.invalidDefinition'); tab.value = 'json' }
}
// 定义异步函数 preview，接收 无显式参数
async function preview() {
  // 同步 previewResult.value 的阶段状态，使后续读取反映本次处理结果
  previewResult.value = null; previewing.value = true; error.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 syncJson 完成 QuotaSourceEditor 此阶段的边界操作
    syncJson()
    // 根据 mappingValid、value 区分处理路径，只推进当前适用的逻辑
    if (!mappingValid.value) throw new Error(t('supply.query.mappingInvalid'))
    // 同步 previewResult.value 的阶段状态，使后续读取反映本次处理结果
    previewResult.value = await supply.previewQuotaSource({ definition: definition.value, payload: JSON.parse(sample.value) })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { error.value = errorMessage(failure, t('supply.query.invalidDefinition')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { previewing.value = false }
}
// 定义异步函数 save，接收 无显式参数
async function save() {
  // Required fields and active mapping rows are checked before any mutation.
  if (saving.value) return
  // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
  error.value = ''; saving.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 syncJson 完成 QuotaSourceEditor 此阶段的边界操作
    syncJson()
    // 根据 providerId、value、definition、name、props 区分处理路径，只推进当前适用的逻辑
    if (!providerId.value || !definition.value.name || !props.enterpriseId) throw new Error(t('supply.query.requiredFields'))
    // 根据 mappingValid、value 区分处理路径，只推进当前适用的逻辑
    if (!mappingValid.value) throw new Error(t('supply.query.mappingInvalid'))
    // 固定 body 的成员与顺序，使后续处理有明确输入范围
    const body = { ...definition.value, provider_id: providerId.value, enterprise_id: props.enterpriseId, scope: 'enterprise', is_default: isDefault.value }
    // 根据 props、item、id、templateCode、value 区分处理路径，只推进当前适用的逻辑
    if (!props.item?.id && templateCode.value) body.preset_code = templateCode.value
    // 根据 props、item、id 区分处理路径，只推进当前适用的逻辑
    if (props.item?.id) await supply.updateQuotaSource(props.item.id, body)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else await supply.createQuotaSource(body)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('common.saved')); emit('saved'); emit('close')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { error.value = errorMessage(failure, t('common.requestFailed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { saving.value = false }
}
</script>

<style scoped>
/* Keep the form usable on desktop and narrow drawers without fixed pixel columns. */
.quota-editor__form { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
/* 将下列呈现约束限定到 .quota-editor__grid，避免影响其他区域 */
.quota-editor__grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px 20px; }
/* 将下列呈现约束限定到 .quota-editor__endpoint，避免影响其他区域 */
.quota-editor__endpoint { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 110px 1fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 12px 0 20px; }
/* 将下列呈现约束限定到 .quota-editor__preview，避免影响其他区域 */
.quota-editor__preview { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 12px 0; }
/* 将下列呈现约束限定到 .quota-editor__form small，避免影响其他区域 */
.quota-editor__form small { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 6px 0; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 650px) { /* 将下列呈现约束限定到 .quota-editor__grid，避免影响其他区域 */ .quota-editor__grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } }
</style>

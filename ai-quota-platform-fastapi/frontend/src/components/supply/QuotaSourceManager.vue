<template>
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-manager">
    <!-- The library is read-only; only enterprise rows expose mutations or execution. -->
    <el-tabs v-model="scope">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.query.enterpriseConfigs')" name="enterprise">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-manager__toolbar"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 keyword --><el-input v-model="keyword" clearable :placeholder="t('supply.query.search')" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure 时显示；处理 click 事件 --><el-button v-if="canConfigure" type="primary" :icon="Plus" :disabled="!enterpriseId" @click="edit(null)">{{ t('supply.query.newEnterprise') }}</el-button></div>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !enterpriseId 时显示 --><el-alert v-if="!enterpriseId" :title="t('supply.query.chooseEnterprise')" type="info" :closable="false" />
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="filtered" row-key="id" stripe>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('supply.fields.name')" min-width="185"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link @click="inspected = row">{{ row.name }}</el-button><!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 row.is_default 时显示 --><el-tag v-if="row.is_default" size="small">{{ t('supply.query.defaultConfig') }}</el-tag></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.provider')" min-width="145"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row.provider_id) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fields.resourceMode')" min-width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('supply.options.availabilityMode.' + row.resource_mode) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fields.pollInterval')" width="135"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.poll_enabled ? row.poll_interval_seconds + ' s' : '—' }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.status')" width="115"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 canEdit(row) 时显示；处理 change 事件 --><el-switch v-if="canEdit(row)" :model-value="row.enabled" :loading="busy === row.id" @change="toggle(row, $event)" /><!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ row.enabled ? t('supply.options.status.active') : t('supply.options.status.inactive') }}</span></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.verification')" min-width="115"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('supply.query.verified.' + row.verification_status) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.operation')" width="230" fixed="right"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 canEdit(row) 时显示 --><template v-if="canEdit(row)"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" @click="edit(row)">{{ t('common.edit') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" @click="openTest(row)">{{ t('supply.query.test') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="danger" @click="remove(row)">{{ t('common.delete') }}</el-button></template></template></el-table-column>
        </el-table>
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.query.builtinTemplates')" name="templates">
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('supply.query.readonlyHelp')" type="info" :closable="false" />
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-manager__templates"><!-- 用 section 组织此区域的内容层级与展示边界；按 preset in presets 重复渲染 --><section v-for="preset in presets" :key="preset.code" class="quota-manager__template"><!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ preset.label }}</strong><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag size="small" type="info">{{ t('supply.query.readonly') }}</el-tag></div><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('supply.options.availabilityMode.' + preset.resource_mode) }}</p><!-- 用 code 组织此区域的内容层级与展示边界 --><code>{{ preset.request?.url }}</code><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="inspected = preset">{{ t('supply.query.viewDefinition') }}</el-button></section></div>
      </el-tab-pane>
    </el-tabs>
    <!-- 用 QuotaSourceEditor 组织此区域的内容层级与展示边界；处理 close 事件；处理 saved 事件 --><QuotaSourceEditor :open="editorOpen" :item="editing" :presets="presets" :enterprise-id="enterpriseId" @close="editorOpen = false" @saved="$emit('changed')" />
    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；处理 update:model-value 事件 --><el-drawer :model-value="!!inspected" :title="inspected?.name || inspected?.label" size="min(760px, 96vw)" @update:model-value="inspected = null">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="inspected?.readonly ? t('supply.query.readonlyHelp') : t('supply.query.enterpriseOnly')" type="info" :closable="false" />
      <!-- 用 pre 组织此区域的内容层级与展示边界 --><pre class="quota-manager__json">{{ JSON.stringify(inspected?.definition || templateDefinition(inspected), null, 2) }}</pre>
    </el-drawer>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 testingOpen --><el-dialog v-model="testingOpen" :title="t('supply.dialogs.testQuotaSource')" width="min(760px, 96vw)" destroy-on-close>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('supply.query.credentialHelp')" type="info" :closable="false" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.testAccount')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 testAccount --><LazyRemoteSelect :key="testSource?.id" v-model="testAccount" :load-options="accountLookup" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.enableAfterTest')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 enableAfterTest --><el-switch v-model="enableAfterTest" /></el-form-item></el-form>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 testResult 时显示 --><el-alert v-if="testResult" :title="testResult.succeeded ? t('supply.messages.quotaSourceTestPassed') : t('supply.messages.quotaSourceTestFailed', { code: testResult.failure_code || testResult.status })" :type="testResult.succeeded ? 'success' : 'error'" :closable="false" />
      <!-- 用 pre 组织此区域的内容层级与展示边界；在 testResult 时显示 --><pre v-if="testResult" class="quota-manager__json">{{ JSON.stringify(testResult, null, 2) }}</pre>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="testingOpen = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="testing" :disabled="!testAccount" @click="runTest">{{ t('supply.actions.runTest') }}</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup>
// Mutations always include the selected enterprise; templates have no mutable row ID.
import { computed, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Plus } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 复用 ./QuotaSourceEditor.vue 的正式接口，避免在本模块复制其实现
import QuotaSourceEditor from './QuotaSourceEditor.vue'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ sources: Array, presets: Array, providerName: Function, enterpriseId: Number, canConfigure: Boolean })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['changed'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 scope 纳入响应式状态，使界面跟随其变化更新
const scope = ref('enterprise')
// 将 keyword 纳入响应式状态，使界面跟随其变化更新
const keyword = ref('')
// 将 inspected 纳入响应式状态，使界面跟随其变化更新
const inspected = ref(null)
// 将 editing 纳入响应式状态，使界面跟随其变化更新
const editing = ref(null)
// 将 editorOpen 纳入响应式状态，使界面跟随其变化更新
const editorOpen = ref(false)
// 将 busy 纳入响应式状态，使界面跟随其变化更新
const busy = ref(null)
// 将 testSource 纳入响应式状态，使界面跟随其变化更新
const testSource = ref(null)
// 将 testAccount 纳入响应式状态，使界面跟随其变化更新
const testAccount = ref(null)
// 将 testResult 纳入响应式状态，使界面跟随其变化更新
const testResult = ref(null)
// 将 testingOpen 纳入响应式状态，使界面跟随其变化更新
const testingOpen = ref(false)
// 将 testing 纳入响应式状态，使界面跟随其变化更新
const testing = ref(false)
// 将 enableAfterTest 纳入响应式状态，使界面跟随其变化更新
const enableAfterTest = ref(true)
// A tenant switch discards the previous tenant's open mutation dialogs.
watch(() => props.enterpriseId, () => { editorOpen.value = false; testingOpen.value = false; inspected.value = null })
// 从响应式依赖派生 filtered，避免维护另一份可漂移状态
const filtered = computed(() => (props.sources || []).filter(item => item.scope === 'enterprise' && [item.name, props.providerName(item.provider_id)].join(' ').toLowerCase().includes(keyword.value.toLowerCase())))
// 经 createLookupLoader 准备 accountLookup，供后续状态判断或输出复用
const accountLookup = createLookupLoader('providerAccounts', () => ({ enterprise_id: testSource.value?.enterprise_id, scope: 'enterprise', provider_id: testSource.value?.provider_id, availability_mode: testSource.value?.resource_mode, auth_scheme: testSource.value?.auth_scheme === 'none' ? undefined : 'api_key' }))
// 定义函数 canEdit，接收 row
function canEdit(row) { return props.canConfigure && row.scope === 'enterprise' && row.enterprise_id === props.enterpriseId }
// Backfill the provider label from the parent catalogue without loading the full catalogue again.
function edit(row) { editing.value = row ? { ...row, provider_name: props.providerName(row.provider_id) } : null; editorOpen.value = true }
// 定义函数 templateDefinition，接收 preset
function templateDefinition(preset) {
  // Public JSON contains every editable template setting and no simulated usage.
  if (!preset) return {}
  // 将 name、preset、label、resource_mode、acquisition_mode 交还调用方，结束本次处理路径
  return { name: preset.label, resource_mode: preset.resource_mode, acquisition_mode: preset.acquisition_mode, request: preset.request, mapping: preset.mapping, poll_policy: preset.poll_policy }
}
// 定义异步函数 toggle，接收 row, enabled
async function toggle(row, enabled) {
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = row.id
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { await supply.updateQuotaSource(row.id, { enterprise_id: row.enterprise_id, enabled }); emit('changed') }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (failure) { ElMessage.error(errorMessage(failure, t('common.requestFailed'))) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { busy.value = null }
}
// 定义异步函数 remove，接收 row
async function remove(row) {
  // The API also checks references atomically, so a concurrent binding cannot be orphaned.
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('supply.query.deletePrompt', { name: row.name }), t('common.delete'), { type: 'warning' })
    // 通过 supply.deleteQuotaSource 完成 QuotaSourceManager 此阶段的边界操作
    await supply.deleteQuotaSource(row.id, { enterprise_id: row.enterprise_id })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('common.deleted')); emit('changed')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (failure !== 'cancel' && failure !== 'close') ElMessage.error(errorMessage(failure, t('common.requestFailed'))) }
}
// 定义函数 openTest，接收 row
function openTest(row) { testSource.value = row; testAccount.value = null; testResult.value = null; testingOpen.value = true }
// 定义异步函数 runTest，接收 无显式参数
async function runTest() {
  // 同步 testing.value 的阶段状态，使后续读取反映本次处理结果
  testing.value = true; testResult.value = null
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 同步 testResult.value 的阶段状态，使后续读取反映本次处理结果
    testResult.value = await supply.testQuotaSource(testSource.value.id, { enterprise_id: testSource.value.enterprise_id, account_id: testAccount.value, enable: enableAfterTest.value })
    // 通过已声明的事件通知父组件，由父级协调后续状态变更
    emit('changed')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { ElMessage.error(errorMessage(failure, t('common.requestFailed'))) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { testing.value = false }
}
</script>

<style scoped>
/* Template cards remain compact; long endpoints and JSON wrap inside the available width. */
.quota-manager__toolbar { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .quota-manager__toolbar :deep(.el-input)，避免影响其他区域 */
.quota-manager__toolbar :deep(.el-input) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 360px; }
/* 将下列呈现约束限定到 .quota-manager__templates，避免影响其他区域 */
.quota-manager__templates { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 18px; }
/* 将下列呈现约束限定到 .quota-manager__template，避免影响其他区域 */
.quota-manager__template { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 12px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 20px; }
/* 将下列呈现约束限定到 .quota-manager__template > div，避免影响其他区域 */
.quota-manager__template > div { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; }
/* 将下列呈现约束限定到 .quota-manager__template p，避免影响其他区域 */
.quota-manager__template p { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); }
/* 将下列呈现约束限定到 .quota-manager__template code，避免影响其他区域 */
.quota-manager__template code { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .quota-manager__json，避免影响其他区域 */
.quota-manager__json { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: pre-wrap; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg-soft); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 10px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font: 12px/1.7 monospace; }
</style>

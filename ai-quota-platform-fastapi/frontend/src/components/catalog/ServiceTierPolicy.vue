<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section v-loading="busy">
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 readError 时显示 --><el-alert v-if="readError" :title="p('policyReadError')" type="warning" :closable="false" show-icon />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('policyTitle')" :description="p('policyHelp')" type="info" :closable="false" />
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('policyVersion') }}: {{ version }} · {{ t('simplification.scope') }}: #{{ enterpriseId }}</p>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('simplification.contractLocation')" type="info" :closable="false" />
    <!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 editor --><el-radio-group v-model="editor" class="toolbar"><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="simple">{{ t('simplification.simple') }}</el-radio-button><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="advanced">{{ t('simplification.advanced') }}</el-radio-button></el-radio-group>
    <!-- 用 div 组织此区域的内容层级与展示边界；在 editor === 'simple' 时显示 --><div v-if="editor === 'simple'">
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('simplification.simpleHelp') }}</p>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 simpleTask === null 时显示 --><el-alert v-if="simpleTask === null" :title="t('simplification.complex')" type="warning" :closable="false" />
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="task-cards"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；按 task in fastTasks 重复渲染；处理 click 事件 --><el-button v-for="task in fastTasks" :key="task.key" :type="simpleTask === task.key ? 'primary' : 'default'" :disabled="busy || simpleTask === null" @click="chooseTask(task)"><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t(`simplification.${task.key}`) }}</strong><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t(`simplification.${task.key}Help`) }}</span></el-button></div>
    </div>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div v-show="editor === 'advanced'">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="load">{{ t('common.refresh') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="busy" @click="addRule()">{{ p('policyAdd') }}</el-button><!-- 用 el-dropdown 组织此区域的内容层级与展示边界；处理 command 事件 --><el-dropdown :disabled="busy" @command="example"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button>{{ p('policyExamples') }}</el-button><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #dropdown><!-- 用 el-dropdown-menu 组织此区域的内容层级与展示边界 --><el-dropdown-menu><!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界；按 item in examples 重复渲染 --><el-dropdown-item v-for="item in examples" :key="item.label" :command="item">{{ p(item.label) }}</el-dropdown-item></el-dropdown-menu></template></el-dropdown></div>
    <!-- 远程选择器会显式传递 disabled，保存期间需逐项禁用，避免迟到保存覆盖新增的选择。 -->
    <el-form label-position="top" :disabled="busy">
      <!-- 用 fieldset 组织此区域的内容层级与展示边界；按 (rule, index) in rules 重复渲染 --><fieldset v-for="(rule, index) in rules" :key="rule.id"><!-- 用 legend 组织此区域的内容层级与展示边界 --><legend>{{ p('policyRule') }} {{ index + 1 }}</legend><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="fields">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyTier')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 rule.tier --><el-select v-model="rule.tier"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['priority', 'flex', 'ultrafast', 'all', 'mis… 重复渲染 --><el-option v-for="value in ['priority', 'flex', 'ultrafast', 'all', 'missing']" :key="value" :value="value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyAction')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 rule.action --><el-select v-model="rule.action"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in actions 重复渲染 --><el-option v-for="value in actions" :key="value" :value="value" :label="value === 'filter' ? p('policyFilter') : value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyAccount')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 rule.account_type --><el-select v-model="rule.account_type"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['all', 'apikey', 'oauth', 'bedrock'] 重复渲染 --><el-option v-for="value in ['all', 'apikey', 'oauth', 'bedrock']" :key="value" :value="value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyUsers')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 rule.user_ids --><LazyRemoteSelect :key="`${enterpriseId}:${rule.id}`" :disabled="busy" v-model="rule.user_ids" :load-options="userLookup" multiple /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyModels')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；处理 update:model-value 事件 --><el-input :model-value="rule.model_patterns.join('\n')" type="textarea" @update:model-value="rule.model_patterns = $event.split('\n')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyFallback')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 rule.fallback_action --><el-select v-model="rule.fallback_action"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in actions 重复渲染 --><el-option v-for="value in actions" :key="value" :value="value" :label="value === 'filter' ? p('policyFilter') : value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyMessage')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 rule.block_message --><el-input v-model="rule.block_message" maxlength="512" /></el-form-item>
      </div><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="index === 0" @click="move(index, -1)">{{ p('policyUp') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="index === rules.length - 1" @click="move(index, 1)">{{ p('policyDown') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="danger" plain @click="rules.splice(index, 1)">{{ p('remove') }}</el-button></div></fieldset>
    </el-form>
    </div>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="busy || (editor === 'simple' && simpleTask === null)" @click="save">{{ p('policySave') }}</el-button></div>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('simplification.context') }}</h3>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 contextProvider；处理 change 事件 --><LazyRemoteSelect v-model="contextProvider" :load-options="providerLookup" :placeholder="t('workspace.provider')" :disabled="busy" @change="trial.account_id = null" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!contextProvider" @click="openPricing">{{ t('simplification.pricing') }}</el-button></div>
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ p('policyDryRun') }}</h3><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('policyDryHelp') }}</p>
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="busy" class="fields">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyUsers')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 trial.user_id --><LazyRemoteSelect :key="enterpriseId" :disabled="busy" v-model="trial.user_id" :load-options="userLookup" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('accountOverride')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 trial.account_id --><LazyRemoteSelect :key="`${enterpriseId}:${contextProvider}`" :disabled="busy" v-model="trial.account_id" :load-options="accountLookup" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('model')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 trial.model --><LazyRemoteSelect :disabled="busy" v-model="trial.model" :load-options="modelLookup" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('policyPresent')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 trial.service_tier_present --><el-switch v-model="trial.service_tier_present" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.tier')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 trial.service_tier --><el-select v-model="trial.service_tier" :disabled="!trial.service_tier_present"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['auto', 'default', 'fast', 'priority', 'flex… 重复渲染 --><el-option v-for="value in ['auto', 'default', 'fast', 'priority', 'flex', 'scale', 'ultrafast']" :key="value" :value="value" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="__null__" :label="p('policyJsonNull')" /></el-select></el-form-item>
    </el-form>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="busy || !trial.user_id || !trial.account_id || !trial.model" @click="dryRun">{{ p('policyDryRun') }}</el-button>
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界；在 result 时显示 --><el-descriptions v-if="result" :column="2" border>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyMatched')">{{ result.rule_id || '—' }} / {{ result.matched_branch }}</el-descriptions-item><!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyAction')">{{ result.action }}</el-descriptions-item><!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyModels')">{{ result.outbound_model }}</el-descriptions-item><!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('outgoingTier')">{{ result.outgoing_present ? result.outgoing_tier : p('policyMissing') }}</el-descriptions-item><!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyExpected')">{{ result.expected_pricing }}</el-descriptions-item><!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyMessage')">{{ result.block_message || '—' }}</el-descriptions-item>
    </el-descriptions>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 result?.pricing 时显示 --><template v-if="result?.pricing"><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 result.pricing.error 时显示 --><el-alert v-if="result.pricing.error" :title="result.pricing.error" type="warning" :closable="false" /><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('pricingSource') }}: {{ result.pricing.source || result.pricing.status }} · × {{ result.pricing.tier_multiplier ?? '—' }} · {{ result.pricing.currency || '—' }}</p><!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="result.pricing.rates || []"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="dimension" :label="t('workspace.dimension')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit_price" :label="p('price')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit_size" :label="p('unitSize')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quantity_unit" :label="p('dimensions')" /></el-table></template>
  </section>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 ../../utils/simpleFastPolicy 的正式接口，避免在本模块复制其实现
import { fastTasks, simpleFastTask } from '../../utils/simpleFastPolicy'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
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
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ enterpriseId: { type: Number, required: true }, initialProviderId: Number, initialAccountId: Number, initialModel: String, initialTier: String })
// 经 useRouter 准备 router，供后续状态判断或输出复用；将 editor 纳入响应式状态，使界面跟随其变化更新；将 contextProvider 纳入响应式状态，使界面跟随其变化更新
const router = useRouter(), editor = ref('simple'), contextProvider = ref(props.initialProviderId || null)
// 从响应式依赖派生 simpleTask，避免维护另一份可漂移状态
const simpleTask = computed(() => simpleFastTask(rules.value, ['Service tier blocked by administrator policy', p('policyDefaultBlock'), '管理员策略已阻止此服务档位']))
// 定义函数 chooseTask，接收 task
function chooseTask(task) { if (busy.value || simpleTask.value === null) return; rules.value = []; addRule({ tier: task.tier, action: task.action }) }
// 定义函数 openPricing，接收 无显式参数
function openPricing() { router.push({ path: '/provider-configuration', query: { enterprise_id: props.enterpriseId, provider_id: contextProvider.value, ...(trial.account_id ? { account_id: trial.account_id } : {}), pricing_scope: trial.account_id ? 'account' : 'provider', target_tab: 'prices', ...(trial.model ? { model: trial.model } : {}), tier: trial.service_tier === 'fast' ? 'priority' : trial.service_tier } }) }
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体
const { t } = useI18n(), p = key => t(`payg.${key}`)
// 将 rules 纳入响应式状态，使界面跟随其变化更新；将 contracts 纳入响应式状态，使界面跟随其变化更新；将 version 纳入响应式状态，使界面跟随其变化更新；将 readError 纳入响应式状态，使界面跟随其变化…
const rules = ref([]), contracts = ref([]), version = ref(0), readError = ref(false), busy = ref(false), error = ref(''), result = ref(null)
// 固定 actions 的成员与顺序，使后续处理有明确输入范围
const actions = ['pass', 'filter', 'block', 'force_priority']
// 固定 examples 的成员与顺序，使后续处理有明确输入范围
const examples = [{ tier: 'priority', action: 'block', label: 'policyExampleBlock' }, { tier: 'priority', action: 'filter', label: 'policyExampleFilter' }, { tier: 'priority', action: 'pass', label: 'policyExamplePass' }, { tier: 'missing', action: 'force_priority', label: 'policyExampleForce' }]
// 经 createLookupLoader 准备 providerLookup，供后续状态判断或输出复用
const providerLookup = createLookupLoader('providers', () => ({ enterprise_id: props.enterpriseId }))
// 经 createLookupLoader 准备 userLookup，供后续状态判断或输出复用；经 createLookupLoader 准备 accountLookup，供后续状态判断或输出复用；经 createLookupLo…
const userLookup = createLookupLoader('users', () => ({ enterprise_id: props.enterpriseId })), accountLookup = createLookupLoader('providerAccounts', () => ({ enterprise_id: props.enterpriseId, provider_id: contextProvider.value || undefined })), lookupModels = createLookupLoader('modelCollections')
// 定义异步函数 modelLookup，接收 query
async function modelLookup(query) { const response = await lookupModels(query); return { ...response, items: response.items.map(item => ({ ...item, value: item.code })) } }
// 将 trial 纳入响应式状态，使界面跟随其变化更新
const trial = reactive({ user_id: null, account_id: null, model: null, service_tier_present: false, service_tier: 'priority' })
// 保存 epoch 的阶段状态，供 ServiceTierPolicy 后续判断与输出使用
let epoch = 0
// 定义异步函数 run，接收 action
async function run(action) { if (busy.value || !props.enterpriseId) return; const current = epoch; busy.value = true; error.value = ''; try { await action(current) } catch (failure) { if (current === epoch) error.value = errorMessage(failure, p('failed')) } finally { if (current === epoch) busy.value = false } }
// 定义函数 fill，接收 value
function fill(value) { readError.value = value.read_error === true; version.value = value.version; rules.value = value.rules; if (simpleTask.value === null) editor.value = 'advanced'; contracts.value = Object.entries(value.response_contracts || {}).map(([account_id, value]) => ({ account_id: Number(account_id), value })) }
// 定义异步函数 load，接收 无显式参数
async function load() { await run(async current => { const value = await rates.serviceTierPolicy(props.enterpriseId); if (current === epoch) fill(value) }) }
// 定义函数 addRule，接收 value = {}
function addRule(value = {}) { rules.value.push({ id: globalThis.crypto?.randomUUID?.() || `tier-${Date.now()}-${Math.random().toString(36).slice(2)}`, tier: 'priority', action: 'pass', account_type: 'all', user_ids: [], model_patterns: [], fallback_action: 'pass', block_message: p('policyDefaultBlock'), ...value }) }
// 定义函数 example，接收 value
function example(value) { addRule({ tier: value.tier, action: value.action }) }
// 定义函数 move，接收 index, offset
function move(index, offset) { const [rule] = rules.value.splice(index, 1); rules.value.splice(index + offset, 0, rule) }
// 定义函数 normalizedRules，接收 无显式参数
function normalizedRules() { return rules.value.map(rule => ({ ...rule, model_patterns: rule.model_patterns.map(value => value.trim()).filter(Boolean) })) }
// 定义函数 validate，接收 无显式参数
function validate() { if (new Set(rules.value.map(rule => rule.id)).size !== rules.value.length || rules.value.some(rule => !rule.id || !actions.includes(rule.action) || !actions.includes(rule.fallback_action) || rule.user_ids.some(id => !Number.isInteger(id) || id <= 0) || rule.model_patterns.some(value => { const pattern = value.trim(); return pattern.includes('*') && (!pattern.endsWith('*') || pattern.slice(0, -1).includes('*')) })) || contracts.value.some(row => !row.account_id) || new Set(contracts.value.map(row => row.account_id)).size !== contracts.value.length) throw new Error(p('policyInvalid')) }
// 定义异步函数 save，接收 无显式参数
async function save() { await run(async current => { validate(); const value = await rates.saveServiceTierPolicy(props.enterpriseId, { expected_version: version.value, rules: normalizedRules(), response_contracts: Object.fromEntries(contracts.value.map(row => [String(row.account_id), row.value])) }); if (current !== epoch) return; fill(value); ElMessage.success(p('policySaved')) }) }
async function dryRun() { await run(async current => { /* 重新试算失败不保留旧的价格/命中结果，以免被当作本次成功。 */ result.value = null; validate(); const stamp = JSON.stringify([rules.value, trial]); const value = await rates.dryRunServiceTierPolicy(props.enterpriseId, { ...trial, service_tier: trial.service_tier === '__null__' ? null : trial.service_tier, rules: normalizedRules() }); if (current === epoch && stamp === JSON.stringify([rules.value, trial])) result.value = value }) }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch([rules, trial, contracts], () => { result.value = null }, { deep: true, flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.enterpriseId, props.initialProviderId, props.initialAccountId, props.initialModel, props.initialTier], () => { epoch++; busy.value = false; rules.value = []; contracts.value = []; readError.value = false; result.value = null; contextProvider.value = props.initialProviderId || null; Object.assign(trial, { user_id: null, account_id: props.initialAccountId || null, model: props.initialModel || null, service_tier: props.initialTier || 'priority', service_tier_present: !!props.initialTier }); load() }, { immediate: true })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { epoch++ })
</script>
<style scoped>
/* 将下列呈现约束限定到 .task-cards，避免影响其他区域 */.task-cards{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(auto-fit,minmax(200px,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0}/* 将下列呈现约束限定到 .task-cards .el-button，避免影响其他区域 */.task-cards .el-button{/* 约束元素尺寸，使此区域遵守容器的空间分配 */height:auto;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:16px;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */white-space:normal}/* 将下列呈现约束限定到 .task-cards :deep(.el-button>span)，避免影响其他区域 */.task-cards :deep(.el-button>span){/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:8px;/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */line-height:1.5}/* 将下列呈现约束限定到 fieldset，避免影响其他区域 */fieldset{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border:1px solid var(--el-border-color);/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:16px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border-radius:6px}/* 将下列呈现约束限定到 .fields，避免影响其他区域 */.fields{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(auto-fit,minmax(210px,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px}/* 将下列呈现约束限定到 .toolbar，避免影响其他区域 */.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0}/* 将下列呈现约束限定到 .toolbar .el-select，避免影响其他区域 */.toolbar .el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:240px}/* 将下列呈现约束限定到 .el-descriptions，避免影响其他区域 */.el-descriptions{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:16px}
</style>

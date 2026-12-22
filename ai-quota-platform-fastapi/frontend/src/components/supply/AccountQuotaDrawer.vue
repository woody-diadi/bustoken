<template>
  <!-- 用 el-drawer 组织此区域的内容层级与展示边界；处理 update:model-value 事件 --><el-drawer :model-value="!!account" :title="account?.account_label" size="min(820px, 96vw)" destroy-on-close @update:model-value="$emit('close')">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div v-loading="loading" class="quota-drawer">
      <!-- Only opening a selected account loads upstream detail and platform statistics. -->
      <div class="quota-drawer__heading"><!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('supply.query.upstreamQuota') }}</h3><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('supply.query.upstreamHelp') }}</p></div><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canRefresh && data?.quota_source?.enabled 时显示；处理 click 事件 --><el-button v-if="canRefresh && data?.quota_source?.enabled" :loading="refreshing" :icon="Refresh" @click="refresh">{{ t('supply.actions.queryQuota') }}</el-button></div>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 quotaError 时显示 --><el-alert v-if="quotaError" :title="quotaError" type="error" :closable="false" />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 data 时显示 --><template v-if="data">
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="quota-drawer__meta">{{ t('supply.fields.quotaSource') }} · {{ data.quota_source?.name || t('supply.query.unbound') }}</p>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 data.poll_state?.last_error_code 时显示 --><el-alert v-if="data.poll_state?.last_error_code" :title="t('supply.query.lastQueryFailed', { code: data.poll_state.last_error_code })" type="warning" :closable="false" />
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !data.quota_source?.enabled 时显示 --><el-alert v-else-if="!data.quota_source?.enabled" :title="t('supply.query.notEnabled')" type="info" :closable="false" />
        <!-- 用 section 组织此区域的内容层级与展示边界；按 window in windows 重复渲染 --><section v-for="window in windows" :key="window.key" class="quota-drawer__window">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-drawer__window-title"><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('supply.options.windowType.' + window.window_type) }}<!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 window.window_type === 'balance' 时显示 --><template v-if="window.window_type === 'balance'"> · {{ window.native_resource_code }}</template></strong><!-- 用 small 组织此区域的内容层级与展示边界；在 window.observed_at 时显示 --><small v-if="window.observed_at">{{ t('supply.fe03.observedAt') }} <!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="window.observed_at" /></small></div>
          <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；按 field in window.fields 重复渲染 --><template v-for="field in window.fields" :key="field.field"><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ field.label === field.field ? fieldLabel(field.field) : field.label }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ reportedText(field.value, t('supply.query.unreported')) }}<!-- 用 span 组织此区域的内容层级与展示边界；在 field.value != null && field.unit 时显示 --><span v-if="field.value != null && field.unit"> {{ field.unit }}</span></dd></template></dl>
          <!-- 用 p 组织此区域的内容层级与展示边界；在 !window.fields.length 时显示 --><p v-if="!window.fields.length" class="quota-drawer__meta">{{ t('supply.query.unreported') }}</p>
        </section>
        <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !windows.length 时显示 --><el-empty v-if="!windows.length" :description="t('supply.query.unreported')" :image-size="60" />
        <!-- 用 el-collapse 组织此区域的内容层级与展示边界 --><el-collapse><!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="t('supply.query.rawFields')" name="raw"><!-- 用 pre 组织此区域的内容层级与展示边界 --><pre class="quota-drawer__raw">{{ JSON.stringify(windows.map(window => ({ window: window.key, fields: Object.fromEntries(window.fields.map(field => [field.field, field.value ?? null])) })), null, 2) }}</pre></el-collapse-item></el-collapse>
      </template>
      <!-- Configuration and all four capacity observations share this account detail drawer. -->
      <SubscriptionCapacityPanel v-if="data" :detail="data" :enterprise-id="enterpriseId" :can-manage="canRefresh" @saved="capacitySaved" />
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-drawer__heading"><!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('supply.query.platformUsage') }}</h3><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('supply.query.platformHelp') }}</p></div></div>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 usageError 时显示 --><el-alert v-if="usageError" :title="usageError" type="error" :closable="false" />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 usage 时显示 --><template v-if="usage">
        <!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 period --><el-radio-group v-model="period"><!-- 用 el-radio-button 组织此区域的内容层级与展示边界；按 key in ['five_hour', 'today', 'weekly'] 重复渲染 --><el-radio-button v-for="key in ['five_hour', 'today', 'weekly']" :key="key" :value="key">{{ t('supply.query.periods.' + key) }}</el-radio-button></el-radio-group>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="quota-drawer__meta"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="summary?.start_at" /> — <!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="summary?.end_at" /> · {{ usage.timezone }}</p>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-drawer__stats">
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.query.requests') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ summary?.request_count ?? '—' }}</strong></section>
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section><!-- 用 span 组织此区域的内容层级与展示边界 --><span>Token</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ summary?.total_tokens ?? '—' }}</strong></section>
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.query.nativeAmount') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界；按 amount in summary?.amounts || [] 重复渲染 --><strong v-for="amount in summary?.amounts || []" :key="amount.currency">{{ amount.amount }} {{ amount.currency }}</strong><!-- 用 strong 组织此区域的内容层级与展示边界；在 !summary?.amounts?.length 时显示 --><strong v-if="!summary?.amounts?.length">—</strong></section>
        </div>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 summary?.incomplete 时显示 --><el-alert v-if="summary?.incomplete" :title="t('supply.query.incomplete')" type="info" :closable="false" />
      </template>
    </div>
  </el-drawer>
</template>

<script setup>
// Request generations prevent a previous account's slow response appearing in the next drawer.
import { computed, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Refresh } from '@element-plus/icons-vue'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../utils/quotaFields.js 的正式接口，避免在本模块复制其实现
import { reportedQuotaFields, reportedText } from '../../utils/quotaFields.js'
// 复用 ../common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../common/DateTimeText.vue'
// Capacity stays a small account-scoped panel rather than introducing another configuration route.
import SubscriptionCapacityPanel from './SubscriptionCapacityPanel.vue'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ account: Object, enterpriseId: Number, canRefresh: Boolean })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['close', 'changed'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 data 纳入响应式状态，使界面跟随其变化更新
const data = ref(null)
// 将 usage 纳入响应式状态，使界面跟随其变化更新
const usage = ref(null)
// 将 period 纳入响应式状态，使界面跟随其变化更新
const period = ref('five_hour')
// 将 loading 纳入响应式状态，使界面跟随其变化更新
const loading = ref(false)
// 将 refreshing 纳入响应式状态，使界面跟随其变化更新
const refreshing = ref(false)
// 将 quotaError 纳入响应式状态，使界面跟随其变化更新
const quotaError = ref('')
// 将 usageError 纳入响应式状态，使界面跟随其变化更新
const usageError = ref('')
// 保存 generation 的阶段状态，供 AccountQuotaDrawer 后续判断与输出使用
let generation = 0
// 从响应式依赖派生 summary，避免维护另一份可漂移状态
const summary = computed(() => usage.value?.items.find(item => item.period === period.value))
// 定义函数 capacitySaved，接收 result
function capacitySaved(result) {
  // Preserve quota observations while refreshing the saved account version and capacity history.
  data.value = { ...data.value, ...result }
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('changed')
}
// 从响应式依赖派生 windows，避免维护另一份可漂移状态
const windows = computed(() => {
  // Missing configured resources are visible as unreported, without borrowing an older window.
  const byKey = new Map()
  // 逐项处理 data、value、windows，限定本轮处理的输入范围
  for (const window of data.value?.windows || []) {
    // 保存 key 的阶段状态，供 AccountQuotaDrawer 后续判断与输出使用
    const key = window.window_type + ':' + (window.native_resource_code || window.window_type)
    // 通过 byKey.set 完成 AccountQuotaDrawer 此阶段的边界操作
    byKey.set(key, { ...window, key, fields: reportedQuotaFields(window) })
  }
  // 逐项处理 Object、entries、data、value、quota_source，限定本轮处理的输入范围
  for (const [target, option] of Object.entries(data.value?.quota_source?.response_mapping || {})) {
    // 经 target.split 准备 [identity, field]，供后续状态判断或输出复用
    const [identity, field] = target.split('.')
    // 经 identity.split 准备 [kind, code]，供后续状态判断或输出复用
    const [kind, code] = identity.split(':')
    // 保存 key 的阶段状态，供 AccountQuotaDrawer 后续判断与输出使用
    const key = kind + ':' + (code || kind)
    // 根据 byKey、has、key 区分处理路径，只推进当前适用的逻辑
    if (!byKey.has(key)) byKey.set(key, { key, window_type: kind, native_resource_code: code || kind, fields: [] })
    // 经 byKey.get 准备 window，供后续状态判断或输出复用
    const window = byKey.get(key)
    // 根据 window、fields、some、item、field 区分处理路径，只推进当前适用的逻辑
    if (!window.fields.some(item => item.field === field)) window.fields.push({ field, label: option?.label || field, value: null, unit: option?.unit || '' })
  }
  // 固定 order 的成员与顺序，使后续处理有明确输入范围
  const order = ['five_hour', 'weekly', 'monthly', 'balance']
  // 将 byKey、values、sort、left、right 交还调用方，结束本次处理路径
  return [...byKey.values()].sort((left, right) => order.indexOf(left.window_type) - order.indexOf(right.window_type))
})
// 定义函数 fieldLabel，接收 field
function fieldLabel(field) {
  // Standard fields translate; custom field IDs retain their enterprise label.
  return ['percent', 'utilization', 'status', 'available', 'reset_at', 'window_start', 'request_count', 'limit_value', 'used_value', 'remaining_value', 'unit', 'granted_value', 'topped_up_value'].includes(field)
    ? t('supply.query.fields.' + field) : field
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.account?.id, props.enterpriseId], async () => {
  // 保存 run 的阶段状态，供 AccountQuotaDrawer 后续判断与输出使用
  const run = ++generation
  // 同步 data.value 的阶段状态，使后续读取反映本次处理结果
  data.value = null; usage.value = null; quotaError.value = ''; usageError.value = ''; period.value = 'five_hour'
  // 根据 props、account 区分处理路径，只推进当前适用的逻辑
  if (!props.account) return
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 固定 params 的成员与顺序，使后续处理有明确输入范围
  const params = { enterprise_id: props.account.enterprise_id || props.enterpriseId }
  // 经 Promise.allSettled 准备 results，供后续状态判断或输出复用
  const results = await Promise.allSettled([supply.accountQuota(props.account.id, params), supply.accountUsage(props.account.id, params)])
  // 根据 run、generation 区分处理路径，只推进当前适用的逻辑
  if (run !== generation) return
  // 根据 results、status 区分处理路径，只推进当前适用的逻辑
  if (results[0].status === 'fulfilled') data.value = results[0].value
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else quotaError.value = errorMessage(results[0].reason, t('common.requestFailed'))
  // 根据 results、status 区分处理路径，只推进当前适用的逻辑
  if (results[1].status === 'fulfilled') usage.value = results[1].value
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else usageError.value = errorMessage(results[1].reason, t('common.requestFailed'))
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = false
}, { immediate: true })
// 定义异步函数 refresh，接收 无显式参数
async function refresh() {
  // Keep the last observed values on network failure and display the real refresh error.
  const account = props.account
  // 保存 run 的阶段状态，供 AccountQuotaDrawer 后续判断与输出使用
  const run = generation
  // 同步 refreshing.value 的阶段状态，使后续读取反映本次处理结果
  refreshing.value = true; quotaError.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 supply.refreshQuota 完成 AccountQuotaDrawer 此阶段的边界操作
    await supply.refreshQuota(account.id, {}, { enterprise_id: account.enterprise_id || props.enterpriseId })
    // 经 supply.accountQuota 准备 next，供后续状态判断或输出复用
    const next = await supply.accountQuota(account.id, { enterprise_id: account.enterprise_id || props.enterpriseId })
    // 根据 run、generation 区分处理路径，只推进当前适用的逻辑
    if (run === generation) data.value = next
    // 通过已声明的事件通知父组件，由父级协调后续状态变更
    emit('changed')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (run === generation) quotaError.value = errorMessage(failure, t('common.requestFailed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { refreshing.value = false }
}
</script>

<style scoped>
/* Preserve the account table behind a responsive right-side detail panel. */
.quota-drawer { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 200px; }
/* 将下列呈现约束限定到 .quota-drawer__heading，避免影响其他区域 */
.quota-drawer__heading { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 4px 0 16px; }
/* 将下列呈现约束限定到 .quota-drawer__heading h3，避免影响其他区域 */
.quota-drawer__heading h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 17px; }
/* 将下列呈现约束限定到 .quota-drawer__heading p, .quota-drawer__meta，避免影响其他区域 */
.quota-drawer__heading p, .quota-drawer__meta { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.7; }
/* 将下列呈现约束限定到 .quota-drawer__window，避免影响其他区域 */
.quota-drawer__window { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 14px 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 18px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 12px; }
/* 将下列呈现约束限定到 .quota-drawer__window-title，避免影响其他区域 */
.quota-drawer__window-title { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; }
/* 将下列呈现约束限定到 .quota-drawer__window-title small，避免影响其他区域 */
.quota-drawer__window-title small { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); }
/* 将下列呈现约束限定到 .quota-drawer__window dl，避免影响其他区域 */
.quota-drawer__window dl { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(120px, 1fr) 2fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 0; }
/* 将下列呈现约束限定到 .quota-drawer__window dt，避免影响其他区域 */
.quota-drawer__window dt { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .quota-drawer__window dd，避免影响其他区域 */
.quota-drawer__window dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-variant-numeric: tabular-nums; }
/* 将下列呈现约束限定到 .quota-drawer__raw，避免影响其他区域 */
.quota-drawer__raw { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: pre-wrap; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .quota-drawer__stats，避免影响其他区域 */
.quota-drawer__stats { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(3, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 16px 0; }
/* 将下列呈现约束限定到 .quota-drawer__stats section，避免影响其他区域 */
.quota-drawer__stats section { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-content: start; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg-soft); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 10px; }
/* 将下列呈现约束限定到 .quota-drawer__stats span，避免影响其他区域 */
.quota-drawer__stats span { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .quota-drawer__stats strong，避免影响其他区域 */
.quota-drawer__stats strong { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 19px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 550px) { /* 将下列呈现约束限定到 .quota-drawer__stats，避免影响其他区域 */ .quota-drawer__stats { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } }
</style>

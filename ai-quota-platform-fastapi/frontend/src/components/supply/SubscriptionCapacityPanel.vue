<template>
  <!-- Capacity settings and observations remain beside the selected account's raw quota. -->
  <section class="capacity-panel" v-if="detail.account.subscription_product_id || cycles.length">
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('supply.capacity.title') }}</h3>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="capacity-panel__help">{{ t('supply.capacity.help') }}</p>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 failure 时显示 --><el-alert v-if="failure" :title="failure" type="error" :closable="false" />
    <!-- 集中管理此组输入的校验与提交边界；在 canManage 时显示；处理 submit 事件 --><el-form v-if="canManage" label-position="top" @submit.prevent="save">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 enabled --><el-switch v-model="enabled" :active-text="t('supply.capacity.enabled')" :disabled="saving" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 enabled 时显示 --><el-form-item v-if="enabled" :label="t('supply.capacity.resource')">
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 resource --><el-select v-model="resource" :placeholder="t('supply.capacity.chooseResource')" :disabled="saving">
          <!-- 向所属选择控件声明一个可选值及其展示内容；按 window in resources 重复渲染 --><el-option v-for="window in resources" :key="window.key" :value="window.key" :label="resourceLabel(window)" />
        </el-select>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="capacity-panel__help">{{ t('supply.capacity.resourceHelp') }}</span>
      </el-form-item>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button type="primary" native-type="submit" :loading="saving" :disabled="enabled && !resource">{{ t('common.save') }}</el-button>
    </el-form>
    <!-- Each row states its actual observation percentage; skipped boundaries never get fabricated values. -->
    <el-empty v-if="!cycles.length" :description="t('supply.capacity.waitingBaseline')" :image-size="50" />
    <!-- 用 section 组织此区域的内容层级与展示边界；按 (cycle, index) in cycles 重复渲染 --><section v-for="(cycle, index) in cycles" :key="cycle.id" class="capacity-panel__cycle">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="capacity-panel__heading"><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ resourceLabel(cycle) }}</strong><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag size="small" :type="index ? 'info' : 'primary'">{{ t('supply.capacity.cycleStatus.' + cycle.status) }}</el-tag></div>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="capacity-panel__help">{{ t('supply.capacity.baseline') }} <!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="cycle.baseline_observed_at" /> · {{ cycle.baseline_remaining }} / {{ cycle.total_native }} {{ cycle.unit }}</p>
      <!-- 用 p 组织此区域的内容层级与展示边界；在 Number(cycle.baseline_remaining) < Number(cycle… 时显示 --><p v-if="Number(cycle.baseline_remaining) < Number(cycle.total_native)" class="capacity-panel__help">{{ t('supply.capacity.partialBaseline') }}</p>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="capacity-panel__bands">
        <!-- 用 article 组织此区域的内容层级与展示边界；按 band in [25, 50, 75, 100] 重复渲染 --><article v-for="band in [25, 50, 75, 100]" :key="band">
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ band }}%</strong>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 estimate(cycle, band) 时显示 --><template v-if="estimate(cycle, band)">
            <!-- 用 span 组织此区域的内容层级与展示边界；在 estimate(cycle, band).status === 'ready' 时显示 --><span v-if="estimate(cycle, band).status === 'ready'" class="capacity-panel__amount">{{ formatAmount(estimate(cycle, band).estimated_total_quota_eq) }} QUOTA-EQ</span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ t('supply.capacity.resultStatus.' + estimate(cycle, band).status) }}</span>
            <!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ t('supply.capacity.observedPercent', { percent: formatAmount(Number(estimate(cycle, band).consumed_fraction) * 100) }) }}</small>
            <!-- 用 small 组织此区域的内容层级与展示边界 --><small><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="estimate(cycle, band).observed_at" /></small>
            <!-- 用 small 组织此区域的内容层级与展示边界；在 estimate(cycle, band).status === 'ready' 时显示 --><small v-if="estimate(cycle, band).status === 'ready'">{{ t('supply.capacity.sample', { quota: formatAmount(estimate(cycle, band).sample_quota_eq), native: estimate(cycle, band).sample_native, unit: cycle.unit }) }}</small>
          </template>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ t(cycle.highest_band >= band ? 'supply.capacity.skipped' : 'supply.capacity.notReached') }}</span>
        </article>
      </div>
    </section>
  </section>
</template>

<script setup>
// The parent owns fetched detail; successful saves update its account version and estimation history together.
import { computed, ref, watch } from 'vue'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../common/DateTimeText.vue'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ detail: { type: Object, required: true }, enterpriseId: Number, canManage: Boolean })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['saved'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 enabled 纳入响应式状态，使界面跟随其变化更新；将 resource 纳入响应式状态，使界面跟随其变化更新；将 saving 纳入响应式状态，使界面跟随其变化更新；将 failure 纳入响应式状态，使界面跟随其变化更新
const enabled = ref(false), resource = ref(''), saving = ref(false), failure = ref('')
// 从响应式依赖派生 cycles，避免维护另一份可漂移状态
const cycles = computed(() => props.detail.capacity?.cycles || [])
// 从响应式依赖派生 resources，避免维护另一份可漂移状态
const resources = computed(() => (props.detail.windows || [])
  // A short five-hour limit or a utilization-only payload cannot stand in for a package total.
  .filter(window => ['weekly', 'monthly', 'balance'].includes(window.window_type) && window.limit_value != null && window.remaining_value != null && window.unit)
  .map(window => ({ ...window, key: `${window.window_type}:${window.native_resource_code}` })))
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.detail, detail => {
  // Reload account-scoped state whenever the drawer changes accounts or obtains a new version.
  const config = detail.capacity?.config || {}
  // 同步 enabled.value 的阶段状态，使后续读取反映本次处理结果
  enabled.value = !!config.enabled
  // 同步 resource.value 的阶段状态，使后续读取反映本次处理结果
  resource.value = config.window_type ? `${config.window_type}:${config.native_resource_code}` : ''
  // 同步 failure.value 的阶段状态，使后续读取反映本次处理结果
  failure.value = ''
}, { immediate: true })
// 定义函数 resourceLabel，接收 window
function resourceLabel(window) {
  // The resource code and unit distinguish simultaneous package quotas on one account.
  return `${t('supply.options.windowType.' + window.window_type)} · ${window.native_resource_code} · ${window.unit || ''}`
}
// 定义函数 estimate，接收 cycle, band
function estimate(cycle, band) {
  // Missing results are displayed as skipped or not reached, never extrapolated in the browser.
  return cycle.estimates.find(row => row.threshold_percent === band)
}
// 定义函数 formatAmount，接收 value
function formatAmount(value) {
  // Formatting is presentational; persisted decimal results remain the source of truth.
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: 4 })
}
// 定义异步函数 save，接收 无显式参数
async function save() {
  // Ignore duplicate submits and incomplete selections before issuing a version-guarded write.
  if (saving.value || !props.canManage || (enabled.value && !resource.value)) return
  // Capture the account ID so a late response cannot overwrite a newly opened account.
  const accountId = props.detail.account.id
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true; failure.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 resource.value.indexOf 准备 separator，供后续状态判断或输出复用
    const separator = resource.value.indexOf(':')
    // 固定 body 的成员与顺序，使后续处理有明确输入范围
    const body = {
      enabled: enabled.value, version: props.detail.account.version,
      window_type: enabled.value ? resource.value.slice(0, separator) : null,
      native_resource_code: enabled.value ? resource.value.slice(separator + 1) : null
    }
    // 经 supply.configureCapacity 准备 result，供后续状态判断或输出复用
    const result = await supply.configureCapacity(accountId, body, { enterprise_id: props.detail.account.enterprise_id || props.enterpriseId })
    // 根据 accountId、props、detail、account、id 区分处理路径，只推进当前适用的逻辑
    if (accountId === props.detail.account.id) emit('saved', result)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据 accountId、props、detail、account、id 区分处理路径，只推进当前适用的逻辑
    if (accountId === props.detail.account.id) failure.value = errorMessage(error, t('common.requestFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { saving.value = false }
}
</script>

<style scoped>
/* Four stages collapse into a vertical list on narrow account drawers. */
.capacity-panel { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 24px 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-top: 1px solid var(--app-border-color); /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding-top: 18px; }
/* 将下列呈现约束限定到 .capacity-panel__help，避免影响其他区域 */
.capacity-panel__help { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.7; }
/* 将下列呈现约束限定到 .capacity-panel__cycle，避免影响其他区域 */
.capacity-panel__cycle { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
/* 将下列呈现约束限定到 .capacity-panel__heading，避免影响其他区域 */
.capacity-panel__heading { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; }
/* 将下列呈现约束限定到 .capacity-panel__bands，避免影响其他区域 */
.capacity-panel__bands { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; }
/* 将下列呈现约束限定到 .capacity-panel__bands article，避免影响其他区域 */
.capacity-panel__bands article { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 14px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg-soft); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 10px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 .capacity-panel__bands small，避免影响其他区域 */
.capacity-panel__bands small { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); }
/* 将下列呈现约束限定到 .capacity-panel__amount，避免影响其他区域 */
.capacity-panel__amount { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-variant-numeric: tabular-nums; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 550px) { /* 将下列呈现约束限定到 .capacity-panel__bands，避免影响其他区域 */ .capacity-panel__bands { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } }
</style>

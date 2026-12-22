<template>
  <!-- One keyboard-accessible quota region opens the same drawer as pointer clicks. -->
  <button class="account-quota-meters" type="button" :aria-label="t('supply.query.viewQuota')" @click="$emit('inspect')">
    <!-- 用 span 组织此区域的内容层级与展示边界；在 account?.availability_mode === 'unlimited' 时显示 --><span v-if="account?.availability_mode === 'unlimited'" class="account-quota-meters__empty">{{ t('supply.options.availabilityMode.unlimited') }}</span>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 balanceMode 时显示 --><template v-else-if="balanceMode">
      <!-- 用 span 组织此区域的内容层级与展示边界；按 window in balanceWindows 重复渲染 --><span v-for="window in balanceWindows" :key="window.native_resource_code" class="account-quota-meters__balance">{{ balanceText(window) }}</span>
      <!-- 用 span 组织此区域的内容层级与展示边界；在 !balanceWindows.length 时显示 --><span v-if="!balanceWindows.length" class="account-quota-meters__empty">{{ t('supply.query.unreported') }}</span>
    </template>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 用 span 组织此区域的内容层级与展示边界；按 meter in meters 重复渲染 --><span v-for="meter in meters" :key="meter.key" class="account-quota-meters__row">
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-quota-meters__label">{{ meter.label }}</span>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-quota-meters__track"><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-quota-meters__fill" :class="'is-' + meter.tone" :style="{ width: meter.width + '%' }" /></span>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-quota-meters__pct">{{ meter.percent }}</span>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-quota-meters__reset">{{ meter.reset }}</span>
      </span>
      <!-- 用 span 组织此区域的内容层级与展示边界；在 !meters.length 时显示 --><span v-if="!meters.length" class="account-quota-meters__empty">{{ t('supply.query.unreported') }}</span>
    </template>
  </button>
</template>

<script setup>
// List rows show upstream quota only; local requests/tokens/money are loaded in the drawer.
import { computed } from 'vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/quotaPreview.js 的正式接口，避免在本模块复制其实现
import { formatResetCountdown, meterTone, selectPreviewWindows, utilizationPercent } from '../../utils/quotaPreview.js'
// 复用 ../../utils/quotaFields.js 的正式接口，避免在本模块复制其实现
import { reportedQuotaFields, reportedText } from '../../utils/quotaFields.js'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ account: { type: Object, required: true } })
// 通过 defineEmits 完成 AccountQuotaMeters 此阶段的边界操作
defineEmits(['inspect'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 从响应式依赖派生 balanceMode，避免维护另一份可漂移状态
const balanceMode = computed(() => props.account.availability_mode === 'prepaid_balance')
// 从响应式依赖派生 balanceWindows，避免维护另一份可漂移状态
const balanceWindows = computed(() => (props.account.quota_windows || []).filter(window => window.window_type === 'balance'))
// 定义函数 balanceText，接收 window
function balanceText(window) {
  // Preserve upstream decimal precision and zero; currency is a label, never a conversion.
  const field = reportedQuotaFields(window).find(item => item.field === 'remaining_value')
  // 根据 field、value 区分处理路径，只推进当前适用的逻辑
  if (field?.value == null) return t('supply.query.unreported')
  // 保存 unit 的阶段状态，供 AccountQuotaMeters 后续判断与输出使用
  const unit = field.unit || window.unit || window.native_resource_code || ''
  // 将 reportedText、field、value、unit、filter 交还调用方，结束本次处理路径
  return [reportedText(field.value), unit].filter(Boolean).join(' ')
}
// 从响应式依赖派生 meters，避免维护另一份可漂移状态
const meters = computed(() => selectPreviewWindows(props.account).map(window => {
  // Percent is directly mapped; a missing percentage never falls back to used/limit arithmetic.
  const value = utilizationPercent(window)
  // 将 key、window、window_type、native_resource_code、label 交还调用方，结束本次处理路径
  return {
    key: window.window_type + ':' + window.native_resource_code,
    label: t('supply.options.windowShort.' + window.window_type),
    tone: meterTone({ percent: value, status: window.status }),
    percent: value == null ? '—' : String(value) + '%',
    width: value == null ? 0 : Math.max(0, Math.min(100, value)),
    reset: window.reset_at ? formatResetCountdown(window.reset_at) || t('supply.query.awaitingUpdate') : '—'
  }
}))
</script>

<style scoped>
/* Compact quota tracks retain the existing account-row density for large account sets. */
.account-quota-meters { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 260px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 380px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 4px 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ text-align: left; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: transparent; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: inherit; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font: inherit; /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; }
/* 将下列呈现约束限定到 .account-quota-meters:focus-visible，避免影响其他区域 */
.account-quota-meters:focus-visible { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ outline: 2px solid var(--el-color-primary); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ outline-offset: 4px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 4px; }
/* 将下列呈现约束限定到 .account-quota-meters__row，避免影响其他区域 */
.account-quota-meters__row { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 30px 88px 54px auto; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .account-quota-meters__label，避免影响其他区域 */
.account-quota-meters__label { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 2px 3px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 4px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg-alt); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ text-align: center; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 11px; }
/* 将下列呈现约束限定到 .account-quota-meters__track，避免影响其他区域 */
.account-quota-meters__track { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 6px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 8px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow: hidden; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-border-color); }
/* 将下列呈现约束限定到 .account-quota-meters__fill，避免影响其他区域 */
.account-quota-meters__fill { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 100%; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: #0ca30c; }
/* 将下列呈现约束限定到 .account-quota-meters__fill.is-warn，避免影响其他区域 */
.account-quota-meters__fill.is-warn { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: #fab219; }
/* 将下列呈现约束限定到 .account-quota-meters__fill.is-crit，避免影响其他区域 */
.account-quota-meters__fill.is-crit { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: #d03b3b; }
/* 将下列呈现约束限定到 .account-quota-meters__fill.is-unknown，避免影响其他区域 */
.account-quota-meters__fill.is-unknown { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-text-disabled); }
/* 将下列呈现约束限定到 .account-quota-meters__pct, .account-quota-meters__reset，避免影响其他区域 */
.account-quota-meters__pct, .account-quota-meters__reset { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: nowrap; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-variant-numeric: tabular-nums; }
/* 将下列呈现约束限定到 .account-quota-meters__balance，避免影响其他区域 */
.account-quota-meters__balance { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-variant-numeric: tabular-nums; }
/* 将下列呈现约束限定到 .account-quota-meters__empty，避免影响其他区域 */
.account-quota-meters__empty { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; }
</style>

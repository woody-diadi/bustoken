<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section><!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ p('auditTitle') }}</h3><!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('clientTier')">{{ clientLabel }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyAction')">{{ policy.action || p('tierUnknown') }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('policyMatched')">{{ policy.rule_id || '—' }} / {{ policy.matched_branch || '—' }} · v{{ policy.policy_version ?? '—' }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('outgoingTier')">{{ policy.outgoing_present === false ? p('policyMissing') : policy.outgoing_tier || p('tierUnknown') }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('responseTier')">{{ display(audit.response_observation) }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('billingTier')">{{ audit.billing_tier || p('tierUnknown') }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('pricingSource')">{{ display(audit.price_source || audit.pricing_source || audit.tier_price_source) }}</el-descriptions-item>
    <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('tierReason')">{{ audit.reason || p('tierUnknown') }} · {{ audit.response_contract || '—' }}</el-descriptions-item>
  </el-descriptions></section>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ value: { type: Object, default: () => ({}) } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体
const { t } = useI18n(), p = key => t(`payg.${key}`)
// 从响应式依赖派生 audit，避免维护另一份可漂移状态
const audit = computed(() => props.value?.service_tier_audit || props.value?.evidence_snapshot?.service_tier || props.value?.service_tier || {})
// 从响应式依赖派生 policy，避免维护另一份可漂移状态
const policy = computed(() => audit.value.policy || props.value?.service_tier_policy || props.value?.pricing_snapshot?.service_tier_policy || {})
// 从响应式依赖派生 client，避免维护另一份可漂移状态
const client = computed(() => audit.value.client || props.value?.client_service_tier || props.value?.estimate_snapshot?.client_service_tier)
// 从响应式依赖派生 clientLabel，避免维护另一份可漂移状态
const clientLabel = computed(() => !client.value ? p('tierUnknown') : client.value.present === false ? p('policyMissing') : JSON.stringify(client.value.raw))
// 为 display 固定可复用的处理边界，调用时再执行函数体
const display = value => value == null ? p('tierUnknown') : typeof value === 'object' ? JSON.stringify(value) : String(value)
</script>

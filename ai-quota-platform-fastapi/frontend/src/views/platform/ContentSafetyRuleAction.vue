<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <span v-if="finding.action"> · {{ t('contentSafety.ruleEvidence.configuredAction') }}: {{ t(`contentSafety.actions.${finding.action}`) }}</span>
  <!-- 用 span 组织此区域的内容层级与展示边界 --><span> · {{ t('contentSafety.ruleEvidence.effectiveAction') }}: {{ finding.effective_action ? t(`contentSafety.actions.${finding.effective_action}`) : t('contentSafety.ruleEvidence.unknownVersion') }}</span>
  <!-- 用 span 组织此区域的内容层级与展示边界 --><span> · {{ t('contentSafety.ruleEvidence.actionSource') }}: {{ t(`contentSafety.actionSources.${finding.action_source || 'unknown'}`) }}</span>
  <!-- 用 span 组织此区域的内容层级与展示边界；在 finding.policy_default_action 时显示 --><span v-if="finding.policy_default_action"> · {{ t('contentSafety.ruleEvidence.policyDefaultAction') }}: {{ t(`contentSafety.actions.${finding.policy_default_action}`) }}</span>
</template>

<script setup>
// 模块说明：定义当前页面的数据流、交互行为和外部边界。
import { useI18n } from 'vue-i18n'

// 通过 defineProps 完成 ContentSafetyRuleAction 此阶段的边界操作
defineProps({ finding: { type: Object, required: true } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

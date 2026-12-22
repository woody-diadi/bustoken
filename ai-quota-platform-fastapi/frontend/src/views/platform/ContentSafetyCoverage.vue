<template>
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
    <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="coverage.status === 'error' ? 'danger' : coverage.status === 'passed' ? 'success' : 'info'" size="small">
      {{ t(`contentSafety.coverage.status.${coverage.status}`) }}
    </el-tag>
    <!-- 用 div 组织此区域的内容层级与展示边界；在 coverage.failure_disposition 时显示 --><div v-if="coverage.failure_disposition">{{ t(`contentSafety.coverage.failureDisposition.${coverage.failure_disposition}`) }}</div>
    <!-- 用 div 组织此区域的内容层级与展示边界；在 coverage.reason 时显示 --><div v-if="coverage.reason">{{ t(`contentSafety.coverage.reasons.${coverage.reason}`) }}</div>
    <!-- 用 div 组织此区域的内容层级与展示边界；在 coverage.content_size 时显示 --><div v-if="coverage.content_size">{{ t('contentSafety.coverage.contentSize', coverage.content_size) }}</div>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div>{{ t('contentSafety.ruleEvidence.policyVersion') }}: {{ coverage.policy_version ?? t('contentSafety.ruleEvidence.unknownVersion') }}</div>
    <!-- 用 el-popover 组织此区域的内容层级与展示边界；在 coverage.detectors?.length 时显示 --><el-popover v-if="coverage.detectors?.length" trigger="click" :width="480">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #reference><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button link type="primary">{{ t('contentSafety.coverage.details') }}</el-button></template>
      <!-- 用 div 组织此区域的内容层级与展示边界；按 detector in coverage.detectors 重复渲染 --><div v-for="detector in coverage.detectors" :key="detector.source" class="coverage-detector">
        <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t(`contentSafety.sources.${detector.source}`) }}</strong>
        · {{ t(`contentSafety.coverage.status.${detector.status}`) }}
        <!-- 用 span 组织此区域的内容层级与展示边界；在 detector.reason 时显示 --><span v-if="detector.reason"> · {{ t(`contentSafety.coverage.reasons.${detector.reason}`) }}</span>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 ['mask', 'regex', 'cel'].includes(detector.sour… 时显示 --><div v-if="['mask', 'regex', 'cel'].includes(detector.source)">
          {{ t('contentSafety.coverage.ruleCounts', { checked: detector.rules_checked ?? 0, failed: detector.rules_failed ?? 0 }) }}
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 detector.source === 'mask' && detector.replacem… 时显示 --><div v-if="detector.source === 'mask' && detector.replacements != null">
          {{ t('contentSafety.coverage.replacements', { count: detector.replacements }) }}
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界；按 (service, index) in detector.services || [] 重复渲染 --><div v-for="(service, index) in detector.services || []" :key="index">
          <!-- 用 span 组织此区域的内容层级与展示边界；在 service.provider_id != null 时显示 --><span v-if="service.provider_id != null">{{ t('contentSafety.coverage.providerId') }} #{{ service.provider_id }} · </span>
          <!-- 用 span 组织此区域的内容层级与展示边界；在 service.provider_model_id != null 时显示 --><span v-if="service.provider_model_id != null">{{ t('contentSafety.coverage.modelId') }} #{{ service.provider_model_id }} · </span>
          {{ t(`contentSafety.coverage.status.${service.status}`) }} · {{ service.latency_ms ?? '—' }} ms
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div>{{ t('contentSafety.columns.latency') }}: {{ detector.latency_ms ?? '—' }} ms</div>
      </div>
    </el-popover>
  </div>
</template>

<script setup>
// 模块说明：定义当前页面的数据流、交互行为和外部边界。
import { useI18n } from '../../composables/useI18n'

// 通过 defineProps 完成 ContentSafetyCoverage 此阶段的边界操作
defineProps({ coverage: { type: Object, required: true } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.coverage-detector { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 12px; }
</style>

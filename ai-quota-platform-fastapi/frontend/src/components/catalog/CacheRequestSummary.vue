<template>
  <!-- 用 section 组织此区域的内容层级与展示边界；在 value 时显示 --><section v-if="value" class="cache-request-summary" data-testid="cache-request-summary">
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('usageExplorer.cache.requestTitle') }}</h3>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('usageExplorer.cache.attemptScope') }}</p>
    <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.coverage') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd data-testid="cache-coverage">{{ cacheRatio(value.coverage_ratio) ?? t('usageExplorer.cache.noRatio') }}</dd>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.attemptCounts') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ value.known_attempts }} / {{ value.unknown_attempts }} / {{ value.attempts }}</dd>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.readRatio') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ cacheRatio(value.read_ratio) ?? t('usageExplorer.cache.noRatio') }}</dd>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.knownTokens') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ value.known_attempts > 0 ? `${value.cache_read_tokens} / ${value.total_input_tokens}` : t('usageExplorer.cache.unknown') }}</dd>
    </dl>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('usageExplorer.cache.formula') }}</p>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 diagnostics?.length 时显示 --><template v-if="diagnostics?.length">
      <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ t('usageExplorer.cache.routingTitle') }}</h4>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('usageExplorer.cache.routingHint') }}</p>
      <!-- 用 ul 组织此区域的内容层级与展示边界 --><ul><!-- 用 li 组织此区域的内容层级与展示边界；按 (item, index) in diagnostics 重复渲染 --><li v-for="(item, index) in diagnostics" :key="index">{{ t('usageExplorer.cache.attemptNumber', { number: item.attempt_no }) }} · {{ routingLabel(item.reason) }}</li></ul>
      <!-- 用 details 组织此区域的内容层级与展示边界 --><details>
        <!-- 用 summary 组织此区域的内容层级与展示边界 --><summary>{{ t('cacheAnalytics.diagnosticsTitle') }}</summary>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('cacheAnalytics.diagnosticsHelp') }}</p>
        <!-- 用 dl 组织此区域的内容层级与展示边界；按 (item, index) in diagnostics 重复渲染 --><dl v-for="(item, index) in diagnostics" :key="index">
          <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.attemptNumber', { number: item.attempt_no }) }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ routingLabel(item.reason) }}</dd>
          <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.selectionMs') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.selection_ms ?? '—' }}</dd>
          <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.ttftMs') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.ttft_ms ?? '—' }}</dd>
          <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.sessionIdentity') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.session_hmac ?? '—' }}</dd>
          <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.prefixIdentity') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.prefix_hmac ?? '—' }}</dd>
          <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.accountIdentity') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ item.account_group_hmac ?? '—' }}</dd>
        </dl>
      </details>
    </template>
  </section>
</template>
<script setup>
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/cacheObservation 的正式接口，避免在本模块复制其实现
import { cacheRatio } from '../../utils/cacheObservation'
// 通过 defineProps 完成 CacheRequestSummary 此阶段的边界操作
defineProps({ value: { type: Object, default: null }, diagnostics: { type: Array, default: null } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 经 Set 准备 reasons，供后续状态判断或输出复用
const reasons = new Set(['response_continuation', 'affinity_retained', 'no_affinity_key', 'no_active_binding', 'retry_excluded_binding', 'bound_account_unavailable', 'bound_account_not_candidate', 'retry_failover'])
// 为 routingLabel 固定可复用的处理边界，调用时再执行函数体
const routingLabel = reason => t(`usageExplorer.cache.routing.${reasons.has(reason) ? reason : 'unknown'}`)
</script>
<style scoped>
/* 将下列呈现约束限定到 .cache-request-summary，避免影响其他区域 */
.cache-request-summary { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-block: 16px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 8px; }
/* 将下列呈现约束限定到 h3，避免影响其他区域 */
h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 8px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 16px; } /* 将下列呈现约束限定到 h4，避免影响其他区域 */ h4 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 8px; }
/* 将下列呈现约束限定到 p，避免影响其他区域 */
p { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
/* 将下列呈现约束限定到 dl，避免影响其他区域 */
dl { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(140px, 1fr) 2fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; }
/* 将下列呈现约束限定到 dt，避免影响其他区域 */
dt { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); } /* 将下列呈现约束限定到 dd，避免影响其他区域 */ dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 ul，避免影响其他区域 */
ul { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding-left: 20px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.8; }
</style>

<template>
  <!-- 用 section 组织此区域的内容层级与展示边界；在 value 时显示 --><section v-if="value" class="cache-observation" data-testid="cache-observation">
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('usageExplorer.cache.title') }} · {{ t(`usageExplorer.cache.${basis}Basis`) }}</h3>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('usageExplorer.cache.formula') }}</p>
    <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.readRatio') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd data-testid="cache-read-ratio">{{ cacheObservationLabel(value, t) }}</dd>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 value.status === 'known' 时显示 --><template v-if="value.status === 'known'">
        <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.readTokens') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ value.cache_read_tokens ?? '—' }}</dd>
        <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.inputTokens') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ value.total_input_tokens ?? '—' }}</dd>
      </template>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.evidence') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ reasonLabel }}</dd>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.readField') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ presence(value.cache_read_field_present) }}</dd>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.writeField') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ presence(value.cache_write_field_present) }}</dd>
      <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.writeTokens') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ value.cache_write_tokens ?? t('usageExplorer.cache.unknown') }}</dd>
    </dl>
  </section>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/cacheObservation 的正式接口，避免在本模块复制其实现
import { cacheObservationLabel } from '../../utils/cacheObservation'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ value: { type: Object, default: null }, basis: { type: String, default: 'record' } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 经 Set 准备 reasons，供后续状态判断或输出复用
const reasons = new Set(['reported', 'missing_usage', 'missing_cache_field', 'missing_input_field', 'invalid_usage', 'unsupported_protocol', 'not_exact', 'incomplete_attempt'])
// 从响应式依赖派生 reasonLabel，避免维护另一份可漂移状态
const reasonLabel = computed(() => t(`usageExplorer.cache.reasons.${reasons.has(props.value?.reason) ? props.value.reason : 'unknown'}`))
// 为 presence 固定可复用的处理边界，调用时再执行函数体
const presence = value => value === true
  ? t('cacheAnalytics.present')
  : value === false ? t('cacheAnalytics.absent') : t('cacheAnalytics.unknownField')
</script>
<style scoped>
/* 将下列呈现约束限定到 .cache-observation，避免影响其他区域 */
.cache-observation { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-block: 16px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 8px; }
/* 将下列呈现约束限定到 h3，避免影响其他区域 */
h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 8px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 16px; }
/* 将下列呈现约束限定到 p，避免影响其他区域 */
p { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
/* 将下列呈现约束限定到 dl，避免影响其他区域 */
dl { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(140px, 1fr) 2fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; }
/* 将下列呈现约束限定到 dt，避免影响其他区域 */
dt { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); } /* 将下列呈现约束限定到 dd，避免影响其他区域 */ dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
</style>

<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="cache-analytics" data-testid="cache-analytics">
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('cacheAnalytics.scopeHelp') }}</p>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="cache-filters">
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.account_id --><LazyRemoteSelect :key="`cache-account-${scope.enterprise_id}-${scope.provider_id}`" v-model="filters.account_id" :load-options="accountLookup" :placeholder="t('usageExplorer.columns.account')" />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.access_key_id --><LazyRemoteSelect :key="`cache-key-${scope.enterprise_id}`" v-model="filters.access_key_id" :load-options="keyLookup" :placeholder="t('cacheAnalytics.accessKey')" />
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.protocol --><el-select v-model="filters.protocol" clearable :placeholder="t('cacheAnalytics.protocol')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in protocols 重复渲染 --><el-option v-for="item in protocols" :key="item" :label="item" :value="item" /></el-select>
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.collection_id --><LazyRemoteSelect :key="`cache-collection-${scope.enterprise_id}`" v-model="filters.collection_id" :load-options="collectionLookup" :placeholder="t('cacheAnalytics.collection')" />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.target_pool_id --><LazyRemoteSelect :key="`cache-pool-${scope.enterprise_id}-${scope.provider_id}`" v-model="filters.target_pool_id" :load-options="poolLookup" :placeholder="t('cacheAnalytics.actualPool')" />
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.remote_model_id --><el-input v-model="filters.remote_model_id" clearable :placeholder="t('cacheAnalytics.model')" maxlength="255" />
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.status --><el-select v-model="filters.status" clearable :placeholder="t('cacheAnalytics.status')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in statuses 重复渲染 --><el-option v-for="item in statuses" :key="item" :label="t(`cacheAnalytics.statuses.${item}`)" :value="item" /></el-select>
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.observation --><el-select v-model="filters.observation" clearable :placeholder="t('cacheAnalytics.evidence')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in observations 重复渲染 --><el-option v-for="item in observations" :key="item" :label="t(`cacheAnalytics.observations.${item}`)" :value="item" /></el-select>
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.routing_reason --><el-select v-model="filters.routing_reason" clearable :placeholder="t('usageExplorer.cache.routingTitle')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in reasons 重复渲染 --><el-option v-for="item in reasons" :key="item" :label="routingLabel(item)" :value="item" /></el-select>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="loading" @click="load">{{ t('cacheAnalytics.query') }}</el-button>
    </div>
    <!-- 用 InlineError 组织此区域的内容层级与展示边界；在 error 时显示 --><InlineError v-if="error" :message="error" />
    <!-- 用 p 组织此区域的内容层级与展示边界；在 !result && !loading 时显示 --><p v-else-if="!result && !loading">{{ t('cacheAnalytics.needsQuery') }}</p>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 result 时显示 --><template v-if="result">
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('cacheAnalytics.window') }}: {{ formatDateTime(result.window.start_at) }} — {{ formatDateTime(result.window.end_at) }}</p>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="cache-summaries">
        <!-- 用 section 组织此区域的内容层级与展示边界 --><section>
          <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('cacheAnalytics.attemptTitle') }}</h3>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('usageExplorer.cache.attemptScope') }}</p>
          <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.coverage') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd data-testid="window-cache-coverage">{{ ratio(result.coverage_ratio) }}</dd>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.attemptCounts') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ result.known_attempts }} / {{ result.unknown_attempts }} / {{ result.attempts }}</dd>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.readRatio') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd data-testid="window-cache-ratio">{{ ratio(result.read_ratio) }}</dd>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('usageExplorer.cache.knownTokens') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ result.known_attempts ? `${result.cache_read_tokens} / ${result.total_input_tokens}` : t('usageExplorer.cache.unknown') }}</dd>
          </dl>
        </section>
        <!-- 用 section 组织此区域的内容层级与展示边界；在 result.request_summary 时显示 --><section v-if="result.request_summary">
          <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('cacheAnalytics.requestTitle') }}</h3>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('cacheAnalytics.requestHelp') }}</p>
          <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.requestCoverage') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ ratio(result.request_summary.coverage_ratio) }}</dd>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.requestCounts') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ result.request_summary.known_requests }} / {{ result.request_summary.unknown_requests }} / {{ result.request_summary.requests }}</dd>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.requestHitRatio') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd data-testid="window-request-hit">{{ ratio(result.request_summary.hit_ratio) }}</dd>
            <!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('cacheAnalytics.hitRequests') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ result.request_summary.hit_requests }}</dd>
          </dl>
        </section>
      </div>
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('usageExplorer.cache.routingTitle') }}</h3>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('usageExplorer.cache.routingHint') }}</p>
      <!-- 用 ul 组织此区域的内容层级与展示边界 --><ul><!-- 用 li 组织此区域的内容层级与展示边界；按 item in result.routing_reasons 重复渲染 --><li v-for="item in result.routing_reasons" :key="item.reason">{{ routingLabel(item.reason) }}: {{ item.count }}</li></ul>
    </template>
  </section>
</template>

<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
// 复用 ../../api/accounting 的正式接口，避免在本模块复制其实现
import { accounting } from '../../api/accounting'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/cacheObservation 的正式接口，避免在本模块复制其实现
import { cacheRatio } from '../../utils/cacheObservation'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../common/InlineError.vue 的正式接口，避免在本模块复制其实现
import InlineError from '../common/InlineError.vue'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ scope: { type: Object, required: true } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 filters 纳入响应式状态，使界面跟随其变化更新
const filters = reactive({ account_id: null, access_key_id: null, protocol: null, collection_id: null, target_pool_id: null, remote_model_id: '', status: null, observation: null, routing_reason: null })
// 固定 protocols 的成员与顺序，使后续处理有明确输入范围
const protocols = ['openai_chat', 'openai_responses', 'anthropic_messages']
// 固定 statuses 的成员与顺序，使后续处理有明确输入范围
const statuses = ['prepared', 'dispatching', 'succeeded', 'failed_pre_first_byte', 'failed_post_first_byte', 'partial', 'unknown_usage', 'cancelled']
// 固定 observations 的成员与顺序，使后续处理有明确输入范围
const observations = ['known', 'unknown', 'hit', 'miss']
// 固定 reasons 的成员与顺序，使后续处理有明确输入范围
const reasons = ['response_continuation', 'affinity_retained', 'no_affinity_key', 'no_active_binding', 'retry_excluded_binding', 'bound_account_unavailable', 'bound_account_not_candidate', 'retry_failover', 'unknown']
// 为 routingLabel 固定可复用的处理边界，调用时再执行函数体
const routingLabel = reason => t(`usageExplorer.cache.routing.${reasons.includes(reason) ? reason : 'unknown'}`)
// 为 ratio 固定可复用的处理边界，调用时再执行函数体
const ratio = value => cacheRatio(value) ?? t('usageExplorer.cache.noRatio')
// 经 createLookupLoader 准备 accountLookup，供后续状态判断或输出复用
const accountLookup = createLookupLoader('providerAccounts', () => ({ enterprise_id: props.scope.enterprise_id || undefined, provider_id: props.scope.provider_id || undefined }))
// 经 createLookupLoader 准备 collectionLookup，供后续状态判断或输出复用
const collectionLookup = createLookupLoader('modelCollections', () => ({ enterprise_id: props.scope.enterprise_id || undefined }))
// 经 createLookupLoader 准备 poolLookup，供后续状态判断或输出复用
const poolLookup = createLookupLoader('accountPools', () => ({ enterprise_id: props.scope.enterprise_id || undefined, provider_id: props.scope.provider_id || undefined }))
// 经 createLookupLoader 准备 keyLookup，供后续状态判断或输出复用
const keyLookup = createLookupLoader('accessKeys', () => ({ enterprise_id: props.scope.enterprise_id || undefined }))
// 将 result 纳入响应式状态，使界面跟随其变化更新；将 error 纳入响应式状态，使界面跟随其变化更新；将 loading 纳入响应式状态，使界面跟随其变化更新
const result = ref(null), error = ref(''), loading = ref(false)
// 保存 epoch 的阶段状态，供 CacheAnalyticsPanel 后续判断与输出使用；保存 controller 的阶段状态，供 CacheAnalyticsPanel 后续判断与输出使用
let epoch = 0, controller = null
// 从响应式依赖派生 query，避免维护另一份可漂移状态
const query = computed(() => Object.fromEntries(Object.entries({ ...props.scope, ...filters }).filter(([, value]) => value !== undefined && value !== null && value !== '')))
// 定义函数 invalidate，接收 无显式参数
function invalidate() { epoch++; controller?.abort(); controller = null; result.value = null; error.value = ''; loading.value = false }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(query, invalidate, { deep: true, flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.scope.enterprise_id, () => Object.assign(filters, { account_id: null, access_key_id: null, protocol: null, collection_id: null, target_pool_id: null, remote_model_id: '', status: null, observation: null, routing_reason: null }), { flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.scope.provider_id, () => { filters.account_id = null; filters.target_pool_id = null }, { flush: 'sync' })
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 根据 loading、value 区分处理路径，只推进当前适用的逻辑
  if (loading.value) return
  // 通过 invalidate 完成 CacheAnalyticsPanel 此阶段的边界操作
  invalidate()
  // 固定 params 的成员与顺序，使后续处理有明确输入范围；经 Date.parse 准备 start，供后续状态判断或输出复用；经 Date.parse 准备 end，供后续状态判断或输出复用
  const params = { ...query.value }, start = Date.parse(params.start_at), end = Date.parse(params.end_at)
  // 根据 Number、isFinite、start、end 区分处理路径，只推进当前适用的逻辑
  if (!Number.isFinite(start) || !Number.isFinite(end) || start >= end || end - start > 31 * 86400000) { error.value = t('cacheAnalytics.invalidWindow'); return }
  // 保存 revision 的阶段状态，供 CacheAnalyticsPanel 后续判断与输出使用
  const revision = epoch
  // 同步 controller 的阶段状态，使后续读取反映本次处理结果
  controller = new AbortController(); loading.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 accounting.cacheSummary 准备 value，供后续状态判断或输出复用
    const value = await accounting.cacheSummary(params, controller.signal)
    // 根据 epoch、revision 区分处理路径，只推进当前适用的逻辑
    if (epoch === revision) result.value = value
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (cause) {
    // 根据 epoch、revision 区分处理路径，只推进当前适用的逻辑
    if (epoch === revision) error.value = errorMessage(cause, t('common.loadFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { if (epoch === revision) { loading.value = false; controller = null } }
}
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(invalidate)
</script>

<style scoped>
/* 将下列呈现约束限定到 .cache-analytics，避免影响其他区域 */
.cache-analytics { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 8px 0 16px; }
/* 将下列呈现约束限定到 .cache-filters，避免影响其他区域 */
.cache-filters { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; }
/* 将下列呈现约束限定到 .cache-filters > :not(button)，避免影响其他区域 */
.cache-filters > :not(button) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 230px; }
/* 将下列呈现约束限定到 .cache-summaries，避免影响其他区域 */
.cache-summaries { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 20px; }
/* 将下列呈现约束限定到 dl，避免影响其他区域 */
dl { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(140px, 1fr) 1fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; }
/* 将下列呈现约束限定到 dt，避免影响其他区域 */
dt { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); } /* 将下列呈现约束限定到 dd，避免影响其他区域 */ dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 p，避免影响其他区域 */
p { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
/* 将下列呈现约束限定到 h3，避免影响其他区域 */
h3 { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 16px; } /* 将下列呈现约束限定到 ul，避免影响其他区域 */ ul { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.8; }
</style>

<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="price-explanation" data-testid="price-explanation">
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ p('explanationTitle') }}</h3>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('explanationHelp') }}</p>
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions border :column="2">
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('catalogSource')">{{ catalog.id ?? '—' }} · v{{ catalog.version_no ?? '—' }} · {{ catalog.currency ?? '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('pricingSource')">{{ sourceLabel }} · {{ valuation.service_tier ?? '—' }} · × {{ catalog.tier_multiplier ?? '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('contractSource')">{{ accountId ? p('accountContractSource', { account: accountId }) : p('scopeProvider') }} · × {{ valuation.upstream_billing_multiplier ?? '—' }} · v{{ valuation.pricing_rule?.version_no ?? '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('calendarSource')">{{ p('supplierCalendar') }} · v{{ calendarVersion ?? '—' }} · {{ factors.label === 'disabled' ? p('calendarDisabled') : factors.label ?? '—' }} · {{ factors.timezone ?? '—' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('conversionSource')">{{ catalog.currency ?? '—' }} → {{ catalog.quota_eq_currency ?? '—' }} · × {{ catalog.conversion_rate ?? valuation.native_to_quota_eq_rate ?? '—' }}<!-- 用 span 组织此区域的内容层级与展示边界；在 catalog.conversion_version_id != null 时显示 --><span v-if="catalog.conversion_version_id != null"> · #{{ catalog.conversion_version_id }}</span></el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="QUOTA-EQ">{{ valuation.quota_eq_amount ?? '—' }}</el-descriptions-item>
    </el-descriptions>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 catalog.tier_price_source === 'explicit_multipl… 时显示 --><el-alert v-if="catalog.tier_price_source === 'explicit_multiplier'" :title="p('explicitTierExplanation')" type="info" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accountId 时显示 --><el-alert v-if="accountId" :title="p('accountOverrideExplanation')" type="info" :closable="false" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 catalog.price_explanation 时显示 --><template v-if="catalog.price_explanation">
      <!-- 用 section 组织此区域的内容层级与展示边界；按 group in originalGroups 重复渲染 --><section v-for="group in originalGroups" :key="group.key" :data-testid="group.key">
        <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ p(group.label) }}</h4>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 group.rows.length 时显示 --><el-table v-if="group.rows.length" :data="group.rows" border>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.dimension')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('workspace.dimensions.' + row.usage_dimension) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="price_amount" :label="p('price')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="currency" :label="p('currency')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit_size" :label="p('unitSize')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="service_tier" :label="t('workspace.tier')" />
        </el-table>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p v-else>{{ p('noFrozenPrices') }}</p>
      </section>
    </template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('effectiveRatesHelp') }}</p>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="valuation.selected_rate_lines || []" border>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.dimension')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('workspace.dimensions.' + row.usage_dimension) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="native_unit_rate" :label="p('effectiveRate')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit_size" :label="p('unitSize')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quantity_unit" :label="p('quantityUnitLabel')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('calendarFactor')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ factors.multipliers?.[row.usage_dimension] ?? (factors.label === 'disabled' ? '1' : '—') }}</template></el-table-column>
    </el-table>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('calculationOrder') }}</p>
  </section>
</template>

<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ valuation: { type: Object, required: true }, accountId: { type: Number, default: null } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体
const { t } = useI18n(), p = (key, values) => t(`payg.${key}`, values)
// 从响应式依赖派生 catalog，避免维护另一份可漂移状态
const catalog = computed(() => props.valuation.catalog_snapshot || {})
// 从响应式依赖派生 originalGroups，避免维护另一份可漂移状态
const originalGroups = computed(() => [{ key: 'base-prices', label: 'frozenBasePrices', rows: catalog.value.price_explanation?.base_prices || [] }, { key: 'independent-prices', label: 'frozenIndependentPrices', rows: catalog.value.price_explanation?.independent_tier_prices || [] }, { key: 'overridden-prices', label: 'frozenOverriddenPrices', rows: catalog.value.price_explanation?.overridden_token_prices || [] }])
// 从响应式依赖派生 factors，避免维护另一份可漂移状态
const factors = computed(() => props.valuation.time_factors || {})
// 从响应式依赖派生 calendarVersion，避免维护另一份可漂移状态
const calendarVersion = computed(() => props.accountId ? props.valuation.supplier_rule_snapshot?.version_no : props.valuation.pricing_rule?.version_no)
// Unknown server sources stay visible; missing evidence is never filled from current settings.
const sourceKeys = { base: 'sourceBase', explicit_multiplier: 'sourceExplicit', independent_tier_prices: 'sourceIndependent', default_multiplier: 'sourceDefault' }
// 从响应式依赖派生 sourceLabel，避免维护另一份可漂移状态
const sourceLabel = computed(() => sourceKeys[catalog.value.tier_price_source] ? p(sourceKeys[catalog.value.tier_price_source]) : catalog.value.tier_price_source || '—')
</script>

<style scoped>
/* 将下列呈现约束限定到 .price-explanation，避免影响其他区域 */
.price-explanation { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
/* 将下列呈现约束限定到 .el-alert，避免影响其他区域 */
.el-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 12px; }
/* 将下列呈现约束限定到 p，避免影响其他区域 */
p { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
</style>

<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('workspace.prices') }}</strong></template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('workspace.pricePriority')" :description="t('workspace.priceVersionHelp')" type="info" :closable="false" />
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="disabled" class="pricing-form">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.priceScope')"><!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 form.pricing_scope；处理 change 事件 --><el-radio-group v-model="form.pricing_scope" @change="$emit('scope-change')">
        <!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="account_contract" :disabled="!form.source_account_id">{{ t('workspace.accountContract') }}</el-radio>
        <!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="provider_default">{{ t('workspace.providerDefault') }}</el-radio>
      </el-radio-group></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 form.pricing_scope === 'account_contract' 时显示 --><el-form-item v-if="form.pricing_scope === 'account_contract'" :label="t('workspace.subscription')">
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.subscription_version_id --><el-select v-model="form.subscription_version_id" clearable filterable :placeholder="t('workspace.keepSubscription')">
          <!-- 向所属选择控件声明一个可选值及其展示内容；按 version in publishedProducts 重复渲染 --><el-option v-for="version in publishedProducts" :key="version.id" :value="version.id" :label="productLabel(version)" />
        </el-select>
      </el-form-item>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p data-testid="current-pricing-summary">{{ t('payg.currentRuleSummary', { version: effectiveRule?.version_no || '—', multiplier: effectiveRule?.upstream_billing_multiplier || '—' }) }}</p>
      <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；在 !form.subscription_version_id 时显示；绑定 form.include_pricing --><el-checkbox v-if="!form.subscription_version_id" v-model="form.include_pricing">{{ t('workspace.includePrices') }}</el-checkbox>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 form.include_pricing && !form.subscription_vers… 时显示 --><template v-if="form.include_pricing && !form.subscription_version_id">
        <!-- 用 PricingRuleEditor 组织此区域的内容层级与展示边界 --><PricingRuleEditor :value="form.pricing" :account-scope="form.pricing_scope === 'account_contract'" :disabled="disabled" />
      </template>

    </el-form>
    <!-- 从供应商上下文直接打开完整计费流程，关闭后刷新外层配置状态。 -->
    <el-alert :title="t('payg.originalShared')" type="info" :closable="false" />
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="billingOpen = true">{{ t('payg.openWorkspace') }}</el-button>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 billingOpen；处理 closed 事件 --><el-dialog v-model="billingOpen" :title="t('payg.title')" width="95%" destroy-on-close @closed="$emit('pricing-changed')">
      <!-- 用 PaygBillingWorkspace 组织此区域的内容层级与展示边界；处理 published 事件 --><PaygBillingWorkspace :enterprise-id="state.provider.enterprise_id" :initial-provider-id="state.provider.id" :initial-provider-name="state.provider.name" :initial-account-id="form.pricing_scope === 'account_contract' ? form.source_account_id : null" :initial-account-name="state.accounts.find(account => account.id === form.source_account_id)?.account_label || ''" :initial-scope="form.pricing_scope" :initial-tab="initialTab" :initial-model-code="initialModelCode" :initial-tier="initialTier" :can-draft="auth.hasCapability('rate_catalog:draft')" :can-publish="auth.hasCapability('rate_catalog:publish')" @published="$emit('published', $event)" />
    </el-dialog>
  </el-card>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref, watch } from 'vue'
// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 复用 ../../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../../stores/auth'
// 复用 ../../catalog/PaygBillingWorkspace.vue 的正式接口，避免在本模块复制其实现
import PaygBillingWorkspace from '../../catalog/PaygBillingWorkspace.vue'
// 复用 ../../catalog/PricingRuleEditor.vue 的正式接口，避免在本模块复制其实现
import PricingRuleEditor from '../../catalog/PricingRuleEditor.vue'
// 复用 ../../../utils/providerWorkspace 的正式接口，避免在本模块复制其实现
import { currentRule } from '../../../utils/providerWorkspace'
// 复用会话权限控制原价草稿与发布动作，弹窗只管理本地打开状态。
const auth = useAuthStore(), billingOpen = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ form: { type: Object, required: true }, state: { type: Object, required: true }, disabled: Boolean, openBilling: Boolean, billingContextKey: String, initialTab: { type: String, default: 'supplier' }, initialModelCode: { type: String, default: '' }, initialTier: { type: String, default: 'default' } })
// 倍率作用域变更和独立计费发布分别通知父页面，保持外层状态一致。
defineEmits(['scope-change', 'pricing-changed', 'published'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.openBilling, props.billingContextKey], ([open]) => { if (open) billingOpen.value = true }, { immediate: true })
// 初始化或更新当前状态，供后续渲染和交互使用。
const effectiveRule = computed(() => currentRule(props.state, props.form.source_account_id, props.form.pricing_scope))
// 从响应式依赖派生 publishedProducts，避免维护另一份可漂移状态
const publishedProducts = computed(() => props.state.product_versions.filter(row => row.status === 'published' && props.state.products.some(product => product.id === row.product_id && product.status === 'active')))
/** Show commercial names and immutable version numbers instead of identifiers. */
function productLabel(version) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const product = props.state.products.find(row => row.id === version.product_id)
  // 结束当前分支并向调用方传递结果或错误。
  return `${product?.name || ''} · v${version.version_no} · ${version.subscription_amount} ${version.payment_currency}`
}
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.pricing-form{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:18px}/* 将下列呈现约束限定到 .units，避免影响其他区域 */.units{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(auto-fit,minmax(190px,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:18px}/* 将下列呈现约束限定到 .toolbar，避免影响其他区域 */.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:space-between;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:14px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap}/* 将下列呈现约束限定到 .model-price，避免影响其他区域 */.model-price{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:22px}/* 将下列呈现约束限定到 .el-select，避免影响其他区域 */.el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-width:230px}
</style>

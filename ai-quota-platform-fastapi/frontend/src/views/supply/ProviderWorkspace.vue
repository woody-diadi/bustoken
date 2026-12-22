<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer :title="t('workspace.title')" :subtitle="t('workspace.subtitle')" :busy="busy" :error-message="error" @retry="reload">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <el-button @click="router.push({ path: '/model-provider-center', query: { enterprise_id: enterpriseId } })">{{ t('workspace.center') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 state 时显示；处理 click 事件 --><el-button v-if="state" :disabled="blocked" @click="metadata = true">{{ t('workspace.manageMetadata') }}</el-button>
    </template>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="context">
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示；绑定 enterpriseId；处理 change 事件 --><LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" :load-options="enterpriseLookup" :placeholder="t('common.selectEnterpriseFirst')" :disabled="blocked" @change="changeEnterprise" />
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 providerId；处理 change 事件 --><LazyRemoteSelect v-model="providerId" :key="enterpriseId" :load-options="providerLookup" :selected-options="providerOptions" :disabled="!enterpriseId || blocked" :placeholder="t('workspace.chooseProvider')" @change="changeProvider" />
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；在 state 时显示；处理 change 事件 --><el-select v-if="state" :model-value="form.source_account_id" filterable :disabled="blocked || Boolean(form.retry_operation_id)" :placeholder="t('workspace.sourceAccount')" @change="changeSource">
        <!-- 向所属选择控件声明一个可选值及其展示内容；按 account in state.accounts 重复渲染 --><el-option v-for="account in state.accounts" :key="account.id" :value="account.id" :label="account.account_label" />
      </el-select>
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；在 state?.drafts.length 时显示；处理 change 事件 --><el-select v-if="state?.drafts.length" :model-value="draft?.id" filterable :disabled="blocked" :placeholder="t('workspace.openDraft')" @change="openDraft">
        <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in state.drafts 重复渲染 --><el-option v-for="item in state.drafts" :key="item.id" :value="item.id" :label="draftLabel(item)" />
      </el-select>
    </div>
    <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !state 时显示 --><el-empty v-if="!state" :description="t('workspace.chooseProvider')" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <div class="overview"><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ state.provider.name }}</strong><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('workspace.overview', { accounts: state.accounts.length, models: state.models.length }) }}</span><!-- 用 span 组织此区域的内容层级与展示边界；在 draft 时显示 --><span v-if="draft">v{{ draft.version }} · {{ t('workspace.outcomes.' + draft.status) }}</span></div>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !state.accounts.length 时显示 --><el-alert v-if="!state.accounts.length" :title="t('workspace.noAccounts')" type="warning" :closable="false"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" @click="router.push({ path: '/supply', query: { enterprise_id: enterpriseId } })">{{ t('workspace.manageAccounts') }}</el-button></el-alert>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 form.retry_operation_id 时显示 --><el-alert v-if="form.retry_operation_id" :title="t('workspace.retryHelp')" type="info" :closable="false" />
      <!-- 用 fieldset 组织此区域的内容层级与展示边界 --><fieldset :disabled="busy" class="sections">
        <!-- 用 WorkspaceDiscovery 组织此区域的内容层级与展示边界；处理 busy 事件；处理 discovered 事件 --><WorkspaceDiscovery :state="state" :form="form" :disabled="!canManage || busy || retrying" @busy="discovering = $event" @discovered="refreshDiscovered" />
        <!-- 用 WorkspaceModels 组织此区域的内容层级与展示边界；处理 metadata 事件 --><WorkspaceModels :form="form" :state="state" :disabled="!canManage || blocked || retrying" :admin="false" @metadata="metadata = true" />
        <!-- 内嵌计费发布后刷新供应商元数据，作用域切换仍保持原订阅清理行为。 -->
        <WorkspacePrices :billing-context-key="route.fullPath" :open-billing="route.query.target_tab === 'prices'" :initial-model-code="String(route.query.model || '')" :initial-tier="String(route.query.tier || 'default')" :form="form" :state="state" :disabled="!canPrice || blocked || retrying" @scope-change="clearSubscription" @pricing-changed="refreshMetadata" @published="externalPricingPublished" />
        <!-- 用 WorkspaceSync 组织此区域的内容层级与展示边界 --><WorkspaceSync :form="form" :accounts="state.accounts" :disabled="!canManage || blocked" :retry-ids="retryIds" />
      </fieldset>
      <!-- 用 WorkspaceReadiness 组织此区域的内容层级与展示边界 --><WorkspaceReadiness :state="state" :form="form" :disabled="!canManage || blocked" />
      <!-- 用 WorkspaceResult 组织此区域的内容层级与展示边界；在 preview || receipt 时显示；处理 retry 事件 --><WorkspaceResult v-if="preview || receipt" :preview="preview" :receipt="receipt" :state="state" :disabled="!canManage || blocked" @retry="retryFailed" />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 pricingChanged 时显示 --><el-alert v-if="pricingChanged" :title="t('payg.externalPricingChanged')" type="warning" :closable="false">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="blocked" @click="resolvePricingChange(true)">{{ t('payg.useLatestPricing') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="blocked" @click="resolvePricingChange(false)">{{ t('payg.retainPricingDraft') }}</el-button>
      </el-alert>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="footer">
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t(dirty ? 'workspace.unsavedLabel' : 'workspace.savedLabel') }}</span>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canManage || blocked" @click="save">{{ t('workspace.saveDraft') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canManage || blocked" :loading="busy" @click="makePreview">{{ t('workspace.preview') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!canApply || !canPublish || blocked" @click="apply">{{ t('workspace.apply') }}</el-button>
      </div>
    </template>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 metadata；处理 closed 事件 --><el-dialog v-model="metadata" :title="t('workspace.manageMetadata')" width="90%" destroy-on-close @closed="refreshMetadata">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('workspace.metadataGlobal')" :closable="false" type="info" />
      <!-- 用 QuotaEqCatalogManagement 组织此区域的内容层级与展示边界 --><QuotaEqCatalogManagement metadata-only />
    </el-dialog>
  </PageContainer>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { defineAsyncComponent, computed, onMounted, ref, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup, createLookupLoader } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../composables/useProviderWorkspace 的正式接口，避免在本模块复制其实现
import { useProviderWorkspace } from '../../composables/useProviderWorkspace'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/supply/workspace/WorkspaceDiscovery.vue 的正式接口，避免在本模块复制其实现
import WorkspaceDiscovery from '../../components/supply/workspace/WorkspaceDiscovery.vue'
// 复用 ../../components/supply/workspace/WorkspaceReadiness.vue 的正式接口，避免在本模块复制其实现
import WorkspaceReadiness from '../../components/supply/workspace/WorkspaceReadiness.vue'
// 复用 ../../components/supply/workspace/WorkspaceModels.vue 的正式接口，避免在本模块复制其实现
import WorkspaceModels from '../../components/supply/workspace/WorkspaceModels.vue'
// 复用 ../../components/supply/workspace/WorkspacePrices.vue 的正式接口，避免在本模块复制其实现
import WorkspacePrices from '../../components/supply/workspace/WorkspacePrices.vue'
// 复用 ../../components/supply/workspace/WorkspaceSync.vue 的正式接口，避免在本模块复制其实现
import WorkspaceSync from '../../components/supply/workspace/WorkspaceSync.vue'
// 复用 ../../components/supply/workspace/WorkspaceResult.vue 的正式接口，避免在本模块复制其实现
import WorkspaceResult from '../../components/supply/workspace/WorkspaceResult.vue'
// 公共元数据面板延迟加载，避免与内嵌计费工作区形成同步加载环。
const QuotaEqCatalogManagement = defineAsyncComponent(() => import('../catalog/QuotaEqCatalogManagement.vue'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore(), { t } = useI18n(), route = useRoute(), router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const workspace = useProviderWorkspace(t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const { pricingChanged, externalPricingPublished, resolvePricingChange, state, form, draft, preview, receipt, busy, error, dirty, canApply, retryIds, load, save, makePreview, apply, openDraft, changeSource, refreshMetadata, refreshDiscovered, mayDiscard, retryFailed } = workspace
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseId = ref(auth.isAdmin ? Number(route.query.enterprise_id) || auth.enterpriseId : auth.enterpriseId)
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerId = ref(Number(route.query.provider_id) || null), metadata = ref(false), discovering = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const blocked = computed(() => busy.value || discovering.value)
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerLookup = createLookupLoader('providers', () => ({ enterprise_id: enterpriseId.value }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerOptions = computed(() => state.value ? [{ value: state.value.provider.id, label: state.value.provider.name }] : [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const canManage = computed(() => auth.hasCapability('supply:manage'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canPrice = computed(() => canManage.value && auth.hasCapability('rate_catalog:draft'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const retrying = computed(() => Boolean(form.value?.retry_operation_id))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canPublish = computed(() => canManage.value && (!(form.value?.include_pricing || form.value?.subscription_version_id) || auth.hasCapability('rate_catalog:publish')))
/** Reload only a fully selected tenant/provider context. */
async function reload() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!providerId.value || !enterpriseId.value) return
  // 通过 load 完成 ProviderWorkspace 此阶段的边界操作
  await load(providerId.value, enterpriseId.value, Number(route.query.account_id) || null, route.query.pricing_scope === 'provider' ? 'provider_default' : 'account_contract')
  // 根据当前状态选择对应的界面或交互分支。
  if (route.query.model_name && form.value) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const row of form.value.models) row.selected = row.model_name === route.query.model_name
  }
}
/** Scope switches discard edits only after the user explicitly agrees. */
async function changeEnterprise() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!(await mayDiscard())) { enterpriseId.value = state.value?.provider.enterprise_id; return }
  // 同步 providerId.value 的阶段状态，使后续读取反映本次处理结果
  providerId.value = null; state.value = null; form.value = null; draft.value = null; preview.value = null; receipt.value = null
}
// 定义 changeProvider 的前端行为与交互边界。
async function changeProvider() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!(await mayDiscard())) { providerId.value = state.value?.provider.id; return }
  // 通过 reload 完成 ProviderWorkspace 此阶段的边界操作
  await reload()
}
/** A provider-default price cannot also bind a subscription product. */
function clearSubscription() { if (form.value.pricing_scope === 'provider_default') form.value.subscription_version_id = null }
/** Show saved revisions by update time, state and source account name. */
function draftLabel(item) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const name = state.value.accounts.find(row => row.id === item.payload.source_account_id)?.account_label || t('workspace.providerDefault')
  // 结束当前分支并向调用方传递结果或错误。
  return `${name} · v${item.version} · ${t('workspace.outcomes.' + item.status)} · ${item.updated_at}`
}
// 通过 onBeforeRouteLeave 完成 ProviderWorkspace 此阶段的边界操作
onBeforeRouteLeave(mayDiscard)
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [route.query.provider_id, route.query.enterprise_id, route.query.account_id, route.query.model_name, route.query.pricing_scope, route.query.target_tab, route.query.model, route.query.tier], async () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!(await mayDiscard())) return
  // 同步 providerId.value 的阶段状态，使后续读取反映本次处理结果
  providerId.value = Number(route.query.provider_id) || null
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin) enterpriseId.value = Number(route.query.enterprise_id) || enterpriseId.value
  // 通过 reload 完成 ProviderWorkspace 此阶段的边界操作
  await reload()
})
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(reload)
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.context{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:14px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:18px}/* 将下列呈现约束限定到 .context>*，避免影响其他区域 */.context>*{/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-width:220px;/* 约束元素尺寸，使此区域遵守容器的空间分配 */max-width:360px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex:1}/* 将下列呈现约束限定到 .overview，避免影响其他区域 */.overview{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:24px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:16px 0}/* 将下列呈现约束限定到 .overview span，避免影响其他区域 */.overview span{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary)}/* 将下列呈现约束限定到 .sections，避免影响其他区域 */.sections{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:20px;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border:0;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:0;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0;/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-width:0}/* 将下列呈现约束限定到 .footer，避免影响其他区域 */.footer{/* 固定此元素的定位或层叠关系，使其与所属容器协调 */position:sticky;/* 固定此元素的定位或层叠关系，使其与所属容器协调 */bottom:0;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:flex-end;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:16px;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */background:var(--el-bg-color);/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border-top:1px solid var(--el-border-color)}/* 将下列呈现约束限定到 .footer span，避免影响其他区域 */.footer span{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-right:auto;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary)}
</style>

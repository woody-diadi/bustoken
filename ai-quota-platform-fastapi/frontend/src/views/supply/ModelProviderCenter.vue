<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer :title="t('workspace.center')" :subtitle="t('workspace.centerHelp')" :busy="busy" :error-message="error" @retry="load">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" :load-options="enterpriseLookup" :placeholder="t('common.selectEnterpriseFirst')" @change="changeEnterprise" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canOpenAccounts 时显示；处理 click 事件 --><el-button v-if="canOpenAccounts" @click="router.push({ path: '/supply', query: { enterprise_id: enterpriseId } })">{{ t('workspace.manageAccounts') }}</el-button>
    </template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('simplification.readiness')" type="info" :closable="false" />
    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 tab；处理 tab-change 事件 --><el-tabs v-model="tab" @tab-change="syncTab">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('workspace.providers')" name="providers">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 keyword；处理 keyup 事件 --><el-input v-model="keyword" clearable :placeholder="t('workspace.searchProvider')" @keyup.enter="page = 1; load()" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="page = 1; load()">{{ t('common.search') }}</el-button></div>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="providers">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('workspace.provider')" min-width="180" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="provider_type" :label="t('supply.columns.type')" min-width="160" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="api_base_url" :label="t('supply.columns.apiAddress')" min-width="240" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" @click="open(row)">{{ t('workspace.configure') }}</el-button></template></el-table-column>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 page；绑定 pageSize；处理 change 事件 --><AppPagination v-model:page="page" v-model:page-size="pageSize" :total="total" @change="load" />
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('workspace.modelMetadata')" name="models" lazy><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 detailModel --><LazyRemoteSelect v-model="detailModel" :load-options="modelLookup" :placeholder="t('workspace.chooseModel')" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!detailModel" @click="detailVisible = true">{{ t('workspace.modelDetail') }}</el-button></div><!-- 用 QuotaEqCatalogManagement 组织此区域的内容层级与展示边界 --><QuotaEqCatalogManagement metadata-only /></el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；在 auth.isEnterpriseOwner && enterpriseId 时显示 --><el-tab-pane v-if="auth.isEnterpriseOwner && enterpriseId" :label="t('payg.policyTitle')" name="tier-policy" lazy><!-- 用 ServiceTierPolicy 组织此区域的内容层级与展示边界 --><ServiceTierPolicy :enterprise-id="enterpriseId" :initial-provider-id="Number(route.query.provider_id) || undefined" :initial-account-id="Number(route.query.account_id) || undefined" :initial-model="String(route.query.model || '')" :initial-tier="String(route.query.tier || '')" /></el-tab-pane>
    </el-tabs>
    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 detailVisible --><el-drawer v-model="detailVisible" :title="t('workspace.modelDetail')" size="85%" destroy-on-close><!-- 用 ModelSupplyDetail 组织此区域的内容层级与展示边界 --><ModelSupplyDetail :model-id="detailModel" :enterprise-id="enterpriseId" /></el-drawer>
  </PageContainer>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
// 复用 ../../router/navigation 的正式接口，避免在本模块复制其实现
import { applicationRoutes, canAccessNavigation } from '../../router/navigation'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup, createLookupLoader } from '../../api/lookups'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { normalizePage } from '../../api/client'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/catalog/ServiceTierPolicy.vue 的正式接口，避免在本模块复制其实现
import ServiceTierPolicy from '../../components/catalog/ServiceTierPolicy.vue'
// 复用 ../../components/supply/workspace/ModelSupplyDetail.vue 的正式接口，避免在本模块复制其实现
import ModelSupplyDetail from '../../components/supply/workspace/ModelSupplyDetail.vue'
// 公共元数据仅在需要时加载，返回后继续当前模型/供应商操作。
const QuotaEqCatalogManagement = defineAsyncComponent(() => import('../catalog/QuotaEqCatalogManagement.vue'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore(), router = useRouter(), { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const route = useRoute()
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseId = ref(auth.isAdmin ? Number(route.query.enterprise_id) || auth.enterpriseId || null : auth.enterpriseId), tab = ref(['models', 'tier-policy'].includes(route.query.tab) ? route.query.tab : 'providers'), keyword = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const providers = ref([]), busy = ref(false), error = ref(''), page = ref(1), pageSize = ref(20), total = ref(0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailModel = ref(null), detailVisible = ref(false), modelLookup = createLookupLoader('modelCollections')
// 初始化或更新当前状态，供后续渲染和交互使用。
let generation = 0
/** Tenant changes never allow older list responses to replace the current scope. */
async function load() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = ++generation
  // 同步 providers.value 的阶段状态，使后续读取反映本次处理结果
  providers.value = []; total.value = 0; busy.value = false; detailVisible.value = false
  // 根据当前状态选择对应的界面或交互分支。
  if (!enterpriseId.value) return
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true; error.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = normalizePage(await supply.providers({ enterprise_id: enterpriseId.value, keyword: keyword.value, page: page.value, per_page: pageSize.value }))
    // 根据当前状态选择对应的界面或交互分支。
    if (current !== generation) return
    // 同步 providers.value 的阶段状态，使后续读取反映本次处理结果
    providers.value = result.items; total.value = result.total
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (current === generation) error.value = errorMessage(failure, t('workspace.requestFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { if (current === generation) busy.value = false }
}
/** Carry explicit provider ownership to the configuration page. */
function open(row) { router.push({ path: '/provider-configuration', query: { provider_id: row.id, enterprise_id: row.enterprise_id } }) }
// 从响应式依赖派生 canOpenAccounts，避免维护另一份可漂移状态
const canOpenAccounts = computed(() => canAccessNavigation(applicationRoutes.find(item => item.name === 'SupplyManagement'), auth.user))
// 定义函数 changeEnterprise，接收 无显式参数
function changeEnterprise() { page.value = 1; router.replace({ query: { enterprise_id: enterpriseId.value || undefined, tab: tab.value } }); load() }
// 定义函数 syncTab，接收 value
function syncTab(value) { router.replace({ query: { ...route.query, tab: value, enterprise_id: enterpriseId.value || undefined } }) }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => route.query.tab, value => { tab.value = ['models', 'tier-policy'].includes(value) ? value : 'providers' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => route.query.enterprise_id, value => { if (auth.isAdmin && Number(value) > 0 && Number(value) !== enterpriseId.value) { enterpriseId.value = Number(value); load() } })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { generation++ })
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(load)
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:12px 0}/* 将下列呈现约束限定到 .toolbar .el-input，避免影响其他区域 */.toolbar .el-input{/* 约束元素尺寸，使此区域遵守容器的空间分配 */max-width:360px}
</style>

<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    :title="s('title')"
    :subtitle="s('subtitle')"
    :initial-loading="initialLoading"
    :busy="loading"
    :error-message="errorMessage"
    @retry="loadAll"
  >
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="enterpriseId"
        :load-options="enterpriseLookup"
        :placeholder="t('common.selectEnterpriseFirst')"
        class="enterprise-select"
        @change="changeEnterprise"
      />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :aria-label="t('common.refresh')" @click="loadAll" />
    </template>

    <!-- All subscriptions share original-price request charging; this page maintains procurement terms. -->
    <el-alert :title="s('ordinaryBillingHelp')" type="info" :closable="false" />
    <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="filters">
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.providerId；处理 change 事件 --><el-select v-model="filters.providerId" clearable filterable :placeholder="s('provider')" @change="loadProducts">
          <!-- 向所属选择控件声明一个可选值及其展示内容；按 provider in providers 重复渲染 --><el-option v-for="provider in providers" :key="provider.id" :label="provider.name" :value="provider.id" />
        </el-select>
      </div>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManage 时显示；处理 click 事件 --><el-button v-if="canManage" type="primary" :icon="Plus" @click="openProductDialog">{{ s('newProduct') }}</el-button>
    </TableToolbar>

    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；处理 row-dblclick 事件 --><el-table :data="products" row-key="id" stripe @row-dblclick="openDetail">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('provider')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row.provider_id) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="s('code')" min-width="140" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="s('name')" min-width="170" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('latestVersion')" min-width="210">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <span v-if="row.published_version">v{{ row.published_version.version_no }} · {{ row.published_version.subscription_amount }} {{ row.published_version.payment_currency }}</span>
          <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag v-else type="warning" effect="plain">{{ s('unpublished') }}</el-tag>
        </template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.status === 'active' ? 'success' : 'info'">{{ row.status }}</el-tag></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="180" fixed="right">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-button text :icon="View" @click="openDetail(row)">{{ t('common.detail') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManage 时显示；处理 click 事件 --><el-button v-if="canManage" text type="primary" :icon="Plus" @click="openVersionDialog(row)">{{ s('newVersion') }}</el-button>
        </template>
      </el-table-column>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="s('empty')" compact /></template>
    </el-table>
    <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 page.page；绑定 page.pageSize；处理 change 事件 --><AppPagination v-model:page="page.page" v-model:page-size="page.pageSize" :total="page.total" @change="loadProducts" />

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 detailDrawer --><el-drawer v-model="detailDrawer" :title="selectedProduct?.name" size="min(1040px, 96vw)">
      <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ s('versions') }}</span>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManage 时显示；处理 click 事件 --><el-button v-if="canManage" type="primary" :icon="Plus" @click="openVersionDialog(selectedProduct)">{{ s('newVersion') }}</el-button>
      </TableToolbar>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="versions" row-key="id" stripe>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('version')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">v{{ row.version_no }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('amount')" min-width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.subscription_amount }} {{ row.payment_currency }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('billingInterval')" min-width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.billing_interval_count }} × {{ row.billing_interval }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="s('status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.status === 'published' ? 'success' : row.status === 'draft' ? 'warning' : 'info'">{{ s(`statuses.${row.status}`) }}</el-tag></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canManage 时显示 --><el-table-column v-if="canManage" :label="t('common.operation')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 row.status === 'draft' 时显示；处理 click 事件 --><el-button v-if="row.status === 'draft'" text type="primary" :icon="Upload" @click="openPublishDialog(row)">{{ s('publish') }}</el-button></template></el-table-column>
      </el-table>
    </el-drawer>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 productDialog --><el-dialog v-model="productDialog" :title="s('newProduct')" width="620px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('provider')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 productForm.provider_id --><el-select v-model="productForm.provider_id" filterable><!-- 向所属选择控件声明一个可选值及其展示内容；按 provider in providers 重复渲染 --><el-option v-for="provider in providers" :key="provider.id" :label="provider.name" :value="provider.id" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('code')">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 productForm.code --><el-input v-model="productForm.code" maxlength="64" aria-describedby="subscription-product-code-hint" />
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div id="subscription-product-code-hint" class="field-help">{{ s('codeFormat') }}</div>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 productForm.name --><el-input v-model="productForm.name" maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="s('description')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 productForm.description --><el-input v-model="productForm.description" type="textarea" maxlength="512" show-word-limit /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="productDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="saveProduct">{{ t('common.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 versionDialog --><el-dialog v-model="versionDialog" :title="s('newVersion')" width="760px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('amount')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 versionForm.subscription_amount --><el-input v-model="versionForm.subscription_amount" inputmode="decimal" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('paymentCurrency')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 versionForm.payment_currency --><el-select v-model="versionForm.payment_currency"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="CNY" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="USD" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('billingInterval')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 versionForm.billing_interval --><el-select v-model="versionForm.billing_interval"><!-- 向所属选择控件声明一个可选值及其展示内容；按 interval in BILLING_INTERVALS 重复渲染 --><el-option v-for="interval in BILLING_INTERVALS" :key="interval" :value="interval" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('intervalCount')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 versionForm.billing_interval_count --><el-input-number v-model="versionForm.billing_interval_count" :min="1" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 versionForm.billing_interval === 'custom' 时显示 --><el-form-item v-if="versionForm.billing_interval === 'custom'" class="span-2" label="RRULE"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 versionForm.custom_billing_rrule --><el-input v-model="versionForm.custom_billing_rrule" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="s('sourceReference')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 versionForm.source_reference --><el-input v-model="versionForm.source_reference" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="versionDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="saveVersion">{{ t('common.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 publishDialog --><el-dialog v-model="publishDialog" :title="s('publish')" width="560px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="s('activationMode')"><!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 publishForm.activation_mode --><el-segmented v-model="publishForm.activation_mode" :options="activationOptions" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 publishForm.apply_to_all_accounts --><el-checkbox v-model="publishForm.apply_to_all_accounts">{{ s('applyAll') }}</el-checkbox></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="publishDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="publishVersion">{{ s('publish') }}</el-button></template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Plus, Refresh, Upload, View } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { normalizeDecimalInput } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const BILLING_INTERVALS = ['daily', 'weekly', 'monthly', 'quarterly', 'yearly', 'custom']
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
/** 处理 s 相关的页面状态与交互。 */
const s = (key, params) => t(`subscriptions.${key}`, params)
// 初始化或更新当前状态，供后续渲染和交互使用。
const route = useRoute(), router = useRouter()
// 经 useEnterpriseScope 准备 { enterpriseId, scopeBody, scopeQuery }，供后续状态判断或输出复用
const { enterpriseId, scopeBody, scopeQuery } = useEnterpriseScope(auth, t, { initialEnterpriseId: auth.isAdmin ? Number(route.query.enterprise_id) || null : auth.enterpriseId })
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseLookup = createLookupLoader('enterprises')
// 初始化或更新当前状态，供后续渲染和交互使用。
const canManage = computed(() => auth.hasCapability('supply:manage'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const initialLoading = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const providers = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const products = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ providerId: Number(route.query.provider_id) || null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = reactive({ page: 1, pageSize: 20, total: 0 })

// 定义函数 changeEnterprise，接收 无显式参数
function changeEnterprise() { filters.providerId = null; page.page = 1; router.replace({ query: { enterprise_id: enterpriseId.value || undefined } }); loadAll() }

/** 处理 providerName 相关的页面状态与交互。 */
function providerName(id) { return providers.value.find(item => Number(item.id) === Number(id))?.name || `#${id}` }
/** 处理 requireValue 相关的页面状态与交互。 */
function requireValue(value, field) { if (value == null || String(value).trim() === '') throw new Error(s('requiredField', { field })) }
/** 处理 loadProviders 相关的页面状态与交互。 */
let providerListSequence = 0, productListSequence = 0
// 定义异步函数 loadProviders，接收 无显式参数
async function loadProviders() {
  // 保存 sequence 的阶段状态，供 SubscriptionProducts 后续判断与输出使用；保存 owner 的阶段状态，供 SubscriptionProducts 后续判断与输出使用
  const sequence = ++providerListSequence, owner = enterpriseId.value
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin && !enterpriseId.value) { providers.value = []; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await supply.providers({ ...scopeQuery(), page: 1, per_page: 200 })
  // 根据 sequence、providerListSequence、owner、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
  if (sequence !== providerListSequence || owner !== enterpriseId.value) return
  // 同步 providers.value 的阶段状态，使后续读取反映本次处理结果
  providers.value = result.items || []
}
/** 处理 loadProducts 相关的页面状态与交互。 */
async function loadProducts() {
  // 保存 sequence 的阶段状态，供 SubscriptionProducts 后续判断与输出使用；保存 owner 的阶段状态，供 SubscriptionProducts 后续判断与输出使用
  const sequence = ++productListSequence, owner = enterpriseId.value
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin && !enterpriseId.value) { products.value = []; page.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await supply.subscriptionProducts({
    ...scopeQuery(), provider_id: filters.providerId || undefined,
    page: page.page, per_page: page.pageSize
  })
  // 根据 sequence、productListSequence、owner、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
  if (sequence !== productListSequence || owner !== enterpriseId.value) return
  // 同步 products.value 的阶段状态，使后续读取反映本次处理结果
  products.value = result.items || []
  // 同步 page.total 的阶段状态，使后续读取反映本次处理结果
  page.total = Number(result.total || products.value.length)
}
/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true; errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try { await loadProviders(); await loadProducts() }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { errorMessage.value = getErrorMessage(error, s('loadFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { loading.value = false; initialLoading.value = false }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const productDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const productForm = reactive({ provider_id: null, code: '', name: '', description: '' })
/** 处理 openProductDialog 相关的页面状态与交互。 */
function openProductDialog() { Object.assign(productForm, { provider_id: filters.providerId, code: '', name: '', description: '' }); productDialog.value = true }
/** 处理 saveProduct 相关的页面状态与交互。 */
async function saveProduct() {
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 requireValue 完成 SubscriptionProducts 此阶段的边界操作
    requireValue(productForm.provider_id, s('provider')); requireValue(productForm.code, s('code')); requireValue(productForm.name, s('name'))
    // 根据当前状态选择对应的界面或交互分支。
    if (productForm.code !== productForm.code.trim() || !/^[a-z][a-z0-9_.-]{0,63}$/.test(productForm.code)) {
      // 结束当前分支并向调用方传递结果或错误。
      throw new Error(s('codeFormat'))
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = scopeBody({ ...productForm, description: productForm.description || null })
    // 根据当前状态选择对应的界面或交互分支。
    if (!body) return
    // 通过 supply.createSubscriptionProduct 完成 SubscriptionProducts 此阶段的边界操作
    await supply.createSubscriptionProduct(body)
    // 同步 productDialog.value 的阶段状态，使后续读取反映本次处理结果
    productDialog.value = false; await loadProducts(); ElMessage.success(s('created'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, s('saveFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { saving.value = false }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const detailDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedProduct = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const versions = ref([])
/** 处理 openDetail 相关的页面状态与交互。 */
async function openDetail(product) {
  // 同步 selectedProduct.value 的阶段状态，使后续读取反映本次处理结果
  selectedProduct.value = product; detailDrawer.value = true
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const detail = await supply.subscriptionProduct(product.id, scopeQuery(product))
  // 同步 selectedProduct.value 的阶段状态，使后续读取反映本次处理结果
  selectedProduct.value = detail.product; versions.value = detail.versions || []
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const versionDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const versionProduct = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const versionForm = reactive({})
/** 处理 openVersionDialog 相关的页面状态与交互。 */
function openVersionDialog(product) {
  // 同步 versionProduct.value 的阶段状态，使后续读取反映本次处理结果
  versionProduct.value = product
  // 通过 Object.assign 完成 SubscriptionProducts 此阶段的边界操作
  Object.assign(versionForm, {
    // Commercial versions contain only procurement terms; request charges use the shared catalog.
    subscription_amount: '', payment_currency: 'CNY', billing_interval: 'monthly', billing_interval_count: 1,
    custom_billing_rrule: '', source_reference: ''
  })
  // 同步 versionDialog.value 的阶段状态，使后续读取反映本次处理结果
  versionDialog.value = true
}
/** 处理 saveVersion 相关的页面状态与交互。 */
async function saveVersion() {
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 requireValue 完成 SubscriptionProducts 此阶段的边界操作
    requireValue(versionForm.subscription_amount, s('amount'))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = scopeBody({
      subscription_amount: normalizeDecimalInput(versionForm.subscription_amount, 'subscription_amount'),
      payment_currency: versionForm.payment_currency,
      billing_interval: versionForm.billing_interval,
      billing_interval_count: Number(versionForm.billing_interval_count),
      custom_billing_rrule: versionForm.billing_interval === 'custom' ? versionForm.custom_billing_rrule : null,
      source_reference: versionForm.source_reference || null
    })
    // 根据当前状态选择对应的界面或交互分支。
    if (!body) return
    // 根据当前状态选择对应的界面或交互分支。
    await supply.createSubscriptionProductVersion(versionProduct.value.id, body)
    // 同步 versionDialog.value 的阶段状态，使后续读取反映本次处理结果
    versionDialog.value = false; await openDetail(versionProduct.value); ElMessage.success(s('versionCreated'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, s('saveFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { saving.value = false }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const publishDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const publishVersionRow = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const publishForm = reactive({ activation_mode: 'next_cycle', apply_to_all_accounts: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const activationOptions = computed(() => [
  { label: s('nextCycle'), value: 'next_cycle' },
  { label: s('immediate'), value: 'immediate' }
])
/** 处理 openPublishDialog 相关的页面状态与交互。 */
function openPublishDialog(row) { publishVersionRow.value = row; Object.assign(publishForm, { activation_mode: 'next_cycle', apply_to_all_accounts: false }); publishDialog.value = true }
/** 处理 publishVersion 相关的页面状态与交互。 */
async function publishVersion() {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    // Publishing changes procurement terms and account activation, never a native-unit request tariff.
    const confirmation = 'publishConfirm'
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(s(confirmation, { version: publishVersionRow.value.version_no }), s('publish'), { type: 'warning' })
    // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
    saving.value = true
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = scopeBody({ ...publishForm }); if (!body) return
    // 通过 supply.publishSubscriptionProductVersion 完成 SubscriptionProducts 此阶段的边界操作
    await supply.publishSubscriptionProductVersion(selectedProduct.value.id, publishVersionRow.value.id, body)
    // 同步 publishDialog.value 的阶段状态，使后续读取反映本次处理结果
    publishDialog.value = false; await openDetail(selectedProduct.value); await loadProducts(); ElMessage.success(s('published'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { if (error !== 'cancel') ElMessage.error(getErrorMessage(error, s('saveFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { saving.value = false }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAll)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.field-help { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 4px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.5; }
/* 将下列呈现约束限定到 .enterprise-select，避免影响其他区域 */
.enterprise-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:220px}/* 将下列呈现约束限定到 .filters，避免影响其他区域 */.filters{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap}/* 将下列呈现约束限定到 .filters .el-select，避免影响其他区域 */.filters .el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:220px}/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */.form-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(2,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:0 16px}/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */.span-2{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-column:1/-1}/* 把下列样式限定在 @media 声明的作用范围内 */@media(max-width:760px){/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */.form-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:1fr}/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */.span-2{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-column:auto}/* 将下列呈现约束限定到 .filters .el-select，避免影响其他区域 */.filters .el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}}
</style>

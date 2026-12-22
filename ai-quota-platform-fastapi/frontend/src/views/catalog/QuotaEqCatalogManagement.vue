<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer :title="c('title')" :subtitle="c('workflow')" :busy="busy" :error-message="error" @retry="load">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示；绑定 enterpriseId；处理 change 事件 --><LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" :disabled="saving" :load-options="enterpriseLookup" :placeholder="t('common.selectEnterpriseFirst')" @change="changeEnterprise" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="go('/supply')">{{ c('accounts') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canWrite 时显示；处理 click 事件 --><el-button v-if="canWrite" type="primary" @click="edit()">{{ c('create') }}</el-button>
    </template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 auth.isAdmin 时显示 --><el-alert v-if="auth.isAdmin" :title="c('readOnly')" type="info" :closable="false" />
    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 tab --><el-tabs v-model="tab">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="c('title')" name="collections">
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="rows" row-key="id">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="display_name" :label="c('name')" min-width="180" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="c('identity')" min-width="180" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="c('aliases')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ (row.aliases || []).join(', ') }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('common.status')" width="120" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link @click="edit(row)">{{ canWrite ? t('common.edit') : c('view') }}</el-button></template></el-table-column>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 page；绑定 pageSize；处理 change 事件 --><AppPagination v-model:page="page" v-model:page-size="pageSize" :total="total" @change="load" />
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；在 !metadataOnly && Number.isInteger(enterpriseId)… 时显示 --><el-tab-pane v-if="!metadataOnly && Number.isInteger(enterpriseId) && enterpriseId > 0" :label="c('advanced')" name="advanced" lazy>
        <!-- 用 PaygBillingWorkspace 组织此区域的内容层级与展示边界 --><PaygBillingWorkspace :key="enterpriseId" :enterprise-id="enterpriseId" :can-draft="canWrite" :can-publish="canPublish" />
      </el-tab-pane>
    </el-tabs>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 opened --><el-dialog v-model="opened" :title="c('title')" width="min(920px, 96vw)" :close-on-click-modal="false">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 dialogError 时显示 --><el-alert v-if="dialogError" :title="dialogError" type="error" :closable="false" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="!canWrite || saving">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="c('name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.display_name --><el-input v-model="form.display_name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="c('aliases')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.aliases --><el-select v-model="form.aliases" multiple filterable allow-create default-first-option style="width:100%" /></el-form-item>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ c('aliasHelp') }}</p>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="c('sources')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.source_binding_ids --><el-select v-model="form.source_binding_ids" multiple filterable style="width:100%">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in bindings 重复渲染 --><el-option v-for="item in bindings" :key="item.id" :value="item.id" :label="sourceLabel(item)" :disabled="!item.is_active || item.is_manually_disabled || !item.identity_current" />
          </el-select>
        </el-form-item>
        <!-- 用 el-collapse 组织此区域的内容层级与展示边界 --><el-collapse><!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="c('bulkSources')" name="sources">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="prices"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 sourceRule.pool_id --><el-select v-model="sourceRule.pool_id" :placeholder="c('pool')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 pool in pools 重复渲染 --><el-option v-for="pool in pools" :key="pool.id" :value="pool.id" :label="pool.name" /></el-select><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 sourceRule.remote_model_id --><el-input v-model="sourceRule.remote_model_id" :placeholder="t('workspace.remoteModel')" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!sourceRule.pool_id || !sourceRule.remote_model_id" @click="previewSources">{{ c('previewSources') }}</el-button></div>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ c('bulkHelp') }}</p>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 sourcePreview 时显示 --><el-table v-if="sourcePreview" :data="sourcePreview.sources"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_id" :label="t('workspace.account')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="remote_model_id" :label="t('workspace.remoteModel')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="endpoint_identity" :label="c('identity')" /></el-table>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 sourcePreview 时显示；处理 click 事件 --><el-button v-if="sourcePreview" @click="adoptSources">{{ c('adoptSources') }}</el-button>
        </el-collapse-item></el-collapse>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="c('sourceHelp')" type="info" :closable="false" />
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="go('/supply')">{{ c('fixSources') }}</el-button>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="prices">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="c('currency')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.currency --><el-select v-model="form.currency"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="USD" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="CNY" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 dimension in dimensions.slice(0, 2) 重复渲染 --><el-form-item v-for="dimension in dimensions.slice(0, 2)" :key="dimension" :label="t('workspace.dimensions.' + dimension)"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.prices[dimension].price --><el-input v-model="form.prices[dimension].price" inputmode="decimal"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #append>/ {{ form.prices[dimension].unit_size }}</template></el-input></el-form-item>
        </div>
        <!-- 用 el-collapse 组织此区域的内容层级与展示边界 --><el-collapse><!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="c('moreDimensions')" name="prices"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="prices"><!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 dimension in dimensions.slice(2) 重复渲染 --><el-form-item v-for="dimension in dimensions.slice(2)" :key="dimension" :label="t('workspace.dimensions.' + dimension)"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.prices[dimension].price --><el-input v-model="form.prices[dimension].price" inputmode="decimal" /><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.prices[dimension].unit_size --><el-input v-model="form.prices[dimension].unit_size" :aria-label="c('unit')" /></el-form-item></div></el-collapse-item></el-collapse>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="c('zeroHelp')" type="warning" :closable="false" />
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ c('routeHelp') }}</p>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ c('providerQuotaHelp') }}</p>
        <!-- 用 div 组织此区域的内容层级与展示边界；按 (target, index) in form.route_targets 重复渲染 --><div v-for="(target, index) in form.route_targets" :key="index" class="prices">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 target.pool_id；处理 change 事件 --><el-select v-model="target.pool_id" :aria-label="c('pool')" :placeholder="c('pool')" @change="value => target.provider_id = pools.find(p => p.id === value)?.provider_id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 pool in pools 重复渲染 --><el-option v-for="pool in pools" :key="pool.id" :value="pool.id" :label="pool.name" /></el-select>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="c('priority')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 target.priority --><el-input-number v-model="target.priority" :min="0" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="c('weight')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 target.weight --><el-input-number v-model="target.weight" :min="1" /></el-form-item>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="form.route_targets.splice(index, 1)">{{ c('remove') }}</el-button>
        </div>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="form.route_targets.push({ pool_id: null, provider_id: null, priority: 100, weight: 1 })">{{ c('addTarget') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="go('/routing')">{{ c('routing') }}</el-button>
        <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 form.enable --><el-checkbox v-model="form.enable" :disabled="!canPublish">{{ c('enable') }}</el-checkbox>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="opened = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canWrite 时显示；处理 click 事件 --><el-button v-if="canWrite" type="primary" :loading="saving" @click="save">{{ c('save') }}</el-button></template>
    </el-dialog>
  </PageContainer>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessageBox } from 'element-plus'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/rates 的正式接口，避免在本模块复制其实现
import { rates } from '../../api/rates'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { normalizePage } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/catalog/PaygBillingWorkspace.vue 的正式接口，避免在本模块复制其实现
import PaygBillingWorkspace from '../../components/catalog/PaygBillingWorkspace.vue'
// 通过 defineProps 完成 QuotaEqCatalogManagement 此阶段的边界操作
defineProps({ metadataOnly: Boolean })
// 经 useAuthStore 准备 auth，供后续状态判断或输出复用；经 useRoute 准备 route，供后续状态判断或输出复用；经 useRouter 准备 router，供后续状态判断或输出复用；经 useI18n 准…
const auth = useAuthStore(), route = useRoute(), router = useRouter(), { t } = useI18n()
// 为 c 固定可复用的处理边界，调用时再执行函数体
const c = key => t(`collections.${key}`)
// 将 enterpriseId 纳入响应式状态，使界面跟随其变化更新
const enterpriseId = ref(auth.isAdmin ? Number(route.query.enterprise_id) || null : auth.enterpriseId)
// 从响应式依赖派生 canRead，避免维护另一份可漂移状态
const canRead = computed(() => auth.hasCapability('rate_catalog:view'))
// 从响应式依赖派生 canPublish，避免维护另一份可漂移状态
const canPublish = computed(() => !auth.isAdmin && auth.hasCapability('rate_catalog:publish'))
// 从响应式依赖派生 canWrite，避免维护另一份可漂移状态
const canWrite = computed(() => !auth.isAdmin && auth.hasCapability('rate_catalog:draft'))
// 将 pools 纳入响应式状态，使界面跟随其变化更新
const pools = ref([])
// 将 rows 纳入响应式状态，使界面跟随其变化更新；将 bindings 纳入响应式状态，使界面跟随其变化更新；将 busy 纳入响应式状态，使界面跟随其变化更新；将 error 纳入响应式状态，使界面跟随其变化更新；将 dial…
const rows = ref([]), bindings = ref([]), busy = ref(false), error = ref(''), dialogError = ref(''), opened = ref(false), saving = ref(false), tab = ref(route.query.tab === 'advanced' ? 'advanced' : 'collections'), page = ref(1), pageSize = ref(20), total = ref(0)
// 固定 dimensions 的成员与顺序，使后续处理有明确输入范围
const dimensions = ['input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_creation_tokens', 'reasoning_tokens', 'image', 'audio_second']
// 将 form 纳入响应式状态，使界面跟随其变化更新
const form = reactive({})
// 将 sourceRule 纳入响应式状态，使界面跟随其变化更新；将 sourcePreview 纳入响应式状态，使界面跟随其变化更新
const sourceRule = reactive({ pool_id: null, remote_model_id: '' }), sourcePreview = ref(null)
// 保存 generation 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用；保存 editGeneration 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出…
let generation = 0, editGeneration = 0
// 保存 submitFingerprint 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用；保存 submitKey 的阶段状态，供 QuotaEqCatalogManagement 后续判断与…
let submitFingerprint = null, submitKey = null
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 保存 current 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用
  const current = ++generation; rows.value = []; total.value = 0; error.value = ''; busy.value = false
  // 根据 canRead、value、Number、isInteger、enterpriseId 区分处理路径，只推进当前适用的逻辑
  if (!canRead.value || !Number.isInteger(enterpriseId.value) || enterpriseId.value <= 0) return
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const result = normalizePage(await rates.modelCollections({ enterprise_id: enterpriseId.value, page: page.value, per_page: pageSize.value })); if (current === generation) { rows.value = result.items; total.value = result.total } }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (e) { if (current === generation) error.value = errorMessage(e) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { if (current === generation) busy.value = false }
}
// 定义函数 go，接收 path
function go(path) { router.push({ path, query: { enterprise_id: enterpriseId.value, ...(form.id ? { collection_id: form.id } : {}) } }) }
// 定义函数 changeEnterprise，接收 无显式参数
function changeEnterprise() { editGeneration++; opened.value = false; page.value = 1; router.replace({ query: { ...route.query, enterprise_id: enterpriseId.value || undefined } }); load() }
// 定义函数 sourceLabel，接收 item
function sourceLabel(item) { return [item.account_name || item.account_label || item.provider_account_id, item.remote_model_id || item.model_name, item.endpoint || item.endpoint_identity].filter(Boolean).join(' · ') }
// 定义异步函数 edit，接收 row
async function edit(row) {
  // 保存 current 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用；保存 owner 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用
  const current = ++editGeneration, owner = enterpriseId.value
  // 同步 sourcePreview.value 的阶段状态，使后续读取反映本次处理结果
  sourcePreview.value = null; sourceRule.pool_id = null; sourceRule.remote_model_id = ''
  // 同步 dialogError.value 的阶段状态，使后续读取反映本次处理结果
  dialogError.value = ''; bindings.value = []; opened.value = true
  // 通过 Object.keys(form).forEach 完成 QuotaEqCatalogManagement 此阶段的边界操作
  Object.keys(form).forEach(key => delete form[key])
  // 通过 Object.assign 完成 QuotaEqCatalogManagement 此阶段的边界操作
  Object.assign(form, { display_name: '', aliases: [], source_binding_ids: [], route_targets: [], currency: 'CNY', enable: false, prices: Object.fromEntries(dimensions.map(d => [d, { price: '', unit_size: d.endsWith('_tokens') ? '1000000' : '1' }])) })
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 保存 collection 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用
    const collection = row ? await rates.modelCollection(row.id, { enterprise_id: enterpriseId.value }) : null
    // 根据 current、editGeneration、owner、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
    if (current !== editGeneration || owner !== enterpriseId.value) return
    // 根据 collection 区分处理路径，只推进当前适用的逻辑
    if (collection) {
      // 通过 Object.assign 完成 QuotaEqCatalogManagement 此阶段的边界操作
      Object.assign(form, { id: collection.id, expected_version: collection.version, route_targets: collection.route_targets || [], display_name: collection.display_name, aliases: [...collection.aliases], source_binding_ids: (collection.sources || []).filter(s => s.status === 'active').map(s => s.account_model_binding_id), currency: collection.price_plan?.currency || 'CNY', enable: collection.status === 'active' })
      // 逐项处理 Object、entries、collection、price_plan、prices，限定本轮处理的输入范围
      for (const [key, value] of Object.entries(collection.price_plan?.prices || {})) if (form.prices[key]) Object.assign(form.prices[key], value || { price: '' })
    }
    // 经 Promise.all 准备 [poolRows, bindingRows]，供后续状态判断或输出复用
    const [poolRows, bindingRows] = await Promise.all([supply.accountPools({ enterprise_id: owner, per_page: 200 }), rates.collectionSources({ enterprise_id: owner, offset: 0, limit: 500 })])
    // 根据 current、editGeneration、owner、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
    if (current !== editGeneration || owner !== enterpriseId.value) return
    // 同步 pools.value 的阶段状态，使后续读取反映本次处理结果
    pools.value = normalizePage(poolRows).items
    // 同步 bindings.value 的阶段状态，使后续读取反映本次处理结果
    bindings.value = normalizePage(bindingRows).items
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (e) { if (current === editGeneration) dialogError.value = errorMessage(e) }
}
// 定义异步函数 previewSources，接收 无显式参数
async function previewSources() {
  // 根据 canWrite、value 区分处理路径，只推进当前适用的逻辑
  if (!canWrite.value) return
  // 同步 sourcePreview.value 的阶段状态，使后续读取反映本次处理结果
  sourcePreview.value = null; dialogError.value = ''
  // 保存 owner 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用；保存 current 的阶段状态，供 QuotaEqCatalogManagement 后续判断与输出使用
  const owner = enterpriseId.value, current = editGeneration
  // 固定 rule 的成员与顺序，使后续处理有明确输入范围
  const rule = { ...sourceRule, provider_id: pools.value.find(p => p.id === sourceRule.pool_id)?.provider_id }
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const preview = await rates.previewCollectionSources({ enterprise_id: owner, source_rules: [rule] }); if (current === editGeneration && owner === enterpriseId.value) sourcePreview.value = preview } catch (e) { if (current === editGeneration) dialogError.value = errorMessage(e) }
}
// 定义函数 adoptSources，接收 无显式参数
function adoptSources() {
  // 根据 sourcePreview、value、canWrite 区分处理路径，只推进当前适用的逻辑
  if (!sourcePreview.value || !canWrite.value) return
  // 逐项处理 sourcePreview、value、sources，限定本轮处理的输入范围
  for (const item of sourcePreview.value.sources) if (!bindings.value.some(b => b.id === item.account_model_binding_id)) bindings.value.push({ ...item, id: item.account_model_binding_id, is_active: true, identity_current: true })
  // 同步 form.source_binding_ids 的阶段状态，使后续读取反映本次处理结果
  form.source_binding_ids = [...new Set([...form.source_binding_ids, ...sourcePreview.value.source_binding_ids])]
  // 同步 sourcePreview.value 的阶段状态，使后续读取反映本次处理结果
  sourcePreview.value = null
}
// 定义异步函数 save，接收 无显式参数
async function save() {
  // 根据 canWrite、value、form、enable、canPublish 区分处理路径，只推进当前适用的逻辑
  if (!canWrite.value || (form.enable && !canPublish.value) || saving.value) return
  // 同步 dialogError.value 的阶段状态，使后续读取反映本次处理结果
  dialogError.value = ''
  // 根据 form、display_name、trim、aliases、length 区分处理路径，只推进当前适用的逻辑
  if (!form.display_name.trim() || !form.aliases.length) { dialogError.value = c('required'); return }
  // 根据 form、enable 区分处理路径，只推进当前适用的逻辑
  if (form.enable) { try { await ElMessageBox.confirm(c('confirm'), c('enable'), { type: 'warning' }) } catch { return } }
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 固定 payload 的成员与顺序，使后续处理有明确输入范围
    const payload = { enterprise_id: enterpriseId.value, display_name: form.display_name, aliases: form.aliases, source_binding_ids: form.source_binding_ids, route_targets: form.route_targets, currency: form.currency, enable: form.enable, prices: Object.fromEntries(Object.entries(form.prices).map(([key, value]) => [key, { price: value.price === '' ? null : value.price, unit_size: value.unit_size }])) }
    // 经 JSON.stringify 准备 fingerprint，供后续状态判断或输出复用
    const fingerprint = JSON.stringify([form.id, form.expected_version, payload])
    // 根据 fingerprint、submitFingerprint 区分处理路径，只推进当前适用的逻辑
    if (fingerprint !== submitFingerprint) { submitFingerprint = fingerprint; submitKey = crypto.randomUUID() }
    // 同步 payload.idempotency_key 的阶段状态，使后续读取反映本次处理结果
    payload.idempotency_key = submitKey
    // 根据 form、id 区分处理路径，只推进当前适用的逻辑
    if (form.id) await rates.updateModelCollection(form.id, { ...payload, expected_version: form.expected_version }); else await rates.createModelCollection(payload)
    // 同步 submitFingerprint 的阶段状态，使后续读取反映本次处理结果
    submitFingerprint = null; submitKey = null; opened.value = false; await load()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (e) { dialogError.value = errorMessage(e) } finally { saving.value = false }
}
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(load)
</script>
<style scoped>/* 将下列呈现约束限定到 .prices，避免影响其他区域 */.prices{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(auto-fit,minmax(210px,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px}/* 将下列呈现约束限定到 .el-alert，避免影响其他区域 */.el-alert{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:12px 0}/* 将下列呈现约束限定到 .el-checkbox，避免影响其他区域 */.el-checkbox{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px}</style>

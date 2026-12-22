<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer :title="t('routing.title')" :subtitle="t('collections.routeHelp')" :busy="busy" :error-message="error" @retry="load">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示；绑定 enterpriseId；处理 change 事件 --><LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" :disabled="saving" :load-options="enterpriseLookup" :placeholder="t('common.selectEnterpriseFirst')" @change="changeEnterprise" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canWrite 时显示；处理 click 事件 --><el-button v-if="canWrite" @click="edit()">{{ t('routing.actions.create') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canWrite 时显示；处理 click 事件 --><el-button v-if="canWrite" @click="simulationOpen = true">{{ t('payg.simulate') }}</el-button></template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 auth.isAdmin 时显示 --><el-alert v-if="auth.isAdmin" :title="t('collections.readOnly')" type="info" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('collections.trafficHelp')" type="info" :closable="false" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="rows"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('routing.columns.name')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="collection_id" :label="t('collections.identity')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="priority" :label="t('routing.columns.priority')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('collections.pool')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ (row.targets || []).map(target => pools.find(p => p.id === target.pool_id)?.name || target.pool_id).join(', ') }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="traffic_percent" :label="t('routing.columns.traffic')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="edit(row)">{{ canWrite ? t('common.edit') : t('collections.view') }}</el-button></template></el-table-column></el-table>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 opened --><el-dialog v-model="opened" :title="t('routing.title')" width="min(850px, 96vw)"><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 dialogError 时显示 --><el-alert v-if="dialogError" :title="dialogError" type="error" :closable="false" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="!canWrite || saving">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('collections.title')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 form.collection_id --><LazyRemoteSelect v-model="form.collection_id" :load-options="collectionLookup" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.columns.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.name --><el-input v-model="form.name" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.columns.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.code --><el-input v-model="form.code" /></el-form-item>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="grid"><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.columns.priority')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.priority --><el-input-number v-model="form.priority" :min="0" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.columns.traffic')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.traffic_percent --><el-input-number v-model="form.traffic_percent" :min="1" :max="100" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.fields.enabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.enabled --><el-switch v-model="form.enabled" /></el-form-item></div>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.filters.matchType')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.condition_type --><el-select v-model="form.condition_type"><!-- 向所属选择控件声明一个可选值及其展示内容；按 type in ['default', 'model', 'access_key'] 重复渲染 --><el-option v-for="type in ['default', 'model', 'access_key']" :key="type" :value="type" :label="t('routing.condition.' + type)" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 form.condition_type === 'model' 时显示 --><el-form-item v-if="form.condition_type === 'model'" :label="t('routing.filters.model')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.condition_config.models --><el-select v-model="form.condition_config.models" multiple filterable allow-create /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 form.condition_type === 'access_key' 时显示 --><el-form-item v-if="form.condition_type === 'access_key'" :label="t('routing.fields.accessKeyIds')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.condition_config.access_key_ids --><el-select v-model="form.condition_config.access_key_ids" multiple><!-- 向所属选择控件声明一个可选值及其展示内容；按 key in keys 重复渲染 --><el-option v-for="key in keys" :key="key.id" :value="key.id" :label="key.name || key.key_prefix" /></el-select></el-form-item>
        <!-- 用 div 组织此区域的内容层级与展示边界；按 (target, index) in form.targets 重复渲染 --><div v-for="(target, index) in form.targets" :key="index" class="grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('collections.pool')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 target.pool_id；处理 change 事件 --><el-select v-model="target.pool_id" @change="value => target.provider_id = pools.find(p => p.id === value)?.provider_id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 pool in pools 重复渲染 --><el-option v-for="pool in pools" :key="pool.id" :value="pool.id" :label="pool.name" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('collections.priority')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 target.priority --><el-input-number v-model="target.priority" :min="0" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('collections.weight')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 target.weight --><el-input-number v-model="target.weight" :min="1" /></el-form-item><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="form.targets.splice(index, 1)">{{ t('collections.remove') }}</el-button>
        </div><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="form.targets.push({ pool_id: null, provider_id: null, priority: 100, weight: 1 })">{{ t('collections.addTarget') }}</el-button>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('collections.poolAlgorithmHelp') }}</p>
      </el-form><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="opened = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canWrite 时显示；处理 click 事件 --><el-button v-if="canWrite" :loading="saving" type="primary" @click="save">{{ t('collections.save') }}</el-button></template>
    </el-dialog>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 simulationOpen --><el-dialog v-model="simulationOpen" :title="t('payg.simulate')" width="min(800px, 96vw)"><!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('collections.title')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 simulation.collection_id --><LazyRemoteSelect v-model="simulation.collection_id" :load-options="collectionLookup" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.filters.model')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 simulation.model --><el-input v-model="simulation.model" /></el-form-item><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('routing.fields.accessKeyIds')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 simulation.access_key_id --><el-select v-model="simulation.access_key_id" clearable><!-- 向所属选择控件声明一个可选值及其展示内容；按 key in keys 重复渲染 --><el-option v-for="key in keys" :key="key.id" :value="key.id" :label="key.name || key.key_prefix" /></el-select></el-form-item><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canWrite" @click="simulate">{{ t('payg.simulate') }}</el-button></el-form><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 dialogError 时显示 --><el-alert v-if="dialogError" :title="dialogError" type="error" /><!-- 用 pre 组织此区域的内容层级与展示边界；在 result 时显示 --><pre v-if="result">{{ JSON.stringify(result, null, 2) }}</pre></el-dialog>
  </PageContainer>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../api/routing 的正式接口，避免在本模块复制其实现
import { routing } from '../../api/routing'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/governance 的正式接口，避免在本模块复制其实现
import { governance } from '../../api/governance'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { normalizePage } from '../../api/client'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 经 useAuthStore 准备 auth，供后续状态判断或输出复用；经 useI18n 准备 { t }，供后续状态判断或输出复用；经 useRoute 准备 route，供后续状态判断或输出复用；经 useRouter 准备…
const auth = useAuthStore(), { t } = useI18n(), route = useRoute(), router = useRouter()
// 将 enterpriseId 纳入响应式状态，使界面跟随其变化更新
const enterpriseId = ref(auth.isAdmin ? Number(route.query.enterprise_id) || null : auth.enterpriseId)
// 从响应式依赖派生 canWrite，避免维护另一份可漂移状态
const canWrite = computed(() => auth.isEnterpriseOwner)
// 将 rows 纳入响应式状态，使界面跟随其变化更新；将 pools 纳入响应式状态，使界面跟随其变化更新；将 keys 纳入响应式状态，使界面跟随其变化更新；将 busy 纳入响应式状态，使界面跟随其变化更新；将 saving 纳…
const rows = ref([]), pools = ref([]), keys = ref([]), busy = ref(false), saving = ref(false), error = ref(''), dialogError = ref(''), opened = ref(false), simulationOpen = ref(false), result = ref(null)
// 经 createLookupLoader 准备 collectionLookup，供后续状态判断或输出复用
const collectionLookup = createLookupLoader('modelCollections', () => ({ enterprise_id: enterpriseId.value }))
// 为 blank 固定可复用的处理边界，调用时再执行函数体
const blank = () => ({ collection_id: Number(route.query.collection_id) || null, code: '', name: '', priority: 100, enabled: true, traffic_percent: 100, condition_type: 'default', condition_config: { models: [], access_key_ids: [] }, targets: [] })
// 将 form 纳入响应式状态，使界面跟随其变化更新；将 simulation 纳入响应式状态，使界面跟随其变化更新
const form = reactive(blank()), simulation = reactive({ collection_id: null, model: '', access_key_id: null })
// 保存 generation 的阶段状态，供 RoutingManagement 后续判断与输出使用
let generation = 0
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 保存 current 的阶段状态，供 RoutingManagement 后续判断与输出使用
  const current = ++generation; rows.value = []; pools.value = []; keys.value = []; error.value = ''; busy.value = false; if (!enterpriseId.value) return
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const params = { enterprise_id: enterpriseId.value, per_page: 200 }; const results = await Promise.all([routing.policies(params), supply.accountPools(params), governance.accessKeys(params)]); if (current !== generation) return; rows.value = normalizePage(results[0]).items; pools.value = normalizePage(results[1]).items; keys.value = normalizePage(results[2]).items } catch (e) { if (current === generation) error.value = errorMessage(e) } finally { if (current === generation) busy.value = false }
}
// 定义函数 changeEnterprise，接收 无显式参数
function changeEnterprise() { opened.value = false; simulationOpen.value = false; result.value = null; router.replace({ query: { enterprise_id: enterpriseId.value || undefined } }); load() }
// 定义函数 edit，接收 row
function edit(row) { Object.keys(form).forEach(key => delete form[key]); Object.assign(form, blank(), row ? JSON.parse(JSON.stringify(row)) : {}, { expected_version: row?.version }); dialogError.value = ''; opened.value = true }
// 定义异步函数 save，接收 无显式参数
async function save() { if (!canWrite.value || saving.value) return; saving.value = true; dialogError.value = ''; try { const body = { ...form, enterprise_id: enterpriseId.value }; if (form.id) await routing.updatePolicy(form.id, body); else await routing.createPolicy(body); opened.value = false; await load() } catch (e) { dialogError.value = errorMessage(e) } finally { saving.value = false } }
// 定义异步函数 simulate，接收 无显式参数
async function simulate() { if (!canWrite.value) return; result.value = null; dialogError.value = ''; try { result.value = await routing.simulate({ ...simulation, enterprise_id: enterpriseId.value }) } catch (e) { dialogError.value = errorMessage(e) } }
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(load)
</script>
<style scoped>/* 将下列呈现约束限定到 .grid，避免影响其他区域 */.grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(auto-fit,minmax(180px,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px}/* 将下列呈现约束限定到 .el-alert，避免影响其他区域 */.el-alert{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:12px 0}/* 将下列呈现约束限定到 pre，避免影响其他区域 */pre{/* 定义内容超出可用区域时的呈现边界，保持布局可控 */white-space:pre-wrap;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */overflow-wrap:anywhere}</style>

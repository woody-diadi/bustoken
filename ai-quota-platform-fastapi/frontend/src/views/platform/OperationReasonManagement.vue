<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界 --><PageContainer :title="t('operationReasons.title')" :subtitle="t('operationReasons.subtitle')" :busy="loading">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" :load-options="enterpriseLookup" :placeholder="t('common.selectEnterpriseFirst')" />
      <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag v-else type="info">{{ auth.user?.enterprise_name || auth.enterpriseId }}</el-tag>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="auth.isAdmin && !enterpriseId" @click="openCreate">{{ t('operationReasons.create') }}</el-button>
    </template>

    <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.scene --><el-select v-model="filters.scene" clearable :placeholder="t('operationReasons.scene')">
        <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in scenes 重复渲染 --><el-option v-for="item in scenes" :key="item.code" :label="t(item.label_key)" :value="item.code" />
      </el-select>
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.status --><el-select v-model="filters.status" clearable :placeholder="t('operationReasons.status')">
        <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('operationReasons.statuses.active')" value="active" />
        <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('operationReasons.statuses.inactive')" value="inactive" />
      </el-select>
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.keyword；处理 keyup 事件 --><el-input v-model.trim="filters.keyword" clearable :placeholder="t('operationReasons.keyword')" @keyup.enter="search" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="search">{{ t('common.search') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="resetFilters">{{ t('common.reset') }}</el-button>
    </TableToolbar>

    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="rows" row-key="id" stripe>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="scene" :label="t('operationReasons.scene')" min-width="190"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ sceneLabel(row.scene) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('operationReasons.code')" min-width="180" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name_zh_cn" :label="t('operationReasons.nameZh')" min-width="160" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name_en" :label="t('operationReasons.nameEn')" min-width="160" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="note_policy" :label="t('operationReasons.notePolicy')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ notePolicyLabel(row.note_policy) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('operationReasons.status')" width="105"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.status === 'active' ? 'success' : 'info'">{{ statusLabel(row.status) }}</el-tag></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('operationReasons.default')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 row.is_default 时显示 --><el-tag v-if="row.is_default" type="primary">{{ t('common.yes') }}</el-tag></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="sort_order" :label="t('operationReasons.sortOrder')" width="90" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="updated_at" :label="t('operationReasons.updatedAt')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.updated_at) || '-' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="updated_by_user_id" :label="t('operationReasons.updatedBy')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.updated_by_user_id || '-' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="230" fixed="right">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-button link type="primary" @click="openEdit(row)">{{ t('common.edit') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link :type="row.status === 'active' ? 'warning' : 'success'" @click="toggleStatus(row)">{{ row.status === 'active' ? t('operationReasons.deactivate') : t('operationReasons.activate') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" :disabled="row.status !== 'active' || row.is_default" @click="setDefault(row)">{{ t('operationReasons.setDefault') }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 page.page；绑定 page.pageSize；处理 change 事件 --><AppPagination v-model:page="page.page" v-model:page-size="page.pageSize" :total="page.total" @change="load" />

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 dialog --><el-dialog v-model="dialog" :title="editing ? t('operationReasons.edit') : t('operationReasons.create')" width="680px">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 conflict 时显示 --><el-alert v-if="conflict" type="warning" :closable="false" show-icon class="dialog-alert">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #title>{{ t('operationReasons.versionConflict') }} <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" @click="reloadEditing">{{ t('operationReasons.reload') }}</el-button></template>
      </el-alert>
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 editing 时显示 --><el-form-item v-if="editing" :label="t('operationReasons.enterprise')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑 --><el-input :model-value="String(editing.enterprise_id)" disabled /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.scene')" required><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.scene --><el-select v-model="form.scene" :disabled="!!editing"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in scenes 重复渲染 --><el-option v-for="item in scenes" :key="item.code" :label="t(item.label_key)" :value="item.code" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.code')" required><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.code --><el-input v-model.trim="form.code" :disabled="!!editing" maxlength="64" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.nameZh')" required><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.name_zh_cn --><el-input v-model.trim="form.name_zh_cn" maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.nameEn')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.name_en --><el-input v-model.trim="form.name_en" maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.notePolicy')" required><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.note_policy --><el-select v-model="form.note_policy"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in notePolicies 重复渲染 --><el-option v-for="value in notePolicies" :key="value" :label="notePolicyLabel(value)" :value="value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.sortOrder')" required><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.sort_order --><el-input-number v-model="form.sort_order" :min="0" :max="2147483647" controls-position="right" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationReasons.description')" class="span-2"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.description --><el-input v-model="form.description" type="textarea" maxlength="512" show-word-limit /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 form.is_default --><el-checkbox v-model="form.is_default">{{ t('operationReasons.default') }}</el-checkbox></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 editing 时显示 --><el-form-item v-if="editing"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.active --><el-switch v-model="form.active" :active-text="t('operationReasons.active')" :inactive-text="t('operationReasons.inactive')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 needsReplacement 时显示 --><el-form-item v-if="needsReplacement" :label="t('operationReasons.replacementDefault')" required class="span-2">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.replacement_default_id --><el-select v-model="form.replacement_default_id" :loading="replacementLoading"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in replacementOptions 重复渲染 --><el-option v-for="item in replacementOptions" :key="item.id" :label="item.name" :value="item.id"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ item.name }}</span><!-- 用 small 组织此区域的内容层级与展示边界 --><small class="reason-code">{{ item.code }}</small></el-option></el-select>
        </el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="dialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="save">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/operationReasons 的正式接口，避免在本模块复制其实现
import { operationReasons } from '../../api/operationReasons'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../../utils/display'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 管理员的初始化归属不作为业务筛选默认值，其他角色仍限定本企业。
const enterpriseId = ref(auth.isAdmin && Number(auth.enterpriseId) === 1 ? null : auth.enterpriseId || null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const scenes = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const rows = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const dialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const editing = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const conflict = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const replacementLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const replacementOptions = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const notePolicies = ['optional', 'required', 'forbidden']
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ scene: null, status: null, keyword: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = reactive({ scene: 'quota_allocation', code: '', name_zh_cn: '', name_en: '', description: '', note_policy: 'optional', is_default: false, sort_order: 0, active: true, replacement_default_id: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const needsReplacement = computed(() => Boolean(editing.value?.is_default && (!form.active || !form.is_default)))

/** 处理 scopedParams 相关的页面状态与交互。 */
function scopedParams(extra = {}) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!auth.isAdmin) return extra
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const id = Number(enterpriseId.value)
  // 结束当前分支并向调用方传递结果或错误。
  return id ? { enterprise_id: id, ...extra } : null
}
/** 处理 sceneLabel 相关的页面状态与交互。 */
function sceneLabel(scene) { return translatedValue(t, 'operationReasons.scenes', scene) }
/** 处理 notePolicyLabel 相关的页面状态与交互。 */
function notePolicyLabel(value) { return translatedValue(t, 'operationReasons.notePolicies', value) }
/** 处理 statusLabel 相关的页面状态与交互。 */
function statusLabel(value) { return translatedValue(t, 'operationReasons.statuses', value) }

/** 处理 load 相关的页面状态与交互。 */
async function load() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = scopedParams()
  // 根据当前状态选择对应的界面或交互分支。
  if (!scope) { rows.value = []; page.total = 0; return }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await operationReasons.list({ ...scope, scene: filters.scene || undefined, status: filters.status || undefined, keyword: filters.keyword || undefined, page: page.page, per_page: page.pageSize })
    // 同步 rows.value 的阶段状态，使后续读取反映本次处理结果
    rows.value = result.items || []
    // 同步 page.total 的阶段状态，使后续读取反映本次处理结果
    page.total = Number(result.total || 0)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { loading.value = false }
}
/** 处理 search 相关的页面状态与交互。 */
function search() { page.page = 1; load() }
/** 处理 resetFilters 相关的页面状态与交互。 */
function resetFilters() { Object.assign(filters, { scene: null, status: null, keyword: '' }); page.page = 1; load() }
/** 处理 resetForm 相关的页面状态与交互。 */
function resetForm() {
  // 通过 Object.assign 完成 OperationReasonManagement 此阶段的边界操作
  Object.assign(form, { scene: 'quota_allocation', code: '', name_zh_cn: '', name_en: '', description: '', note_policy: 'optional', is_default: false, sort_order: 0, active: true, replacement_default_id: null })
  // 同步 replacementOptions.value 的阶段状态，使后续读取反映本次处理结果
  replacementOptions.value = []
  // 同步 conflict.value 的阶段状态，使后续读取反映本次处理结果
  conflict.value = false
}
/** 处理 openCreate 相关的页面状态与交互。 */
function openCreate() { editing.value = null; resetForm(); dialog.value = true }
/** 处理 openEdit 相关的页面状态与交互。 */
function openEdit(row) {
  // 同步 editing.value 的阶段状态，使后续读取反映本次处理结果
  editing.value = row
  // 通过 resetForm 完成 OperationReasonManagement 此阶段的边界操作
  resetForm()
  // 通过 Object.assign 完成 OperationReasonManagement 此阶段的边界操作
  Object.assign(form, { scene: row.scene, code: row.code, name_zh_cn: row.name_zh_cn, name_en: row.name_en || '', description: row.description || '', note_policy: row.note_policy, is_default: row.is_default, sort_order: Number(row.sort_order || 0), active: row.status === 'active' })
  // 同步 dialog.value 的阶段状态，使后续读取反映本次处理结果
  dialog.value = true
}
/** 处理 loadReplacementOptions 相关的页面状态与交互。 */
async function loadReplacementOptions() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!editing.value || !needsReplacement.value) { replacementOptions.value = []; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = scopedParams({ scene: editing.value.scene })
  // 根据当前状态选择对应的界面或交互分支。
  if (!scope) return
  // 同步 replacementLoading.value 的阶段状态，使后续读取反映本次处理结果
  replacementLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const items = await operationReasons.options(scope)
    // 同步 replacementOptions.value 的阶段状态，使后续读取反映本次处理结果
    replacementOptions.value = (items || []).filter(item => item.id !== editing.value.id)
    // 根据当前状态选择对应的界面或交互分支。
    if (!replacementOptions.value.some(item => item.id === form.replacement_default_id)) form.replacement_default_id = replacementOptions.value[0]?.id || null
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { replacementLoading.value = false }
}
/** 处理 validateForm 相关的页面状态与交互。 */
function validateForm() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const code = String(form.code || '').trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (!form.scene || !form.name_zh_cn.trim()) { ElMessage.warning(t('operationReasons.requiredFields')); return false }
  // 根据当前状态选择对应的界面或交互分支。
  if (!editing.value && !/^[A-Za-z][A-Za-z0-9_]{1,63}$/.test(code)) { ElMessage.warning(t('operationReasons.codeInvalid')); return false }
  // 根据当前状态选择对应的界面或交互分支。
  if (needsReplacement.value && !form.replacement_default_id) { ElMessage.warning(t('operationReasons.replacementRequired')); return false }
  // 结束当前分支并向调用方传递结果或错误。
  return true
}
/** 处理 isVersionConflict 相关的页面状态与交互。 */
function isVersionConflict(error) { return error?.response?.data?.data?.error_code === 'operation_reason_version_conflict' }
/** 处理 save 相关的页面状态与交互。 */
async function save() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!validateForm()) return
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 同步 conflict.value 的阶段状态，使后续读取反映本次处理结果
  conflict.value = false
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const mutable = { name_zh_cn: form.name_zh_cn, name_en: form.name_en || null, description: form.description || null, note_policy: form.note_policy, is_default: form.is_default, sort_order: Number(form.sort_order) }
    // 根据当前状态选择对应的界面或交互分支。
    if (editing.value) {
      // 通过 operationReasons.update 完成 OperationReasonManagement 此阶段的边界操作
      await operationReasons.update(editing.value.id, { ...mutable, expected_version: editing.value.version, status: form.active ? 'active' : 'inactive', ...(needsReplacement.value ? { replacement_default_id: Number(form.replacement_default_id) } : {}) }, scopedParams())
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 通过 operationReasons.create 完成 OperationReasonManagement 此阶段的边界操作
      await operationReasons.create({ ...mutable, scene: form.scene, code: form.code, ...(scopedParams() || {}) })
    }
    // 同步 dialog.value 的阶段状态，使后续读取反映本次处理结果
    dialog.value = false
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('common.success'))
    // 通过 load 完成 OperationReasonManagement 此阶段的边界操作
    await load()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (isVersionConflict(error)) conflict.value = true
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { saving.value = false }
}
/** 处理 reloadEditing 相关的页面状态与交互。 */
async function reloadEditing() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!editing.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = scopedParams({ scene: editing.value.scene, keyword: editing.value.code, page: 1, per_page: 100 })
  // 根据当前状态选择对应的界面或交互分支。
  if (!scope) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await operationReasons.list(scope)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const latest = (result.items || []).find(item => item.id === editing.value.id)
  // 根据当前状态选择对应的界面或交互分支。
  if (!latest) { dialog.value = false; await load(); return }
  // 通过 openEdit 完成 OperationReasonManagement 此阶段的边界操作
  openEdit(latest)
}
/** 处理 mutate 相关的页面状态与交互。 */
async function mutate(row, payload) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 operationReasons.update 完成 OperationReasonManagement 此阶段的边界操作
    await operationReasons.update(row.id, { expected_version: row.version, ...payload }, scopedParams())
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('common.success'))
    // 通过 load 完成 OperationReasonManagement 此阶段的边界操作
    await load()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (isVersionConflict(error)) { ElMessage.warning(t('operationReasons.versionConflict')); await load() }
  }
}
/** 处理 confirmAction 相关的页面状态与交互。 */
async function confirmAction(message, title) {
  // 统一处理异步操作失败和资源收尾。
  try { await ElMessageBox.confirm(message, title); return true } catch { return false }
}
/** 处理 toggleStatus 相关的页面状态与交互。 */
async function toggleStatus(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (row.status === 'active') {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const scope = scopedParams({ scene: row.scene })
    // 根据当前状态选择对应的界面或交互分支。
    if (!scope) return
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const activeOptions = await operationReasons.options(scope)
    // 根据当前状态选择对应的界面或交互分支。
    if ((activeOptions || []).length <= 1) { ElMessage.warning(t('operationReasons.lastActiveForbidden')); return }
    // 根据当前状态选择对应的界面或交互分支。
    if (row.is_default) { openEdit(row); form.active = false; await loadReplacementOptions(); return }
    // 根据当前状态选择对应的界面或交互分支。
    if (!await confirmAction(t('operationReasons.deactivateConfirm'), t('operationReasons.deactivate'))) return
    // 通过 mutate 完成 OperationReasonManagement 此阶段的边界操作
    await mutate(row, { status: 'inactive' })
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 通过 mutate 完成 OperationReasonManagement 此阶段的边界操作
  await mutate(row, { status: 'active' })
}
/** 处理 setDefault 相关的页面状态与交互。 */
async function setDefault(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!await confirmAction(t('operationReasons.setDefaultConfirm'), t('operationReasons.setDefault'))) return
  // 通过 mutate 完成 OperationReasonManagement 此阶段的边界操作
  await mutate(row, { is_default: true })
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(enterpriseId, () => { page.page = 1; load() })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch([() => dialog.value, needsReplacement], ([open, needed]) => { if (open && needed) loadReplacementOptions() })
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => { scenes.value = await operationReasons.scenes(); await load() })
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
:deep(.el-select), :deep(.el-input) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */
.form-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 0 16px; }
/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */
.span-2 { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-column: 1 / -1; }
/* 将下列呈现约束限定到 .dialog-alert，避免影响其他区域 */
.dialog-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .reason-code，避免影响其他区域 */
.reason-code { /* 固定此区域的 float 呈现规则，保持组件样式契约一致 */ float: right; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); }
</style>

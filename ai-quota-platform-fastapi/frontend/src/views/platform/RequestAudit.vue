<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界 --><PageContainer :title="t('contentSafety.requestAudit.title')" :description="t('contentSafety.requestAudit.note')">
    <!-- 用 RequestAuditRecording 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示；处理 refresh 事件 --><RequestAuditRecording v-if="auth.isAdmin" :value="recording" :loading="recordingLoading" :failed="recordingFailed" @refresh="loadRecording" />
    <!-- 集中管理此组输入的校验与提交边界；处理 submit 事件 --><el-form inline @submit.prevent="search">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 auth.isAdmin 时显示 --><el-form-item v-if="auth.isAdmin" :label="t('contentSafety.enterpriseId')">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 enterpriseId；处理 change 事件 --><LazyRemoteSelect v-model="enterpriseId" :load-options="enterpriseLookup" clearable :placeholder="t('contentSafety.requestAudit.allEnterprises')" @change="search" />
      </el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.requestAudit.entry')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.entry_id --><el-input v-model="filters.entry_id" clearable /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.requestAudit.request')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.request_id --><el-input v-model="filters.request_id" clearable /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.requestAudit.status')">
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.status --><el-select v-model="filters.status" clearable class="request-audit__status">
          <!-- 向所属选择控件声明一个可选值及其展示内容；按 status in statuses 重复渲染 --><el-option v-for="status in statuses" :key="status" :value="status" :label="t(`contentSafety.requestAudit.${status}`)" />
        </el-select>
      </el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 range --><el-date-picker v-model="range" type="datetimerange" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 auth.isAdmin 时显示 --><el-form-item v-if="auth.isAdmin"><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 filters.unidentified --><el-checkbox v-model="filters.unidentified">{{ t('contentSafety.requestAudit.unidentified') }}</el-checkbox></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button native-type="submit">{{ t('common.search') }}</el-button></el-form-item>
    </el-form>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；处理 row-click 事件 --><el-table v-loading="loading" :data="result.items" @row-click="showDetail">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" :label="t('contentSafety.requestAudit.entry')" min-width="180" show-overflow-tooltip />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="enterprise_id" :label="t('contentSafety.enterpriseId')" width="95" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="request_id" :label="t('contentSafety.requestAudit.request')" min-width="150" show-overflow-tooltip />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="request_model" :label="t('contentSafety.reviewUsage.model')" min-width="100" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.requestAudit.status')" min-width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ translatedValue(t, 'contentSafety.requestAudit', row.status) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.requestAudit.stage')" min-width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ translatedValue(t, 'contentSafety.requestAudit.stages', row.stage) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="http_status" label="HTTP" width="80" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="reason" :label="t('contentSafety.requestAudit.reason')" min-width="180" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('contentSafety.requestAudit.time')" min-width="180" />
    </el-table>
    <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 page；绑定 perPage；处理 change 事件 --><AppPagination v-model:page="page" v-model:page-size="perPage" :total="result.total || 0" @change="load" />
    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 detailOpen --><el-drawer v-model="detailOpen" :title="t('contentSafety.requestAudit.detail')" size="85%">
      <!-- 用 RequestAuditDetail 组织此区域的内容层级与展示边界；在 detail 时显示 --><RequestAuditDetail v-if="detail" :value="detail" />
    </el-drawer>
  </PageContainer>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { createRequestLifecycle } from '../../utils/requestLifecycle.js'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../../utils/display'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
// 复用 ../../api/requestAudit 的正式接口，避免在本模块复制其实现
import { requestAudit } from '../../api/requestAudit'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ./RequestAuditDetail.vue 的正式接口，避免在本模块复制其实现
import RequestAuditDetail from './RequestAuditDetail.vue'
// 复用 ./RequestAuditRecording.vue 的正式接口，避免在本模块复制其实现
import RequestAuditRecording from './RequestAuditRecording.vue'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 管理员的初始化归属不作为业务筛选默认值，其他角色仍限定本企业。
const enterpriseId = ref(auth.isAdmin && Number(auth.enterpriseId) === 1 ? null : auth.enterpriseId || null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ entry_id: '', request_id: '', status: '', unidentified: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const range = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = ref(1)
// 初始化或更新当前状态，供后续渲染和交互使用。
const perPage = ref(20)
// 初始化或更新当前状态，供后续渲染和交互使用。
const result = ref({ items: [] })
// 初始化或更新当前状态，供后续渲染和交互使用。
const detail = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailOpen = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const statuses = ['started', 'completed', 'rejected', 'failed', 'disconnected', 'indeterminate']
// 初始化或更新当前状态，供后续渲染和交互使用。
const lifecycle = createRequestLifecycle()
// 将 recording 纳入响应式状态，使界面跟随其变化更新
const recording = ref(null)
// 将 recordingLoading 纳入响应式状态，使界面跟随其变化更新
const recordingLoading = ref(false)
// 将 recordingFailed 纳入响应式状态，使界面跟随其变化更新
const recordingFailed = ref(false)

/** Independent optional panel: its failure must never block request investigation. */
async function loadRecording() {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (!auth.isAdmin) return
  // 同步 recordingLoading.value 的阶段状态，使后续读取反映本次处理结果
  recordingLoading.value = true
  // 同步 recordingFailed.value 的阶段状态，使后续读取反映本次处理结果
  recordingFailed.value = false
  // 通过 lifecycle.load 完成 RequestAudit 此阶段的边界操作
  await lifecycle.load('recording', () => requestAudit.recordingStatus(), {
    onSuccess: response => { recording.value = response },
    onError: () => { recording.value = null; recordingFailed.value = true },
    onFinally: () => { recordingLoading.value = false }
  })
}

/** Bind queries to the currently selected scope. */
function scope() { return enterpriseId.value ? { enterprise_id: Number(enterpriseId.value) } : {} }
/** Keep stale responses from a previously selected enterprise out of the view. */
async function load() {
  // 通过 lifecycle.begin 完成 RequestAudit 此阶段的边界操作
  lifecycle.begin('detail')
  // 同步 detailOpen.value 的阶段状态，使后续读取反映本次处理结果
  detailOpen.value = false
  // 同步 detail.value 的阶段状态，使后续读取反映本次处理结果
  detail.value = null
  // 同步 result.value 的阶段状态，使后续读取反映本次处理结果
  result.value = { items: [] }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 通过 lifecycle.load 完成 RequestAudit 此阶段的边界操作
  await lifecycle.load('list', () => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { ...scope(), page: page.value, per_page: perPage.value }
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const [key, value] of Object.entries(filters)) if (value) params[key] = value
    // 根据当前状态选择对应的界面或交互分支。
    if (range.value?.length === 2) {
      // 同步 params.start_at 的阶段状态，使后续读取反映本次处理结果
      params.start_at = range.value[0].toISOString()
      // 同步 params.end_at 的阶段状态，使后续读取反映本次处理结果
      params.end_at = range.value[1].toISOString()
    }
    // 结束当前分支并向调用方传递结果或错误。
    return requestAudit.list(params)
  }, {
    onSuccess: response => { result.value = response },
    onFinally: () => { loading.value = false },
    rethrow: true
  })
}
/** Open only the latest requested arrival detail. */
async function showDetail(row) {
  // 同步 detail.value 的阶段状态，使后续读取反映本次处理结果
  detail.value = null
  // 通过 lifecycle.load 完成 RequestAudit 此阶段的边界操作
  await lifecycle.load('detail', () => requestAudit.detail(row.id, scope()), {
    onSuccess: response => { detail.value = response; detailOpen.value = true },
    rethrow: true
  })
}
/** A changed filter starts again at the first page. */
function search() { page.value = 1; load() }
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(() => { load(); loadRecording() })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => lifecycle.reset())
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.request-audit__status { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 150px; }
</style>

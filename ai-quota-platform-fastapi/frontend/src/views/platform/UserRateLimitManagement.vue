<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer :title="t('rateLimits.title')" :subtitle="t('rateLimits.description')" :initial-loading="initialLoading" :error-message="errorMessage" @retry="fetchUsers">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button @click="router.push('/users')">
          {{ t('rateLimits.openUsers') }}
        </el-button>
    </template>

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="search-card">
      <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="16" align="middle">
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="8" :lg="7">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 searchKeyword；处理 keyup 事件 --><el-input
            v-model="searchKeyword"
            :placeholder="t('rateLimits.searchPlaceholder')"
            clearable
            @keyup.enter="fetchUsers"
          />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="6" :lg="4">
          <!-- 用 RoleSelect 组织此区域的内容层级与展示边界；绑定 filterRole --><RoleSelect v-model="filterRole" :placeholder="t('rateLimits.roleFilter')" />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界；在 authStore.isAdmin 时显示 --><el-col v-if="authStore.isAdmin" :xs="24" :sm="12" :md="7" :lg="5">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filterEnterprise --><LazyRemoteSelect
            v-model="filterEnterprise"
            :load-options="enterpriseLookup"
            :placeholder="t('rateLimits.enterpriseFilter')"
          />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="8" :lg="6">
          <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="fetchUsers" @reset="resetFilters" />
        </el-col>
      </el-row>
    </el-card>

    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
      class="limit-help"
      :title="t('rateLimits.zeroHint')"
      type="info"
      :closable="false"
      show-icon
    />

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card>
      <!-- 用 BatchToolbar 组织此区域的内容层级与展示边界 --><BatchToolbar :count="selectedUsers.length">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" size="small" @click="openBatchDialog">
          {{ t('rateLimits.batchAdjust') }}
        </el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button size="small" @click="resetSelectedLimits">
          {{ t('rateLimits.batchReset') }}
        </el-button>
      </BatchToolbar>

      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；处理 selection-change 事件 --><el-table
        ref="tableRef"
        :data="users"
        class="full-width"
        v-loading="loading"
        stripe
        row-key="id"
        @selection-change="selectedUsers = $event"
      >
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="selection" width="44" reserve-selection />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="username" :label="t('rateLimits.user')" min-width="150" show-overflow-tooltip>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <div class="user-cell">
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="user-name">{{ row.username }}</span>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="user-meta">ID {{ row.id }}{{ row.employee_no ? ` · ${row.employee_no}` : '' }}</span>
            </div>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('rateLimits.enterprise')" min-width="130" show-overflow-tooltip>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ enterpriseDisplayName(row, '-') }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('rateLimits.role')" width="150">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <RoleTag :role="row.role" />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.status')" width="100">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <BooleanStatusTag :active="row.is_active" inactive-type="info" />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('rateLimits.requestsPerMinute')" min-width="180">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <!-- 原样保留负号和空值，提交时明确拒绝，不能静默改写为其他额度。 -->
            <el-input
              v-model="draftFor(row).requests_per_minute"
              inputmode="numeric"
              class="limit-input"
            />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('rateLimits.maxConcurrency')" min-width="170">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <!-- 并发限制与 RPM 使用相同的显式非负整数校验。 -->
            <el-input
              v-model="draftFor(row).max_concurrency"
              inputmode="numeric"
              class="limit-input"
            />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="100" fixed="right">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button type="primary" link :loading="savingIds.has(row.id)" @click.stop="saveRow(row)">
              {{ t('common.save') }}
            </el-button>
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table>

      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 currentPage；绑定 pageSize；处理 change 事件 --><AppPagination
        v-model:page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50]"
        :total="total"
        @change="fetchUsers"
      />
    </el-card>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 batchDialogVisible --><el-dialog v-model="batchDialogVisible" :title="t('rateLimits.batchDialogTitle')" width="520px">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
        class="dialog-help"
        :title="t('rateLimits.batchDialogHint', { count: selectedUsers.length })"
        type="info"
        :closable="false"
        show-icon
      />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form :model="batchForm" label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item>
          <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 batchForm.applyRequests --><el-checkbox v-model="batchForm.applyRequests">
            {{ t('rateLimits.requestsPerMinute') }}
          </el-checkbox>
          <!-- 批量输入也保留原文，禁止负数在失焦时被自动纠正。 -->
          <el-input
            v-if="batchForm.applyRequests"
            v-model="batchForm.requests_per_minute"
            inputmode="numeric"
            class="full-width"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item>
          <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 batchForm.applyConcurrency --><el-checkbox v-model="batchForm.applyConcurrency">
            {{ t('rateLimits.maxConcurrency') }}
          </el-checkbox>
          <!-- 只对已勾选字段进行提交校验，未勾选字段保持原值。 -->
          <el-input
            v-if="batchForm.applyConcurrency"
            v-model="batchForm.max_concurrency"
            inputmode="numeric"
            class="full-width"
          />
        </el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <span class="dialog-footer">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="batchDialogVisible = false">{{ t('common.cancel') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="batchSubmitting" @click="submitBatchUpdate">
            {{ t('rateLimits.applyBatch') }}
          </el-button>
        </span>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
/**
 * 用户限流：列表查看/编辑单用户 RPM/并发，并支持批量下发。
 * 依赖 /users 与 /users/limits/batch。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { onMounted, reactive, ref } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/request 的正式接口，避免在本模块复制其实现
import request from '../../utils/request'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'
// 限流校验独立于共享数值控件，避免其字符清洗改变用户提交意图。
import { validRateLimitInput } from '../../utils/rateLimitInput.js'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/BatchToolbar.vue 的正式接口，避免在本模块复制其实现
import BatchToolbar from '../../components/common/BatchToolbar.vue'
// 复用 ../../components/common/BooleanStatusTag.vue 的正式接口，避免在本模块复制其实现
import BooleanStatusTag from '../../components/common/BooleanStatusTag.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/RoleSelect.vue 的正式接口，避免在本模块复制其实现
import RoleSelect from '../../components/common/RoleSelect.vue'
// 复用 ../../components/common/RoleTag.vue 的正式接口，避免在本模块复制其实现
import RoleTag from '../../components/common/RoleTag.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../composables/useUserList 的正式接口，避免在本模块复制其实现
import { useUserList } from '../../composables/useUserList'

// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// 初始化或更新当前状态，供后续渲染和交互使用。
const tableRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedUsers = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const savingIds = reactive(new Set())
// 初始化或更新当前状态，供后续渲染和交互使用。
const drafts = ref({})
// 初始化或更新当前状态，供后续渲染和交互使用。
const {
  users, loading, initialLoading, errorMessage,
  currentPage, pageSize, total,
  searchKeyword, filterRole, filterEnterprise,
  // 执行当前页面逻辑，保持状态变化可追踪。
  fetchUsers, resetFilters
} = useUserList({
  t,
  // 把用户列表的限流字段投影到批量编辑草稿，保持每个用户的初始值可回显。
  onLoaded(items) {
    // 同步 drafts.value 的阶段状态，使后续读取反映本次处理结果
    drafts.value = Object.fromEntries(items.map((user) => [user.id, {
      requests_per_minute: Number(user.requests_per_minute || 0),
      max_concurrency: Number(user.max_concurrency || 0)
    }]))
    // 同步 selectedUsers.value 的阶段状态，使后续读取反映本次处理结果
    selectedUsers.value = []
    // 通过 tableRef.value?.clearSelection 完成 UserRateLimitManagement 此阶段的边界操作
    tableRef.value?.clearSelection()
  }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const batchDialogVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const batchSubmitting = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const batchForm = reactive({
  applyRequests: true,
  requests_per_minute: 0,
  applyConcurrency: true,
  max_concurrency: 0
})

/** 处理 draftFor 相关的页面状态与交互。 */
const draftFor = (user) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!drafts.value[user.id]) {
    // 同步 drafts.value[user.id] 的阶段状态，使后续读取反映本次处理结果
    drafts.value[user.id] = {
      requests_per_minute: Number(user.requests_per_minute || 0),
      max_concurrency: Number(user.max_concurrency || 0)
    }
  }
  // 结束当前分支并向调用方传递结果或错误。
  return drafts.value[user.id]
}

/** 校验所选限流字段并给出明确的允许范围，保持原始输入供用户更正。 */
const validateLimits = (values, applyRequests = true, applyConcurrency = true) => {
  // 每个字段上限沿用既有接口约束；空输入不能当成不限。
  const fields = [
    [applyRequests, 'requests_per_minute', 'rateLimits.requestsPerMinute', 1000000],
    [applyConcurrency, 'max_concurrency', 'rateLimits.maxConcurrency', 100000]
  ]
  // 逐项处理 fields，限定本轮处理的输入范围
  for (const [apply, field, label, maximum] of fields) {
    // 只拦截本次准备提交的字段，不更改未勾选的批量配置。
    if (apply && !validRateLimitInput(values[field], maximum)) {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(t('rateLimits.invalidValue', { field: t(label), maximum }))
      // 将 此分支约定的值 交还调用方，结束本次处理路径
      return false
    }
  }
  // 将 此分支约定的值 交还调用方，结束本次处理路径
  return true
}

/** 处理 saveRow 相关的页面状态与交互。 */
const saveRow = async (user) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const draft = draftFor(user)
  // 先校验原始输入再发请求；显式 0 为不限，空值和负值不能提交。
  if (!validateLimits(draft)) return
  // 通过 savingIds.add 完成 UserRateLimitManagement 此阶段的边界操作
  savingIds.add(user.id)
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.patch(`/users/${user.id}/limits`, {
      requests_per_minute: Number(draft.requests_per_minute),
      max_concurrency: Number(draft.max_concurrency)
    })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 user.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
      user.requests_per_minute = res.data.requests_per_minute
      // 同步 user.max_concurrency 的阶段状态，使后续读取反映本次处理结果
      user.max_concurrency = res.data.max_concurrency
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('rateLimits.saved'))
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // Axios already displays the translated API error; this keeps the row action
    // from leaving an unhandled rejection in the browser console.
    console.error('保存用户限流配置失败:', error)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 通过 savingIds.delete 完成 UserRateLimitManagement 此阶段的边界操作
    savingIds.delete(user.id)
  }
}

/** 打开批量限流配置对话框并重置其默认表单。 */
const openBatchDialog = () => {
  // 同步 batchForm.applyRequests 的阶段状态，使后续读取反映本次处理结果
  batchForm.applyRequests = true
  // 同步 batchForm.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
  batchForm.requests_per_minute = 0
  // 同步 batchForm.applyConcurrency 的阶段状态，使后续读取反映本次处理结果
  batchForm.applyConcurrency = true
  // 同步 batchForm.max_concurrency 的阶段状态，使后续读取反映本次处理结果
  batchForm.max_concurrency = 0
  // 同步 batchDialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  batchDialogVisible.value = true
}

/** 处理 submitBatchUpdate 相关的页面状态与交互。 */
const submitBatchUpdate = async () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!batchForm.applyRequests && !batchForm.applyConcurrency) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(t('rateLimits.selectAtLeastOne'))
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 批量保存同样在确认框与请求之前拦截无效值。
  if (!validateLimits(batchForm, batchForm.applyRequests, batchForm.applyConcurrency)) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const userIds = selectedUsers.value.map((user) => user.id)
  // 同步 batchSubmitting.value 的阶段状态，使后续读取反映本次处理结果
  batchSubmitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(
      t('rateLimits.batchConfirm', { count: userIds.length }),
      t('common.hint'),
      { type: 'warning' }
    )
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const payload = { user_ids: userIds }
    // 根据当前状态选择对应的界面或交互分支。
    if (batchForm.applyRequests) payload.requests_per_minute = Number(batchForm.requests_per_minute)
    // 根据当前状态选择对应的界面或交互分支。
    if (batchForm.applyConcurrency) payload.max_concurrency = Number(batchForm.max_concurrency)
    // 通过 request.post 完成 UserRateLimitManagement 此阶段的边界操作
    await request.post('/users/limits/batch', payload)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('rateLimits.batchSaved', { count: userIds.length }))
    // 同步 batchDialogVisible.value 的阶段状态，使后续读取反映本次处理结果
    batchDialogVisible.value = false
    // 执行当前页面逻辑，保持状态变化可追踪。
    await fetchUsers()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (error !== 'cancel') console.error('批量保存用户限流配置失败:', error)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 batchSubmitting.value 的阶段状态，使后续读取反映本次处理结果
    batchSubmitting.value = false
  }
}

/** 处理 resetSelectedLimits 相关的页面状态与交互。 */
const resetSelectedLimits = async () => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const userIds = selectedUsers.value.map((user) => user.id)
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(
      t('rateLimits.resetConfirm', { count: userIds.length }),
      t('common.hint'),
      { type: 'warning' }
    )
    // 通过 request.post 完成 UserRateLimitManagement 此阶段的边界操作
    await request.post('/users/limits/batch', {
      user_ids: userIds,
      requests_per_minute: 0,
      max_concurrency: 0
    })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('rateLimits.batchResetDone'))
    // 执行当前页面逻辑，保持状态变化可追踪。
    await fetchUsers()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (error !== 'cancel') console.error('批量重置用户限流配置失败:', error)
  }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(fetchUsers)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.limit-help { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .limit-input，避免影响其他区域 */
.limit-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 150px; }
/* 将下列呈现约束限定到 .user-cell，避免影响其他区域 */
.user-cell { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-direction: column; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 2px; }
/* 将下列呈现约束限定到 .user-name，避免影响其他区域 */
.user-name { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-primary); }
/* 将下列呈现约束限定到 .user-meta，避免影响其他区域 */
.user-meta { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: var(--font-xs); }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 720px) {
  /* 将下列呈现约束限定到 .limit-input，避免影响其他区域 */
  .limit-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 130px; }
}
</style>

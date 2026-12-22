<template>
  <!--
    ============================================
    操作历史页面
    ============================================
    功能：
       1. 展示所有管理操作的历史记录
       2. 支持按操作类型、操作人、时间范围筛选
       3. 可查看每次操作的变更前后对比（diff）
       4. 分页展示，支持调整每页条数
    使用者：系统管理员、企业主账号
  -->
  <PageContainer :title="t('operationHistory.title')">

    <!-- 搜索和筛选栏：按操作类型、操作人、日期范围筛选 -->
    <el-card class="search-card">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form :inline="true" :model="filters" class="filter-form">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationHistory.actionType')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.action --><el-select v-model="filters.action" clearable filterable :placeholder="t('operationHistory.all')">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 action in AUDIT_ACTIONS 重复渲染 --><el-option v-for="action in AUDIT_ACTIONS" :key="action" :label="getActionLabel(action)" :value="action" />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationHistory.operator')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.user_id --><LazyRemoteSelect v-model="filters.user_id" :load-options="userLookup" :selected-options="userOptions" label-key="username" value-key="id" :placeholder="t('operationHistory.all')" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 authStore.isAdmin 时显示 --><el-form-item v-if="authStore.isAdmin" :label="t('operationHistory.enterprise')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.enterprise_id --><LazyRemoteSelect v-model="filters.enterprise_id" :load-options="enterpriseLookup" :selected-options="enterpriseOptions" label-key="name" value-key="id" :placeholder="t('operationHistory.all')" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('operationHistory.timeRange')">
          <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 filters.dateRange --><el-date-picker
            v-model="filters.dateRange"
            type="datetimerange"
            range-separator="-"
            :default-time="dateTimeRangeDefaultTime"
            :start-placeholder="t('operationHistory.startDate')"
            :end-placeholder="t('operationHistory.endDate')"
            value-format="YYYY-MM-DDTHH:mm:ssZ"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item>
          <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="pagination.page = 1; fetchData()" @reset="resetFilters" />
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 数据表格：展示操作历史列表 -->
    <el-card>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="tableData" v-loading="loading" stripe class="full-width">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('operationHistory.operationTime')" width="180">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <DateTimeText :value="row.created_at" />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="username" :label="t('operationHistory.operator')" width="120" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('operationHistory.enterprise')" width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ enterpriseDisplayName(row, '-') }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="action" :label="t('operationHistory.actionType')" min-width="200" show-overflow-tooltip>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-tag :type="getActionType(row.action)">{{ getActionLabel(row.action) }}</el-tag>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="resource_type" :label="t('operationHistory.resourceType')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ getResourceTypeLabel(row.resource_type) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="comment" :label="t('operationHistory.comment')" min-width="200" show-overflow-tooltip />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="ip_address" :label="t('operationHistory.ipAddress')" width="150" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('operationHistory.action')" width="120">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button type="primary" link @click="showDiff(row)">{{ t('operationHistory.compare') }}</el-button>
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table>

      <!-- 分页 -->
      <AppPagination
        v-model:page="pagination.page"
        v-model:page-size="pagination.per_page"
        :total="pagination.total"
        :page-sizes="[10, 20, 50, 100]"
        @change="fetchData"
      />
    </el-card>

    <!-- 对比弹窗：展示操作变更前后的差异 -->
    <el-dialog v-model="diffDialogVisible" :title="t('operationHistory.compareTitle')" width="80%">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="diff-container">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="diff-panel">
          <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ t('operationHistory.before') }}</h4>
          <!-- 用 JsonPreview 组织此区域的内容层级与展示边界 --><JsonPreview :value="diffData.before" />
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="diff-panel">
          <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ t('operationHistory.after') }}</h4>
          <!-- 用 JsonPreview 组织此区域的内容层级与展示边界 --><JsonPreview :value="diffData.after" />
        </div>
      </div>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="diff-result">
        <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ t('operationHistory.difference') }}</h4>
        <!-- 用 JsonPreview 组织此区域的内容层级与展示边界 --><JsonPreview :value="diffData.diff" />
      </div>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
/**
 * 操作历史页面逻辑。
 *
 * 功能说明：
 * 操作历史记录所有管理操作（额度分配、用户管理、配置修改等），
 * 包括操作人、操作时间、操作类型、资源类型、操作注释和IP地址。
 * 支持查看每次操作的变更前后对比（diff），方便追溯问题。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, onMounted } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 @/utils/request 的正式接口，避免在本模块复制其实现
import request from '@/utils/request'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/JsonPreview.vue 的正式接口，避免在本模块复制其实现
import JsonPreview from '../../components/common/JsonPreview.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/auditDisplay 的正式接口，避免在本模块复制其实现
import { AUDIT_ACTIONS, auditActionLabel, auditActionType, auditResourceLabel } from '../../utils/auditDisplay'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { createDateTimeRangeDefaultTime, createTodayDateTimeRange, inclusiveDateTimeParams } from '../../utils/dateTime'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// ============================================================
// 响应式状态
// ============================================================
const loading = ref(false)            // 加载状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const tableData = ref([])             // 操作历史列表
// 初始化或更新当前状态，供后续渲染和交互使用。
const pagination = ref({ page: 1, per_page: 20, total: 0 })  // 分页配置
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = ref({ action: '', user_id: null, enterprise_id: null, dateRange: createTodayDateTimeRange({ includeOffset: true }) })  // 筛选条件
// 初始化或更新当前状态，供后续渲染和交互使用。
const dateTimeRangeDefaultTime = createDateTimeRangeDefaultTime()
// 初始化或更新当前状态，供后续渲染和交互使用。
const diffDialogVisible = ref(false)  // 对比弹窗显示状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const diffData = ref({ before: {}, after: {}, diff: {} })  // 对比数据
// 初始化或更新当前状态，供后续渲染和交互使用。
const userOptions = ref([])           // 用户列表（筛选下拉用）
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseOptions = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const userLookup = createLookupLoader('users')

// ============================================================
// 工具函数
// ============================================================
/** 将操作类型代码映射为中文标签 */
const getActionLabel = (action) => auditActionLabel(t, action, 'operationHistory')

/** 将操作类型映射为 Element Plus Tag 样式 */
const getActionType = auditActionType
// 初始化或更新当前状态，供后续渲染和交互使用。
const getResourceTypeLabel = (type) => auditResourceLabel(t, type)

// ============================================================
// 数据获取
// ============================================================
/**
 * 获取操作历史列表。
 * 支持多条件组合筛选（操作类型、操作人、日期范围），
 * 筛选参数为空时不传给后端以减少无效查询。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
let listVersion = 0
const fetchData = async () => {
  const version = ++listVersion
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = {
      page: pagination.value.page,
      per_page: pagination.value.per_page,
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (filters.value.action) params.action = filters.value.action
    // 根据当前状态选择对应的界面或交互分支。
    if (filters.value.user_id) params.user_id = filters.value.user_id
    // 根据当前状态选择对应的界面或交互分支。
    if (authStore.isAdmin && filters.value.enterprise_id) params.enterprise_id = filters.value.enterprise_id
    // 根据当前状态选择对应的界面或交互分支。
    Object.assign(params, inclusiveDateTimeParams(filters.value.dateRange))
    const res = await request.get('/operation-history', { params })
    if (listVersion !== version) return
    if (!Array.isArray(res?.items) || !Number.isInteger(res.total) ||
      !Number.isInteger(res.page) || !Number.isInteger(res.per_page)) throw new Error('Invalid page')
    tableData.value = res.items
    pagination.value = { page: res.page, per_page: res.per_page, total: res.total }
  } catch (error) {
    // 通过 console.error 输出此处的诊断或检查结果
    if (listVersion !== version) return
    tableData.value = []
    pagination.value.total = 0
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(t('operationHistory.loadFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    if (version === listVersion) loading.value = false
  }
}

/** 重置所有筛选条件并重新拉取数据 */
const resetFilters = () => {
  // 同步 filters.value 的阶段状态，使后续读取反映本次处理结果
  filters.value = { action: '', user_id: null, enterprise_id: null, dateRange: createTodayDateTimeRange({ includeOffset: true }) }
  // 同步 pagination.value.page 的阶段状态，使后续读取反映本次处理结果
  pagination.value.page = 1
  // 执行当前页面逻辑，保持状态变化可追踪。
  fetchData()
}

/**
 * 显示操作对比弹窗。
 * 根据操作记录ID获取变更前后的差异数据。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const showDiff = async (row) => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.get(`/operation-history/${row.id}/diff`)
    // 根据当前状态选择对应的界面或交互分支。
    if (res?.comparable === false) return ElMessage.info(t('operationHistory.noPrevious'))
    if (res?.comparable !== true || !Array.isArray(res.diff)) throw new Error('Invalid comparison')
    diffData.value = res
    diffDialogVisible.value = true
  } catch (error) {
    // 通过 console.error 输出此处的诊断或检查结果
    console.error('获取对比数据失败:', error)
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(t('operationHistory.diffFailed'))
  }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(() => {
  // 执行当前页面逻辑，保持状态变化可追踪。
  fetchData()
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.filter-form {
  /* 固定此区域的 --filter-select-width 呈现规则，保持组件样式契约一致 */
  --filter-select-width: 180px;
  /* 固定此区域的 --filter-date-width 呈现规则，保持组件样式契约一致 */
  --filter-date-width: 400px;
}

/* 将下列呈现约束限定到 .diff-container，避免影响其他区域 */

.diff-container {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 20px;
}

/* 将下列呈现约束限定到 .diff-panel，避免影响其他区域 */

.diff-panel {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex: 1;
}

/* 将下列呈现约束限定到 .diff-result，避免影响其他区域 */

.diff-result {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 20px;
}

</style>

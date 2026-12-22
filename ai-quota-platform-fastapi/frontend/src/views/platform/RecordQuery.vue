<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer layout="record-query" title="运行记录" :error-message="errorMessage" @retry="load">
    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 activeResource；处理 tab-change 事件 --><el-tabs v-model="activeResource" type="card" class="record-tabs" @tab-change="handleResourceChange">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；按 resource in recordResources 重复渲染 --><el-tab-pane
        v-for="resource in recordResources"
        :key="resource.value"
        :label="resource.label"
        :name="resource.value"
      />
    </el-tabs>

    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
      :title="current.description"
      type="info"
      :closable="false"
      show-icon
      class="resource-help"
    />

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" class="filter-card">
      <!-- 集中管理此组输入的校验与提交边界；处理 submit 事件 --><el-form inline class="filter-form" @submit.prevent>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 auth.isAdmin 时显示 --><el-form-item v-if="auth.isAdmin" label="所属企业">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.enterprise_id --><LazyRemoteSelect
            v-model="filters.enterprise_id"
            :load-options="enterpriseLoader"
            placeholder="全部企业"
            class="enterprise-filter"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="关键词">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.keyword；处理 keyup 事件 --><el-input
            v-model="filters.keyword"
            clearable
            placeholder="邮箱、事件标识、模型或错误码"
            @keyup.enter="search"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 current.statusOptions?.length 时显示 --><el-form-item v-if="current.statusOptions?.length" :label="current.statusLabel">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.status --><el-select v-model="filters.status" clearable placeholder="全部状态">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 option in current.statusOptions 重复渲染 --><el-option
              v-for="option in current.statusOptions"
              :key="option.value"
              :label="option.label"
              :value="option.value"
            />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="时间范围">
          <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 filters.dateRange --><el-date-picker
            v-model="filters.dateRange"
            type="datetimerange"
            :default-time="dateTimeRangeDefaultTime"
            start-placeholder="开始时间"
            end-placeholder="结束时间"
            range-separator="至"
            value-format="YYYY-MM-DDTHH:mm:ssZ"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item>
          <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions search-label="查询" reset-label="重置" :loading="loading" @search="search" @reset="reset">
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" @click="load">刷新</el-button>
          </FilterActions>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="loading" :data="rows" border class="record-table">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；按 column in current.columns 重复渲染 --><el-table-column
        v-for="column in current.columns"
        :key="column.key"
        :prop="column.key"
        :label="column.label"
        :width="column.width"
        :min-width="column.minWidth"
        show-overflow-tooltip
      >
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-tag
            v-if="column.type === 'status' && row[column.key]"
            :type="statusType(row[column.key])"
            effect="plain"
          >
            {{ statusLabel(row[column.key]) }}
          </el-tag>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ cellValue(row, column) }}</span>
        </template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column label="操作" width="82" fixed="right">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-button link type="primary" @click="openDetails(row)">详情</el-button>
        </template>
      </el-table-column>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
    </el-table>

    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="pagination-wrap">
      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 pagination.page；绑定 pagination.pageSize；处理 size-change 事件；处理 change 事件 --><AppPagination
        v-model:page="pagination.page"
        v-model:page-size="pagination.pageSize"
        :total="pagination.total"
        :page-sizes="[20, 50, 100]"
        @size-change="pagination.page = 1"
        @change="load"
      />
    </div>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 detailsVisible --><el-dialog v-model="detailsVisible" :title="`${current.label}详情`" width="min(860px, 92vw)">
      <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界；按 entry in detailEntries 重复渲染 --><el-descriptions-item
          v-for="entry in detailEntries"
          :key="entry.key"
          :label="entry.label"
          :span="entry.span"
        >
          <!-- 用 JsonPreview 组织此区域的内容层级与展示边界；在 entry.object 时显示 --><JsonPreview v-if="entry.object" :value="entry.value" />
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ entry.value }}</span>
        </el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
/**
 * 记录查询：按 recordQuerySchemas 切换离职记录 / 身份绑定 / Agent 身份。
 * 列渲染类型由 schema 决定；企业列走 enterpriseDisplayName。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Refresh } from '@element-plus/icons-vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../api/management 的正式接口，避免在本模块复制其实现
import { management } from '../../api/management'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/JsonPreview.vue 的正式接口，避免在本模块复制其实现
import JsonPreview from '../../components/common/JsonPreview.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ./recordQuerySchemas 的正式接口，避免在本模块复制其实现
import { recordResources } from './recordQuerySchemas'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { createDateTimeRangeDefaultTime, createTodayDateTimeRange, formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { formatDisplayValue, formatJson } from '../../utils/display'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeResource = ref(recordResources[0].value)
// 初始化或更新当前状态，供后续渲染和交互使用。
const rows = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailsVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailRow = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseOptions = ref({})
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({
  enterprise_id: null,
  keyword: '',
  status: '',
  dateRange: createTodayDateTimeRange()
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const dateTimeRangeDefaultTime = createDateTimeRangeDefaultTime()
// 初始化或更新当前状态，供后续渲染和交互使用。
const pagination = reactive({ page: 1, pageSize: 20, total: 0 })

// 依赖当前资源：决定列、状态筛选项和说明
const current = computed(() => recordResources.find((item) => item.value === activeResource.value) || recordResources[0])
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailEntries = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!detailRow.value) return []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const columns = Object.fromEntries(current.value.columns.map((column) => [column.key, column]))
  // 结束当前分支并向调用方传递结果或错误。
  return Object.entries(detailRow.value)
    .filter(([key]) => !['credential_hash', 'pepper_key_id'].includes(key))
    .map(([key, value]) => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const object = value !== null && typeof value === 'object'
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const isEnterprise = key === 'enterprise_id'
      // 结束当前分支并向调用方传递结果或错误。
      return {
        key,
        label: isEnterprise ? '所属企业' : (columns[key]?.label || detailLabel(key)),
        value: isEnterprise
          ? enterpriseName(detailRow.value, value)
          : (columns[key]?.type === 'datetime' ? formatDateTime(value) : (object ? formatJson(value) : display(value))),
        object,
        span: object ? 2 : 1
      }
    })
})

/** 处理 cacheEnterprises 相关的页面状态与交互。 */
function cacheEnterprises(items = []) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const next = { ...enterpriseOptions.value }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const item of items) next[String(item.value)] = item
  // 同步 enterpriseOptions.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseOptions.value = next
}

/** 处理 enterpriseLoader 相关的页面状态与交互。 */
async function enterpriseLoader(params) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await enterpriseLookup(params)
  // 通过 cacheEnterprises 完成 RecordQuery 此阶段的边界操作
  cacheEnterprises(result.items)
  // 结束当前分支并向调用方传递结果或错误。
  return result
}

/** 处理 params 相关的页面状态与交互。 */
function params() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = {
    page: pagination.page,
    per_page: pagination.pageSize
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (filters.enterprise_id) result.enterprise_id = filters.enterprise_id
  // 根据当前状态选择对应的界面或交互分支。
  if (filters.keyword.trim()) result.keyword = filters.keyword.trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (filters.status) result.status = filters.status
  // 根据当前状态选择对应的界面或交互分支。
  if (filters.dateRange?.length === 2) {
    // 同步 result.start_at 的阶段状态，使后续读取反映本次处理结果
    result.start_at = filters.dateRange[0]
    // 同步 result.end_at 的阶段状态，使后续读取反映本次处理结果
    result.end_at = filters.dateRange[1]
  }
  // 结束当前分支并向调用方传递结果或错误。
  return result
}

/** 处理 load 相关的页面状态与交互。 */
async function load() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await management.list(activeResource.value, params())
    // 同步 rows.value 的阶段状态，使后续读取反映本次处理结果
    rows.value = result.items || []
    // 同步 pagination.total 的阶段状态，使后续读取反映本次处理结果
    pagination.total = Number(result.total ?? rows.value.length)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = getErrorMessage(error, '运行记录加载失败')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** 处理 search 相关的页面状态与交互。 */
function search() {
  // 同步 pagination.page 的阶段状态，使后续读取反映本次处理结果
  pagination.page = 1
  // 通过 load 完成 RecordQuery 此阶段的边界操作
  load()
}

/** 处理 reset 相关的页面状态与交互。 */
function reset() {
  // 同步 filters.keyword 的阶段状态，使后续读取反映本次处理结果
  filters.keyword = ''
  // 同步 filters.status 的阶段状态，使后续读取反映本次处理结果
  filters.status = ''
  // 同步 filters.dateRange 的阶段状态，使后续读取反映本次处理结果
  filters.dateRange = createTodayDateTimeRange()
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin) filters.enterprise_id = null
  // 同步 pagination.page 的阶段状态，使后续读取反映本次处理结果
  pagination.page = 1
  // 通过 load 完成 RecordQuery 此阶段的边界操作
  load()
}

/** 处理 handleResourceChange 相关的页面状态与交互。 */
function handleResourceChange() {
  // 同步 filters.keyword 的阶段状态，使后续读取反映本次处理结果
  filters.keyword = ''
  // 同步 filters.status 的阶段状态，使后续读取反映本次处理结果
  filters.status = ''
  // 同步 filters.dateRange 的阶段状态，使后续读取反映本次处理结果
  filters.dateRange = createTodayDateTimeRange()
  // 同步 pagination.page 的阶段状态，使后续读取反映本次处理结果
  pagination.page = 1
  // 通过 load 完成 RecordQuery 此阶段的边界操作
  load()
}

/** 处理 display 相关的页面状态与交互。 */
const display = (value) => typeof value === 'object' && value !== null ? formatJson(value) : formatDisplayValue(value)

/** 处理 cellValue 相关的页面状态与交互。 */
function cellValue(row, column) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const value = row[column.key]
  // 根据当前状态选择对应的界面或交互分支。
  if (column.type === 'datetime') return formatDateTime(value)
  // 根据当前状态选择对应的界面或交互分支。
  if (column.type === 'enterprise') {
    // 结束当前分支并向调用方传递结果或错误。
    return enterpriseOptions.value[String(value)]?.label || enterpriseName(row, value)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return display(value)
}

/** 处理 enterpriseName 相关的页面状态与交互。 */
function enterpriseName(row, enterpriseId) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const ownEnterpriseName = (
    enterpriseId != null
    && auth.enterpriseId != null
    && String(enterpriseId) === String(auth.enterpriseId)
  ) ? auth.enterpriseName : ''
  // 结束当前分支并向调用方传递结果或错误。
  return enterpriseDisplayName({
    ...row,
    enterprise_id: enterpriseId,
    enterprise_name: row?.enterprise_name || ownEnterpriseName
  }, '-')
}

/** 处理 statusType 相关的页面状态与交互。 */
function statusType(value) {
  // 根据当前状态选择对应的界面或交互分支。
  if (['success', 'sent', 'active', 'allow', 'resolved'].includes(value)) return 'success'
  // 根据当前状态选择对应的界面或交互分支。
  if (['failed', 'error', 'block', 'critical', 'revoked'].includes(value)) return 'danger'
  // 根据当前状态选择对应的界面或交互分支。
  // OA 排空已经停用账号，仍需等结算完成；用警告色提示尚未完成。
  if (['pending', 'claimed', 'draining', 'warning', 'mask', 'expired'].includes(value)) return 'warning'
  // 结束当前分支并向调用方传递结果或错误。
  return 'info'
}

/** 处理 statusLabel 相关的页面状态与交互。 */
function statusLabel(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const labels = {
    pending: '待发送',
    claimed: '处理中',
    sent: '已发送',
    failed: '失败',
    suppressed: '已抑制',
    success: '成功',
    // 离职处理中状态与最终成功分开显示。
    draining: '等待结算',
    user_not_found: '用户不存在',
    already_disabled: '已停用',
    error: '异常',
    block: '阻止',
    mask: '脱敏',
    log: '记录',
    allow: '放行',
    active: '启用',
    disabled: '停用',
    expired: '已过期',
    revoked: '已撤销',
    info: '提示',
    warning: '警告',
    critical: '严重'
  }
  // 结束当前分支并向调用方传递结果或错误。
  return labels[value] || value
}

/** 处理 detailLabel 相关的页面状态与交互。 */
function detailLabel(key) {
  // 结束当前分支并向调用方传递结果或错误。
  return key
    .replace(/_id$/, '编号')
    .replace(/_/g, ' ')
}

/** 处理 openDetails 相关的页面状态与交互。 */
function openDetails(row) {
  // 同步 detailRow.value 的阶段状态，使后续读取反映本次处理结果
  detailRow.value = row
  // 同步 detailsVisible.value 的阶段状态，使后续读取反映本次处理结果
  detailsVisible.value = true
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin) {
    // 统一处理异步操作失败和资源收尾。
    try {
      // 通过 enterpriseLoader 完成 RecordQuery 此阶段的边界操作
      await enterpriseLoader({ page: 1, pageSize: 100 })
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 企业名称加载失败不影响记录本身的查询。
    }
  }
  // 通过 load 完成 RecordQuery 此阶段的边界操作
  await load()
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.record-query {
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 20px;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-width: 0;
}

/* 将下列呈现约束限定到 .record-tabs，避免影响其他区域 */

.record-tabs {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 16px;
}

/* 将下列呈现约束限定到 .resource-help, .filter-card，避免影响其他区域 */

.resource-help,
.filter-card {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 14px;
}

/* 将下列呈现约束限定到 .filter-form，避免影响其他区域 */

.filter-form {
  /* 固定此区域的 --filter-enterprise-width 呈现规则，保持组件样式契约一致 */
  --filter-enterprise-width: 260px;
  /* 固定此区域的 --filter-input-width 呈现规则，保持组件样式契约一致 */
  --filter-input-width: 240px;
  /* 固定此区域的 --filter-select-width 呈现规则，保持组件样式契约一致 */
  --filter-select-width: 150px;
  /* 固定此区域的 --filter-date-width 呈现规则，保持组件样式契约一致 */
  --filter-date-width: 400px;
}

/* 将下列呈现约束限定到 .record-table，避免影响其他区域 */

.record-table {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
}

/* 将下列呈现约束限定到 .pagination-wrap，避免影响其他区域 */

.pagination-wrap {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: flex-end;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding-top: 16px;
}

/* 把下列样式限定在 @media 声明的作用范围内 */

@media (max-width: 900px) {
  /* 将下列呈现约束限定到 .record-query，避免影响其他区域 */
  .record-query {
    /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
    padding: 12px;
  }

  /* 将下列呈现约束限定到 .pagination-wrap，避免影响其他区域 */

  .pagination-wrap {
    /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
    overflow-x: auto;
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    justify-content: flex-start;
  }
}
</style>

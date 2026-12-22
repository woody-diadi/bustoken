<template>
  <!--
    ============================================
    用户管理页面
    ============================================
    功能：
       1. 展示用户列表，支持分页、搜索（用户名/邮箱）、按角色筛选
       2. 添加/编辑用户（使用 UserDialog 组件）
       3. 启用/禁用用户
       4. 重置用户密码
       5. 根据当前用户角色控制可操作的范围
    使用者：系统管理员、企业主账号（员工账号不可见）
  -->
  <PageContainer :title="t('users.title')" :initial-loading="initialLoading" :error-message="errorMessage" @retry="fetchUsers">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
        <!-- 模板随时可下载，实际批量创建在对话框中再次检查许可。 -->
        <el-button type="primary" @click="importVisible = true">{{ t('users.import.title') }}</el-button>
    </template>
    <!-- 搜索和筛选栏 -->
    <el-card class="search-card">
      <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="20">
        <!-- 关键字搜索：用户名或邮箱 -->
        <el-col :xs="24" :sm="16" :md="12" :lg="8">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 searchKeyword；处理 keyup 事件 --><el-input v-model="searchKeyword" :placeholder="t('users.searchPlaceholder')" clearable @keyup.enter="fetchUsers">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #prefix><!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 Search 组织此区域的内容层级与展示边界 --><Search /></el-icon></template>
          </el-input>
        </el-col>
        <!-- 角色筛选下拉框 -->
        <el-col :xs="24" :sm="12" :md="8" :lg="4">
          <!-- 用 RoleSelect 组织此区域的内容层级与展示边界；绑定 filterRole --><RoleSelect v-model="filterRole" :placeholder="t('users.filterRole')" />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界；在 authStore.isAdmin 时显示 --><el-col v-if="authStore.isAdmin" :xs="24" :sm="12" :md="8" :lg="5">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filterEnterprise --><LazyRemoteSelect v-model="filterEnterprise" :load-options="enterpriseLookup" :placeholder="t('users.enterprise')" />
        </el-col>
        <!-- 操作按钮组 -->
        <el-col :xs="24" :sm="16" :md="12" :lg="6">
          <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="fetchUsers" @reset="resetFilters">
            <!-- 新增按钮只观察剩余名额，提交仍由后端锁定实时人数。 -->
            <el-button type="success" :disabled="!licenseGate.allowed('user.create_enabled')" @click="showAddDialog">{{ t('users.add') }}</el-button>
          </FilterActions>
        </el-col>
      </el-row>
    </el-card>
    <!-- 企业主只看准入原因，平台管理员可进入部署统计与授权恢复页。 -->
    <LicensingNotice :message="licenseGate.notice('user.create_enabled')" :manage="authStore.isAdmin" />
    <!-- 用户列表表格 -->
    <el-card>
      <!-- 用 BatchToolbar 组织此区域的内容层级与展示边界 --><BatchToolbar :count="selectedUsers.length">
        <!-- 批量启用逐个由后端争用名额，停用和删除保持可用。 -->
        <el-button size="small" type="success" :disabled="!licenseGate.allowed('user.create_enabled')" @click="batchSetStatus(true)">{{ t('common.enable') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button size="small" @click="batchSetStatus(false)">{{ t('common.disable') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button size="small" type="danger" @click="batchDelete">{{ t('common.delete') }}</el-button>
      </BatchToolbar>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；处理 selection-change 事件；处理 current-change 事件；处理 row-dblclick 事件；处理 keydown 事件 --><el-table ref="tableRef" :data="users" class="full-width keyboard-table" v-loading="loading" stripe row-key="id" :default-sort="{ prop: 'id', order: 'ascending' }" highlight-current-row tabindex="0" @selection-change="selectedUsers = $event" @current-change="currentUser = $event" @row-dblclick="showEditDialog" @keydown="handleTableKeydown">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="selection" width="44" reserve-selection />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" :label="t('users.id')" width="60" sortable />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="username" :label="t('users.username')" min-width="100" sortable />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="employee_no" :label="t('users.employeeNo')" width="100"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.employee_no || '-' }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('users.enterprise')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ enterpriseDisplayName(row, '-') }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('users.department')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.department_name || '-' }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="role" :label="t('users.role')" width="110">
          <!-- 角色标签：根据角色类型显示不同颜色 -->
          <template #default="{ row }"><!-- 用 RoleTag 组织此区域的内容层级与展示边界 --><RoleTag :role="row.role" /></template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="requests_per_minute" :label="t('users.requestsPerMinute')" width="130" align="right" sortable>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatLimit(row.requests_per_minute) }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="max_concurrency" :label="t('users.maxConcurrency')" width="100" align="right" sortable>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatLimit(row.max_concurrency) }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('auth.twoFactor.title')" width="115">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.two_factor_enabled ? 'success' : 'info'">{{ t(row.two_factor_enabled ? 'auth.twoFactor.enabled' : 'auth.twoFactor.disabled') }}</el-tag></template>
        </el-table-column>
        <!-- 启用/禁用状态 -->
        <el-table-column prop="is_active" :label="t('common.status')" width="160">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-switch
              v-model="row.is_active"
              :disabled="!row.is_active && !licenseGate.allowed('user.create_enabled')"
              :active-text="t('common.enable')"
              :inactive-text="t('common.disable')"
              active-color="var(--el-color-success)"
              inactive-color="var(--el-color-danger)"
              @change="toggleUserStatus(row)"
            />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('users.createdAt')" width="180" sortable><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.created_at" /></template></el-table-column>
        <!-- 操作列：编辑、重置密码 -->
        <el-table-column :label="t('common.operation')" width="380">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button type="primary" link @click.stop="showEditDialog(row)">{{ t('common.edit') }}</el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canEditLimits 时显示；处理 click 事件 --><el-button v-if="canEditLimits" link @click.stop="showEditDialog(row)">{{ t('simplification.rateLimit') }}</el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="danger" link @click="resetPassword(row)">{{ t('users.resetPassword') }}</el-button>
            <!-- 用 ResetTwoFactorButton 组织此区域的内容层级与展示边界；处理 reset 事件 --><ResetTwoFactorButton :user="row" @reset="fetchUsers" />
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table>
      <!-- 分页组件 -->
      <AppPagination v-model:page="currentPage" v-model:page-size="pageSize" :page-sizes="[10, 20, 50]" :total="total" @change="fetchUsers" />
    </el-card>
    <!-- 用户添加/编辑对话框 -->
    <UserDialog v-model="dialogVisible" :user-form="userForm" :is-edit="isEdit" :auth-store="authStore" :enterprise-list="enterpriseList" :department-list="departmentList" :enterprise-loader="enterpriseLookup" :department-loader="departmentLookup" :custom-role-options="customRoleOptions" :show-department-select="showDepartmentSelect" :can-edit-limits="canEditLimits" :user-rules="userRules" :submitting="submitting" :can-enable="licenseGate.allowed('user.create_enabled')" @update:user-form="userForm = $event" @saved="submitUser" />
    <!-- 关闭即销毁文件引用，导入成功后刷新列表与名额观察。 -->
    <UserImportDialog v-if="importVisible" v-model="importVisible" :initial-enterprise-id="filterEnterprise" @imported="fetchUsers" />
  </PageContainer>
</template>

<script setup>
/**
 * 用户管理页面逻辑。
 *
 * 为什么用户名在编辑模式不可改？因为用户名通常作为唯一标识，
 * 修改用户名会影响关联数据的查询（如使用记录、额度分配等）。
 * 如需修改，建议先停用旧用户再创建新用户。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed, onMounted } from 'vue'
// 动作准入独立于角色判断，不向企业主暴露全部署人数。
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
// 复用 ../../components/LicensingNotice.vue 的正式接口，避免在本模块复制其实现
import LicensingNotice from '../../components/LicensingNotice.vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/request 的正式接口，避免在本模块复制其实现
import request from '../../utils/request'
// 复用 ./UserDialog.vue 的正式接口，避免在本模块复制其实现
import UserDialog from './UserDialog.vue'
// 导入表单独立管理上传生命周期，避免密码文件混入普通编辑状态。
import UserImportDialog from './UserImportDialog.vue'
// 复用 ../../components/ResetTwoFactorButton.vue 的正式接口，避免在本模块复制其实现
import ResetTwoFactorButton from '../../components/ResetTwoFactorButton.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/BatchToolbar.vue 的正式接口，避免在本模块复制其实现
import BatchToolbar from '../../components/common/BatchToolbar.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/RoleSelect.vue 的正式接口，避免在本模块复制其实现
import RoleSelect from '../../components/common/RoleSelect.vue'
// 复用 ../../components/common/RoleTag.vue 的正式接口，避免在本模块复制其实现
import RoleTag from '../../components/common/RoleTag.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useTableKeyboardNavigation 的正式接口，避免在本模块复制其实现
import { useTableKeyboardNavigation } from '../../composables/useTableKeyboardNavigation'
// 复用 ../../composables/useUserList 的正式接口，避免在本模块复制其实现
import { useUserList } from '../../composables/useUserList'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { formatNumber } from '../../utils/display'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'
// 普通用户编辑与专用限流页共用原始输入校验，空值不能转成不限。
import { validRateLimitInput } from '../../utils/rateLimitInput.js'

// ============================================================
// 状态仓库
// ============================================================
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t, locale } = useI18n()
// 页面切换和账号变更重新观察许可，不把旧浏览器缓存当作授权。
const licenseGate = useLicensingCapabilities()

// ============================================================
// 响应式状态
// ============================================================
const tableRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentUser = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedUsers = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const {
  users, loading, initialLoading, errorMessage,
  currentPage, pageSize, total,
  searchKeyword, filterRole, filterEnterprise,
  // 执行当前页面逻辑，保持状态变化可追踪。
  fetchUsers: loadUsers, resetFilters
} = useUserList({ t })

/** 用户变更后同步名额提示，许可观察失败不阻断列表与恢复操作。 */
async function fetchUsers() {
  // 两个只读请求独立执行，授权检查失败会在提示区显式呈现。
  await Promise.all([loadUsers(), licenseGate.refresh()])
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const dialogVisible = ref(false)  // 对话框显示状态
const importVisible = ref(false)  // 关闭时销毁上传数据
// 初始化或更新当前状态，供后续渲染和交互使用。
const isEdit = ref(false)         // 是否为编辑模式
// 初始化或更新当前状态，供后续渲染和交互使用。
const submitting = ref(false)     // 提交中 loading 状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseList = ref([])        // 企业列表
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentList = ref([])    // 部门列表
// 初始化或更新当前状态，供后续渲染和交互使用。
const customRoleOptions = ref([]) // 自定义角色列表

/** 处理 needsDepartmentRole 相关的页面状态与交互。 */
const needsDepartmentRole = (role) => ['department_admin', 'employee'].includes(role)

/**
 * 用户表单默认数据。
 * 根据当前用户角色设置默认角色：
 * - 管理员添加用户时默认选择"企业主账号"
 * - 其他角色默认选择"员工账号"
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const userForm = ref({ username: '', email: '', employee_no: '', password: '', role: authStore.isAdmin ? 'enterprise_owner' : 'employee', enterprise_id: null, department_id: null, position: '', is_active: true, custom_role_id: null, requests_per_minute: 0, max_concurrency: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentLookup = createLookupLoader('departments', () => ({ enterprise_id: userForm.value.enterprise_id || undefined }))

// ============================================================
// 表单校验规则
// ============================================================
// 资料留空发送显式 null；缺失值保持 undefined，非法非文本值不被静默清空。
const normalizeProfileText = (value) => typeof value === 'string' ? (value.trim() || null) : value

// 固定 userRules 的成员与顺序，使后续处理有明确输入范围
const userRules = {
  // 创建用户名与后端统一为 1～50 个 Unicode 码点；不使用按 UTF-16 截断的原生 maxlength。
  username: [{ required: true, message: () => t('users.usernameRequired'), trigger: 'blur' }, { min: 1, max: 50, message: () => t('users.usernameLength'), trigger: 'blur' }],
  // 校验与提交使用同一规范化规则，纯空白可清空，非空邮箱仍校验格式。
  email: [{ type: 'email', transform: normalizeProfileText, message: () => t('users.emailInvalid'), trigger: 'blur' }],
  password: [{ required: true, message: () => t('users.passwordRequired'), trigger: 'blur' }, { min: 6, message: () => t('users.passwordLength'), trigger: 'blur' }],
  role: [{ required: true, message: () => t('users.selectRole'), trigger: 'change' }],
  enterprise_id: [{ required: true, message: () => t('users.enterpriseRequired'), trigger: 'change' }],
  // 显式 0 才表示不限；保留原始空值和非法输入，让用户更正而不是自动改值。
  requests_per_minute: [{
    required: true,
    validator: (_rule, value) => validRateLimitInput(value, 1000000),
    message: () => t('rateLimits.invalidValue', { field: t('users.requestsPerMinute'), maximum: 1000000 }),
    trigger: ['blur', 'change']
  }],
  // 并发数使用其独立上限，表单与提交入口沿用相同的校验和错误文案。
  max_concurrency: [{
    required: true,
    validator: (_rule, value) => validRateLimitInput(value, 100000),
    message: () => t('rateLimits.invalidValue', { field: t('users.maxConcurrency'), maximum: 100000 }),
    trigger: ['blur', 'change']
  }]
}

// ============================================================
// 计算属性
// ============================================================

/**
 * 是否显示部门选择框。
 * - 编辑模式不显示部门选择
 * - 管理员：选择企业后才显示
 * - 企业主账号：始终显示
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const showDepartmentSelect = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (isEdit.value) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const selectedRole = String(userForm.value.role || '').startsWith('__custom__') ? 'employee' : userForm.value.role
  // 根据当前状态选择对应的界面或交互分支。
  if (!needsDepartmentRole(selectedRole)) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (authStore.isAdmin) return userForm.value.enterprise_id && true
  // 根据当前状态选择对应的界面或交互分支。
  if (authStore.isEnterpriseOwner) return true
  // 结束当前分支并向调用方传递结果或错误。
  return false
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const canEditLimits = computed(() => !authStore.isEmployee)

// ============================================================
// 数据获取方法
// ============================================================

/**
 * 获取企业列表（仅系统管理员）。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const fetchEnterprises = async () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!authStore.isAdmin) return
  // 企业选择改为 LazyRemoteSelect，避免打开页面时一次性加载全部企业。
  enterpriseList.value = []
}

/**
 * 获取自定义角色列表（排除系统默认角色）。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const fetchCustomRoles = async () => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.get('/roles', { params: { per_page: 200 } })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) customRoleOptions.value = (res.data.roles || []).filter(r => !r.is_system)
  } catch { /* 静默忽略 */ }
}

// ============================================================
// 对话框操作
// ============================================================

/**
 * 显示添加用户对话框。
 * 企业主账号添加用户时需要加载部门列表。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const showAddDialog = () => {
  // 同步 isEdit.value 的阶段状态，使后续读取反映本次处理结果
  isEdit.value = false
  // 同步 userForm.value 的阶段状态，使后续读取反映本次处理结果
  userForm.value = { username: '', email: '', employee_no: '', password: '', role: authStore.isAdmin ? 'enterprise_owner' : 'employee', enterprise_id: null, department_id: null, position: '', is_active: true, custom_role_id: null, requests_per_minute: 0, max_concurrency: 0 }
  // 同步 departmentList.value 的阶段状态，使后续读取反映本次处理结果
  departmentList.value = []
  // 同步 enterpriseList.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseList.value = []
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

/**
 * 显示编辑用户对话框。
 * 加载该用户所属企业的部门列表（管理员需要）。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const showEditDialog = (user) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!user?.id) return
  // 同步 isEdit.value 的阶段状态，使后续读取反映本次处理结果
  isEdit.value = true
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const displayRole = user.custom_role_id ? `__custom__${user.custom_role_id}` : user.role
  // 同步 userForm.value 的阶段状态，使后续读取反映本次处理结果
  userForm.value = { id: user.id, username: user.username, email: user.email, employee_no: user.employee_no || '', password: '', role: displayRole, enterprise_id: user.enterprise_id, department_id: user.department_id, position: user.position || '', is_active: user.is_active, custom_role_id: user.custom_role_id || null, requests_per_minute: Number(user.requests_per_minute || 0), max_concurrency: Number(user.max_concurrency || 0) }
  // 同步 enterpriseList.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseList.value = user.enterprise_id ? [{ id: user.enterprise_id, name: enterpriseDisplayName(user, '未命名企业') }] : []
  // 同步 departmentList.value 的阶段状态，使后续读取反映本次处理结果
  departmentList.value = user.department_id ? [{ id: user.department_id, name: user.department_name || '部门名称加载中' }] : []
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const handleTableKeydown = useTableKeyboardNavigation({
  rows: users,
  currentRow: currentUser,
  tableRef,
  onEnter: showEditDialog
})

// ============================================================
// 提交操作
// ============================================================

/**
 * 准备提交的用户数据。
 * 根据当前用户角色决定是否包含企业ID和部门ID。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const prepareSubmitData = () => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const selectedRole = String(userForm.value.role || '')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const role = selectedRole.startsWith('__custom__') ? 'employee' : selectedRole
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = {
    username: userForm.value.username,
    // JSON 会丢弃 undefined；只有显式 null 才能向后端表达清空这三个资料字段。
    email: normalizeProfileText(userForm.value.email),
    employee_no: normalizeProfileText(userForm.value.employee_no),
    password: userForm.value.password || undefined,
    role,
    is_active: userForm.value.is_active,
    position: normalizeProfileText(userForm.value.position),
    // 0 is the explicit "clear custom role" value for partial updates.
    custom_role_id: isEdit.value ? (userForm.value.custom_role_id || 0) : (userForm.value.custom_role_id || undefined)
  }
  // 提交入口已验证原始值；仅转换合法整数，不能用空值兜底隐式取消限制。
  if (canEditLimits.value) {
    // 同步 data.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
    data.requests_per_minute = Number(userForm.value.requests_per_minute)
    // 同步 data.max_concurrency 的阶段状态，使后续读取反映本次处理结果
    data.max_concurrency = Number(userForm.value.max_concurrency)
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const includeDept = authStore.isAdmin || authStore.isEnterpriseOwner
  // 根据当前状态选择对应的界面或交互分支。
  if (includeDept) {
    // 同步 data.enterprise_id 的阶段状态，使后续读取反映本次处理结果
    data.enterprise_id = authStore.isAdmin ? userForm.value.enterprise_id : undefined
    // 同步 data.department_id 的阶段状态，使后续读取反映本次处理结果
    data.department_id = needsDepartmentRole(role) ? userForm.value.department_id : undefined
  }
  // 结束当前分支并向调用方传递结果或错误。
  return data
}

/**
 * 提交用户数据（添加或编辑）。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const submitUser = async () => {
  // 即使绕过对话框校验，也必须在转换数字和发请求前拦截空值及越界值。
  if (canEditLimits.value) {
    // 逐项处理 ，限定本轮处理的输入范围
    for (const [field, maximum] of [['requests_per_minute', 1000000], ['max_concurrency', 100000]]) {
      // 根据 validRateLimitInput、userForm、value、field、maximum 区分处理路径，只推进当前适用的逻辑
      if (!validRateLimitInput(userForm.value[field], maximum)) {
        // 保留草稿和原有限制，复用字段提示说明范围及显式 0 的含义。
        ElMessage.error(userRules[field][0].message())
        // 在此路径提前结束，避免继续执行后续不适用步骤
        return
      }
    }
  }
  // 输入有效才进入提交状态，隐藏限流字段仍按既有权限分支省略。
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = prepareSubmitData()
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const requestConfig = { skipErrorMessage: true }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = isEdit.value ? await request.put(`/users/${userForm.value.id}`, data, requestConfig) : await request.post('/users', data, requestConfig)
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) { ElMessage.success(isEdit.value ? t('users.updated') : t('users.created')); dialogVisible.value = false; await fetchUsers()
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else { ElMessage.error(res.message || t('common.requestFailed')) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 console.error 输出此处的诊断或检查结果
    console.error('操作失败:', error)
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(getErrorMessage(error, t('common.requestFailed')))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

// ============================================================
// 用户状态和密码操作
// ============================================================

/**
 * 切换用户启用/禁用状态。
 * 操作前需要用户确认。
 * 注意：el-switch 的 v-model 会在 change 事件前改变值，
 * 因此先回滚到原始状态，确认后再通过 API 应用新状态。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const toggleUserStatus = async (user) => {
  // 同步 user.is_active 的阶段状态，使后续读取反映本次处理结果
  user.is_active = !user.is_active
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const newStatus = !user.is_active
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const action = newStatus ? t('users.enable') : t('users.disable')
    // Explain that disabling also revokes issued login credentials before the operator confirms.
    const confirmation = t('users.statusConfirm', { action, username: user.username })
      + (newStatus ? '' : `\n${t('users.disableSessionsHint')}`)
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(confirmation, t('common.hint'), { type: 'warning' })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.put(`/users/${user.id}`, { is_active: newStatus })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 user.is_active 的阶段状态，使后续读取反映本次处理结果
      user.is_active = newStatus
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('users.statusUpdated', { action }))
      // 执行当前页面逻辑，保持状态变化可追踪。
      fetchUsers()
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { if (error !== 'cancel') console.error('操作失败:', error) }
}

/**
 * 重置用户密码。
 * 通过对话框输入新密码，需至少6位。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const resetPassword = async (user) => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const { value: newPassword } = await ElMessageBox.prompt(t('users.passwordPrompt', { username: user.username }), t('users.resetPassword'), { inputType: 'password', inputValidator: (value) => { if (!value || value.length < 6) return t('users.passwordLength'); return true } })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.put(`/users/${user.id}`, { password: newPassword })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) ElMessage.success(t('users.passwordReset'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { if (error !== 'cancel') console.error('重置密码失败:', error) }
}

/** 处理 batchSetStatus 相关的页面状态与交互。 */
async function batchSetStatus(isActive) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const action = isActive ? t('common.enable') : t('common.disable')
  // Batch disabling has the same credential revocation semantics as stopping one account.
  const confirmation = t('users.batchStatusConfirm', { action, count: selectedUsers.value.length })
    + (isActive ? '' : `\n${t('users.disableSessionsHint')}`)
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(confirmation, t('common.hint'), { type: 'warning' })
  // 通过 Promise.all 完成 UserManagement 此阶段的边界操作
  await Promise.all(selectedUsers.value.map((user) => request.put(`/users/${user.id}`, { is_active: isActive })))
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('users.batchUpdated', { count: selectedUsers.value.length }))
  // 执行当前页面逻辑，保持状态变化可追踪。
  await fetchUsers()
}

/** 处理 batchDelete 相关的页面状态与交互。 */
async function batchDelete() {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('users.batchDeleteConfirm', { count: selectedUsers.value.length }), t('common.hint'), { type: 'warning' })
  // 通过 Promise.all 完成 UserManagement 此阶段的边界操作
  await Promise.all(selectedUsers.value.map((user) => request.delete(`/users/${user.id}`)))
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('users.batchDeleted', { count: selectedUsers.value.length }))
  // 执行当前页面逻辑，保持状态变化可追踪。
  await fetchUsers()
}

// ============================================================
// 工具函数
// ============================================================
const formatLimit = (value) => Number(value || 0) > 0 ? formatNumber(value, locale.value) : t('users.unlimited')

// ============================================================
// 生命周期
// ============================================================
onMounted(() => { fetchUsers(); if (authStore.isAdmin) fetchEnterprises(); fetchCustomRoles() })
</script>

<style scoped>
</style>

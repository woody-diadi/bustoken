<template>
  <!--
    ============================================
    角色管理页面
    ============================================
    功能：
       1. 展示角色列表（系统默认角色和自定义角色）
       2. 新建/编辑/删除自定义角色
       3. 权限配置：按模块分组（厂商、用户、额度等），使用复选框选择
       4. 用户只能分配自身拥有的权限（权限安全约束）
       5. 系统默认角色不可编辑和删除
    使用者：系统管理员、企业主账号、部门主账号（员工不可见）
  -->
  <PageContainer :title="t('roleManagement.title')" :initial-loading="initialLoading" :error-message="errorMessage" @retry="fetchRoles">

    <!-- 搜索栏 -->
    <el-card class="search-card">
      <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="20">
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="16" :md="12" :lg="10">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 searchKeyword；处理 keyup 事件 --><el-input v-model="searchKeyword" :placeholder="t('roleManagement.searchPlaceholder')" clearable @keyup.enter="fetchRoles">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #prefix><!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 Search 组织此区域的内容层级与展示边界 --><Search /></el-icon></template>
          </el-input>
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="16" :md="12" :lg="6">
          <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="fetchRoles" @reset="resetFilters">
            <!-- 只有拥有权限的用户才能新建角色 -->
            <el-button v-if="myMaxPermissions.length > 0" type="success" @click="showAddDialog">{{ t('roleManagement.create') }}</el-button>
          </FilterActions>
        </el-col>
      </el-row>
    </el-card>

    <!-- 角色列表 -->
    <el-card>
      <!-- 用 BatchToolbar 组织此区域的内容层级与展示边界 --><BatchToolbar :count="selectedRoles.length">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button size="small" type="success" @click="batchSetStatus(true)">{{ t('common.enable') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button size="small" @click="batchSetStatus(false)">{{ t('common.disable') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button size="small" type="danger" @click="batchDelete">{{ t('common.delete') }}</el-button>
      </BatchToolbar>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；处理 selection-change 事件；处理 current-change 事件；处理 row-dblclick 事件；处理 keydown 事件 --><el-table ref="tableRef" :data="roles" class="full-width keyboard-table" v-loading="loading" stripe row-key="id" highlight-current-row tabindex="0" @selection-change="selectedRoles = $event" @current-change="currentRole = $event" @row-dblclick="showEditDialog" @keydown="handleTableKeydown">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column type="selection" width="44" reserve-selection :selectable="row => !row.is_system" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" label="ID" width="60" sortable />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('roleManagement.name')" min-width="140" sortable />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('roleManagement.code')" min-width="160" sortable />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="description" :label="t('roleManagement.description')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="row.description" /></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('roleManagement.type')" width="90">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 BooleanStatusTag 组织此区域的内容层级与展示边界 --><BooleanStatusTag :active="row.is_system" :active-text="t('roleManagement.system')" :inactive-text="t('roleManagement.custom')" active-type="warning" inactive-type="success" /></template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('roleManagement.permissionCount')" width="80">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ (row.permissions || []).length }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.status')" width="80">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 BooleanStatusTag 组织此区域的内容层级与展示边界 --><BooleanStatusTag :active="row.is_active" /></template>
        </el-table-column>
        <!-- 操作列：编辑/删除，系统角色不可操作 -->
        <el-table-column v-if="myMaxPermissions.length > 0" :label="t('common.operation')" width="160">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button type="primary" link @click="showEditDialog(row)"
              :disabled="row.is_system || (!authStore.isAdmin && row.enterprise_id === null) || (authStore.isDepartmentAdmin && row.created_by !== currentUserId)">
              {{ t('common.edit') }}
            </el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="danger" link @click="deleteRole(row)"
              :disabled="row.is_system || (!authStore.isAdmin && row.enterprise_id === null) || (authStore.isDepartmentAdmin && row.created_by !== currentUserId)">
              {{ t('common.delete') }}
            </el-button>
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table>

      <!-- 分页 -->
      <AppPagination v-model:page="currentPage" v-model:page-size="pageSize" :page-sizes="[20, 50, 100]" :total="total" @change="fetchRoles" />
    </el-card>

    <!-- 角色对话框 -->
    <RoleDialog v-model="dialogVisible" :role-form="roleForm" :is-edit="isEdit" :permission-options="permissionGroups" :creator-max-permissions="effectiveCreatorMaxPermissions" :enterprise-options="enterpriseOptions" :enterprise-loader="enterpriseLookup" :is-admin="authStore.isAdmin" @saved="fetchRoles" />
  </PageContainer>
</template>

<script setup>
/**
 * 角色管理页面逻辑。
 *
 * 权限模型说明：
 * - 菜单权限从 Vue Router/侧栏共用的 navigation.js 自动读取
 * - 功能权限从后端已注册且需要登录的 FastAPI 路由自动读取
 * - 用户创建角色时只能分配自身拥有的权限（由 myMaxPermissions 控制）
 * - 系统默认角色（如 admin, enterprise_owner）不可编辑/删除
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed, onMounted } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Search } from '@element-plus/icons-vue'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/request 的正式接口，避免在本模块复制其实现
import request from '../../utils/request'
// 复用 ./RoleDialog.vue 的正式接口，避免在本模块复制其实现
import RoleDialog from './RoleDialog.vue'
// 复用 ../../components/EllipsisText.vue 的正式接口，避免在本模块复制其实现
import EllipsisText from '../../components/EllipsisText.vue'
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
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useTableKeyboardNavigation 的正式接口，避免在本模块复制其实现
import { useTableKeyboardNavigation } from '../../composables/useTableKeyboardNavigation'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'
// 复用 ../../router/navigation 的正式接口，避免在本模块复制其实现
import {
  menuPermissionKey,
  navigationGroups
} from '../../router/navigation'

// ============================================================
// 状态仓库和用户信息
// ============================================================
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 当前登录用户的 ID，用于判断部门主账号只能管理自己创建的角色
const currentUserId = JSON.parse(localStorage.getItem('user') || '{}')?.id

// ============================================================
// 响应式状态
// ============================================================
const roles = ref([])             // 角色列表
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)        // 加载状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const initialLoading = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const tableRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentRole = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedRoles = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentPage = ref(1)        // 当前页码
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageSize = ref(50)          // 每页条数
// 初始化或更新当前状态，供后续渲染和交互使用。
const total = ref(0)              // 总记录数
// 初始化或更新当前状态，供后续渲染和交互使用。
const searchKeyword = ref('')     // 搜索关键词

// 初始化或更新当前状态，供后续渲染和交互使用。
const dialogVisible = ref(false)  // 对话框显示状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const isEdit = ref(false)         // 是否为编辑模式
// 初始化或更新当前状态，供后续渲染和交互使用。
const functionPermissionGroups = ref([]) // 后端根据已注册路由生成的功能权限
// 初始化或更新当前状态，供后续渲染和交互使用。
const myMaxPermissions = ref([])  // 当前用户拥有的最大权限
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseOptions = ref([])     // 企业列表（管理员设置角色所属企业用）

// 角色表单数据
const roleForm = ref({ name: '', code: '', description: '', permissions: [], is_active: true, enterprise_id: null })

// ============================================================
// 计算属性
// ============================================================

/**
 * 菜单权限直接从导航定义生成。navigation.js 同时驱动路由和侧栏，
 * 所以新增菜单无需再修改角色管理页面。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const menuPermissionGroups = computed(() => navigationGroups.map(group => ({
  module: `menus_${group.key}`,
  label: `${t('roleManagement.menuAccess')} · ${t(group.label)}`,
  icon: group.items[0]?.icon || 'Key',
  kind: 'menu',
  children: group.items.map(item => ({
    key: menuPermissionKey(item),
    label: t(item.label),
    kind: 'menu'
  }))
})))

// 初始化或更新当前状态，供后续渲染和交互使用。
const permissionGroups = computed(() => [
  ...menuPermissionGroups.value,
  ...functionPermissionGroups.value.map(group => ({
    ...group,
    label: `${t('roleManagement.functionAccess')} · ${group.label}`
  }))
])

// 初始化或更新当前状态，供后续渲染和交互使用。
const effectiveCreatorMaxPermissions = computed(() => Array.from(new Set([
  ...myMaxPermissions.value,
  ...menuPermissionGroups.value.flatMap(group => group.children.map(child => child.key))
])))

// ============================================================
// 数据获取
// ============================================================
/**
 * 获取系统权限列表和当前用户最大权限集合。
 * myMaxPermissions 用于控制用户只能分配自身拥有的权限。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const fetchPermissions = async () => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.get('/roles/permissions')
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 functionPermissionGroups.value 的阶段状态，使后续读取反映本次处理结果
      functionPermissionGroups.value = res.data.permission_groups || []
      // 同步 myMaxPermissions.value 的阶段状态，使后续读取反映本次处理结果
      myMaxPermissions.value = res.data.my_max_permissions || []
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { console.error('获取权限列表失败:', error) }
}

/** 获取角色列表，支持关键词搜索和分页 */
const fetchRoles = async () => {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { page: currentPage.value, per_page: pageSize.value }
    // 根据当前状态选择对应的界面或交互分支。
    if (searchKeyword.value) params.keyword = searchKeyword.value
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.get('/roles', { params })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) { roles.value = res.data.roles; total.value = res.data.total }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = getErrorMessage(error, t('common.loadFailedDescription'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { loading.value = false; initialLoading.value = false }
}

/** 清空搜索条件并回到第一页 */
const resetFilters = () => { searchKeyword.value = ''; currentPage.value = 1; fetchRoles() }

// ============================================================
// 对话框操作
// ============================================================
/** 重置表单并打开新建角色对话框，初始无权限 */
const showAddDialog = () => {
  // 同步 isEdit.value 的阶段状态，使后续读取反映本次处理结果
  isEdit.value = false
  // 同步 roleForm.value 的阶段状态，使后续读取反映本次处理结果
  roleForm.value = { name: '', code: '', description: '', permissions: [], is_active: true, enterprise_id: null }
  // 同步 enterpriseOptions.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseOptions.value = []
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

/** 打开编辑角色对话框，系统角色不允许编辑（已在按钮层禁用） */
const showEditDialog = (row) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (row.is_system) return
  // 同步 isEdit.value 的阶段状态，使后续读取反映本次处理结果
  isEdit.value = true
  // 同步 roleForm.value 的阶段状态，使后续读取反映本次处理结果
  roleForm.value = { id: row.id, name: row.name, description: row.description || '', permissions: (row.permissions || []).filter(key => /^(menu|function)\.[A-Za-z][A-Za-z0-9_]*$/.test(key)), is_active: row.is_active, enterprise_id: row.enterprise_id || null }
  // 同步 enterpriseOptions.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseOptions.value = row.enterprise_id ? [{ id: row.enterprise_id, name: enterpriseDisplayName(row, '未命名企业') }] : []
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const handleTableKeydown = useTableKeyboardNavigation({
  rows: roles,
  currentRow: currentRole,
  tableRef,
  onEnter: showEditDialog
})

// ============================================================
// 删除操作
// ============================================================
/** 删除自定义角色，系统角色不允许删除 */
const deleteRole = (row) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (row.is_system) return
  // 通过 ElMessageBox.confirm(t('roleManagement.deleteConfirm', { name: row.na… 展示该操作的反馈信息
  ElMessageBox.confirm(t('roleManagement.deleteConfirm', { name: row.name }), t('common.hint'), { confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel'), type: 'warning' })
    .then(async () => {
      // 统一处理异步操作失败和资源收尾。
      try { const res = await request.delete(`/roles/${row.id}`); if (res.code === 200) { ElMessage.success(t('roleManagement.deleted')); fetchRoles() } else { ElMessage.error(res.message || t('common.requestFailed')) } }
      // 统一处理异步操作失败和资源收尾。
      catch (error) { ElMessage.error(t('common.requestFailed')) }
    }).catch(() => {})
}

/** 处理 batchSetStatus 相关的页面状态与交互。 */
async function batchSetStatus(isActive) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('roleManagement.batchStatusConfirm', { count: selectedRoles.value.length }), t('common.hint'), { type: 'warning' })
  // 通过 Promise.all 完成 Roles 此阶段的边界操作
  await Promise.all(selectedRoles.value.map((role) => request.put(`/roles/${role.id}`, { is_active: isActive })))
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('roleManagement.batchUpdated', { count: selectedRoles.value.length }))
  // 执行当前页面逻辑，保持状态变化可追踪。
  await fetchRoles()
}

/** 处理 batchDelete 相关的页面状态与交互。 */
async function batchDelete() {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('roleManagement.batchDeleteConfirm', { count: selectedRoles.value.length }), t('common.hint'), { type: 'warning' })
  // 通过 Promise.all 完成 Roles 此阶段的边界操作
  await Promise.all(selectedRoles.value.map((role) => request.delete(`/roles/${role.id}`)))
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('roleManagement.batchDeleted', { count: selectedRoles.value.length }))
  // 执行当前页面逻辑，保持状态变化可追踪。
  await fetchRoles()
}

// ============================================================
// 生命周期
// ============================================================
onMounted(() => { fetchPermissions(); fetchRoles() })
</script>

<style scoped>
</style>

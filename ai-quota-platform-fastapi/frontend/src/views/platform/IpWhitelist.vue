<template>
  <!--
    ============================================
    IP白名单管理页面（admin和enterprise_owner可见）
    ============================================
    功能：
       1. 管理IP白名单列表，支持按类型、企业、名称搜索
       2. 添加/编辑/删除IP白名单规则
       3. 启用/禁用IP白名单规则
       4. 两种类型：proxy_api（代理API）、admin_login（后台登录及管理API）
       5. 系统级规则不显示（只能数据库配置）
    权限：
       - admin：可查看/操作所有企业级规则
       - enterprise_owner：只能查看/操作自己企业的规则
  -->
  <PageContainer :title="t('ipWhitelist.title')">
    <!-- 搜索栏 -->
    <el-card class="search-card">
      <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="20">
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="8" :lg="6">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 searchType；处理 change 事件 --><el-select v-model="searchType" :placeholder="t('ipWhitelist.type')" clearable @change="fetchData">
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('ipWhitelist.proxyApi')" value="proxy_api" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('ipWhitelist.adminLogin')" value="admin_login" />
          </el-select>
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界；在 !isEnterpriseOwner 时显示 --><el-col :xs="24" :sm="12" :md="8" :lg="6" v-if="!isEnterpriseOwner">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 searchEnterprise --><LazyRemoteSelect v-model="searchEnterprise" :load-options="enterpriseLookup" :selected-options="enterprises" label-key="name" value-key="id" :placeholder="t('ipWhitelist.enterprise')" />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="8" :lg="6">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 searchKeyword；处理 keyup 事件 --><el-input v-model="searchKeyword" :placeholder="t('ipWhitelist.searchPlaceholder')" clearable @keyup.enter="fetchData">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #prefix><!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 Search 组织此区域的内容层级与展示边界 --><Search /></el-icon></template>
          </el-input>
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="16" :md="12" :lg="6">
          <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="fetchData" @reset="resetFilters">
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="success" @click="showAddDialog">{{ t('ipWhitelist.add') }}</el-button>
          </FilterActions>
        </el-col>
      </el-row>
    </el-card>
    <!-- 规则列表 -->
    <el-card>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="items" class="full-width" v-loading="loading" stripe>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" label="ID" width="60" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('ipWhitelist.ruleName')" min-width="150" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="whitelist_type" :label="t('ipWhitelist.type')" width="120">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-tag :type="getTypeTag(row.whitelist_type)">{{ getTypeLabel(row.whitelist_type) }}</el-tag>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('ipWhitelist.ipList')" min-width="200">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 用 el-popover 组织此区域的内容层级与展示边界 --><el-popover trigger="hover" width="400">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #reference>
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <el-button type="primary" link>{{ t('ipWhitelist.ipCount', { count: row.allowed_ips.length }) }}</el-button>
              </template>
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="ip-list">
                <!-- 用 div 组织此区域的内容层级与展示边界；按 (ip, index) in row.allowed_ips 重复渲染 --><div v-for="(ip, index) in row.allowed_ips" :key="index" class="ip-item">{{ ip }}</div>
              </div>
            </el-popover>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="enterprise_name" :label="t('ipWhitelist.enterprise')" width="120" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="is_active" :label="t('ipWhitelist.status')" width="80">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <BooleanStatusTag :active="row.is_active" />
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('ipWhitelist.createdAt')" width="170">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.created_at" /></template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="160">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button type="primary" link @click="showEditDialog(row)">{{ t('common.edit') }}</el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="danger" link @click="deleteItem(row)">{{ t('common.delete') }}</el-button>
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table>
      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 currentPage；绑定 pageSize；处理 change 事件 --><AppPagination
        v-model:page="currentPage"
        v-model:page-size="pageSize"
        :page-sizes="[10, 20, 50]"
        :total="total"
        @change="fetchData"
      />
    </el-card>
    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="isEdit ? t('ipWhitelist.editTitle') : t('ipWhitelist.addTitle')" width="600px" :close-on-press-escape="true">
      <!-- 集中管理此组输入的校验与提交边界；处理 keydown 事件 --><el-form ref="formRef" :model="form" :rules="rules" label-position="top" scroll-to-error @keydown.enter="handleFormEnter">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('ipWhitelist.ruleName')" prop="name">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.name --><el-input v-model="form.name" :placeholder="t('ipWhitelist.ruleNamePlaceholder')" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('ipWhitelist.type')" prop="whitelist_type">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.whitelist_type --><el-select v-model="form.whitelist_type" :placeholder="t('ipWhitelist.typeRequired')" :disabled="isEdit">
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('ipWhitelist.proxyApi')" value="proxy_api" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('ipWhitelist.adminLogin')" value="admin_login" />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('ipWhitelist.enterprise')" prop="enterprise_id">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 form.enterprise_id --><LazyRemoteSelect v-model="form.enterprise_id" :load-options="enterpriseLookup" :selected-options="enterprises" label-key="name" value-key="id" :placeholder="t('ipWhitelist.enterprise')" :disabled="isEdit || isEnterpriseOwner" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('ipWhitelist.ipList')" prop="allowed_ips_str">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.allowed_ips_str --><el-input
            v-model="form.allowed_ips_str"
            type="textarea"
            :rows="6"
            :placeholder="t('ipWhitelist.ipPlaceholder')"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('ipWhitelist.description')">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.description --><el-input v-model="form.description" :placeholder="t('ipWhitelist.descriptionPlaceholder')" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('ipWhitelist.status')">
          <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.is_active --><el-switch v-model="form.is_active" />
        </el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="submit" :loading="submitting">{{ t('common.confirm') }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
/**
 * IP 白名单管理页面逻辑。
 *
 * 管理代理API、后台登录两种类型的IP访问白名单规则，
 * 支持按类型、企业、名称筛选，IP/CIDR 格式由后端统一校验。
 *
 * 权限规则：
 * - admin：可查看/操作所有企业级规则
 * - enterprise_owner：只能查看/操作自己企业的规则
 * - 系统级规则不显示（只能数据库配置）
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, onMounted, computed } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Search } from '@element-plus/icons-vue'
// 复用 ../../utils/request 的正式接口，避免在本模块复制其实现
import request from '../../utils/request'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/BooleanStatusTag.vue 的正式接口，避免在本模块复制其实现
import BooleanStatusTag from '../../components/common/BooleanStatusTag.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'
// 复用 ../../utils/formEvents 的正式接口，避免在本模块复制其实现
import { createEnterSubmitHandler } from '../../utils/formEvents'

// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// 当前用户是否为企业主账号
const isEnterpriseOwner = computed(() => authStore.isEnterpriseOwner)

// ============================================================
// 搜索条件
// ============================================================
const searchType = ref('')       // 白名单类型筛选（proxy_api / admin_login）
// 初始化或更新当前状态，供后续渲染和交互使用。
const searchEnterprise = ref(null)     // 所属企业筛选（仅admin可见）
// 初始化或更新当前状态，供后续渲染和交互使用。
const searchKeyword = ref('')    // 规则名称关键词

// ============================================================
// 列表数据与分页
// ============================================================
const items = ref([])            // 白名单规则列表
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)       // 表格加载状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentPage = ref(1)       // 当前页码
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageSize = ref(20)         // 每页条数
// 初始化或更新当前状态，供后续渲染和交互使用。
const total = ref(0)             // 总记录数

// 企业下拉列表，用于搜索和表单中的企业选择
const enterprises = ref([])

// ============================================================
// 对话框与表单
// ============================================================
const dialogVisible = ref(false) // 新增/编辑对话框显隐
// 初始化或更新当前状态，供后续渲染和交互使用。
const isEdit = ref(false)        // 是否为编辑模式
// 初始化或更新当前状态，供后续渲染和交互使用。
const submitting = ref(false)    // 提交按钮加载状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const formRef = ref(null)        // 表单引用，用于手动触发表单验证
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = ref({
  id: null,
  name: '',
  whitelist_type: 'proxy_api',
  enterprise_id: null,
  allowed_ips_str: '',
  description: '',
  is_active: true
})

// 表单验证规则
const rules = {
  name: [{ required: true, message: () => t('ipWhitelist.ruleNameRequired'), trigger: 'blur' }],
  whitelist_type: [{ required: true, message: () => t('ipWhitelist.typeRequired'), trigger: 'change' }],
  allowed_ips_str: [{ required: true, message: () => t('ipWhitelist.ipsRequired'), trigger: 'blur' }]
}

// ============================================================
// 工具函数
// ============================================================

/** 根据白名单类型返回 Element Plus Tag 样式 */
const getTypeTag = (type) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const map = { proxy_api: 'primary', admin_login: 'success' }
  // 结束当前分支并向调用方传递结果或错误。
  return map[type] || 'info'
}

/** 根据白名单类型返回中文显示标签 */
const getTypeLabel = (type) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const map = { proxy_api: 'ipWhitelist.proxyApi', admin_login: 'ipWhitelist.adminLogin' }
  // 结束当前分支并向调用方传递结果或错误。
  return map[type] ? t(map[type]) : type
}

// ============================================================
// 数据获取
// ============================================================

/** 根据当前搜索条件和分页参数拉取白名单规则列表 */
const fetchData = async () => {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = {
      page: currentPage.value,
      per_page: pageSize.value
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (searchType.value) params.whitelist_type = searchType.value
    // 根据当前状态选择对应的界面或交互分支。
    if (searchEnterprise.value) params.enterprise_id = searchEnterprise.value
    // 根据当前状态选择对应的界面或交互分支。
    if (searchKeyword.value) params.keyword = searchKeyword.value

    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.get('/ip-whitelist', { params })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 items.value 的阶段状态，使后续读取反映本次处理结果
      items.value = res.data.items || []
      // 同步 total.value 的阶段状态，使后续读取反映本次处理结果
      total.value = res.data.total || 0
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (e) {
    // 通过 console.error 输出此处的诊断或检查结果
    console.error('获取IP白名单列表失败', e)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** 清空所有搜索条件并重新加载第一页数据 */
const resetFilters = () => {
  // 同步 searchType.value 的阶段状态，使后续读取反映本次处理结果
  searchType.value = ''
  // 同步 searchEnterprise.value 的阶段状态，使后续读取反映本次处理结果
  searchEnterprise.value = null
  // 同步 searchKeyword.value 的阶段状态，使后续读取反映本次处理结果
  searchKeyword.value = ''
  // 同步 currentPage.value 的阶段状态，使后续读取反映本次处理结果
  currentPage.value = 1
  // 执行当前页面逻辑，保持状态变化可追踪。
  fetchData()
}

// ============================================================
// 对话框操作
// ============================================================

/** 打开新增对话框，重置表单为默认值 */
const showAddDialog = () => {
  // 同步 isEdit.value 的阶段状态，使后续读取反映本次处理结果
  isEdit.value = false
  // 同步 enterprises.value 的阶段状态，使后续读取反映本次处理结果
  enterprises.value = isEnterpriseOwner.value ? [{
    id: authStore.enterpriseId,
    name: authStore.enterpriseName || enterpriseDisplayName(authStore.user, t('common.unnamedEnterprise'))
  }] : []
  // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
  form.value = {
    id: null,
    name: '',
    whitelist_type: 'proxy_api',
    // enterprise_owner自动填充自己企业的enterprise_id
    enterprise_id: isEnterpriseOwner.value ? authStore.enterpriseId : null,
    allowed_ips_str: '',
    description: '',
    is_active: true
  }
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

/** 打开编辑对话框，将行数据回填到表单（IP 数组转逗号分隔字符串） */
const showEditDialog = (row) => {
  // 同步 isEdit.value 的阶段状态，使后续读取反映本次处理结果
  isEdit.value = true
  // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
  form.value = {
    id: row.id,
    name: row.name,
    whitelist_type: row.whitelist_type,
    enterprise_id: row.enterprise_id,
    allowed_ips_str: (row.allowed_ips || []).join(','),
    description: row.description || '',
    is_active: row.is_active
  }
  // 同步 enterprises.value 的阶段状态，使后续读取反映本次处理结果
  enterprises.value = row.enterprise_id ? [{ id: row.enterprise_id, name: enterpriseDisplayName(row, '未命名企业') }] : []
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

// ============================================================
// 提交与删除
// ============================================================

/**
 * 提交新增/编辑表单。
 * 校验必填项并拆分 IP 列表，由创建/更新接口统一校验和规范化。
 * 请求失败由公共拦截器提示；成功后展示后端实际保存的名单。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const submit = async () => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 formRef.value.validate 完成 IpWhitelist 此阶段的边界操作
    await formRef.value.validate()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 结束当前分支并向调用方传递结果或错误。
    return
  }

  // 保留空条目及原顺序，让后端错误中的条目位置对应用户输入。
  const allowed_ips = form.value.allowed_ips_str
    .split(',')
    .map(ip => ip.trim())

  // 根据当前状态选择对应的界面或交互分支。
  if (!allowed_ips.some(ip => ip)) {
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(t('ipWhitelist.ipsRequired'))
    // 结束当前分支并向调用方传递结果或错误。
    return
  }

  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = {
      name: form.value.name,
      whitelist_type: form.value.whitelist_type,
      enterprise_id: form.value.enterprise_id,
      allowed_ips: allowed_ips,
      description: form.value.description,
      is_active: form.value.is_active
    }

    // 初始化或更新当前状态，供后续渲染和交互使用。
    let res
    // 根据当前状态选择对应的界面或交互分支。
    if (isEdit.value) {
      // 同步 res 的阶段状态，使后续读取反映本次处理结果
      res = await request.put(`/ip-whitelist/${form.value.id}`, data)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 同步 res 的阶段状态，使后续读取反映本次处理结果
      res = await request.post('/ip-whitelist', data)
    }

    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 form.value.allowed_ips_str 的阶段状态，使后续读取反映本次处理结果
      form.value.allowed_ips_str = res.data.allowed_ips.join(',')
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(isEdit.value ? t('ipWhitelist.updated') : t('ipWhitelist.created'))
      // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
      dialogVisible.value = false
      // 执行当前页面逻辑，保持状态变化可追踪。
      await fetchData()
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (e) {
    // 请求拦截器已显示具体错误，保留表单供用户修正。
    console.error('提交失败', e)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
    submitting.value = false
  }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const handleFormEnter = createEnterSubmitHandler(submit)

/** 二次确认后删除指定白名单规则 */
const deleteItem = async (row) => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('ipWhitelist.deleteConfirm'), t('common.hint'), { type: 'warning' })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.delete(`/ip-whitelist/${row.id}`)
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('ipWhitelist.deleted'))
      // 执行当前页面逻辑，保持状态变化可追踪。
      fetchData()
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(res.message || t('ipWhitelist.deleteFailed'))
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (e) {
    // 根据当前状态选择对应的界面或交互分支。
    if (e !== 'cancel') {
      // 通过 console.error 输出此处的诊断或检查结果
      console.error('删除失败', e)
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(t('ipWhitelist.deleteFailed'))
    }
  }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(() => fetchData())
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.ip-list {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  max-height: 300px;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow-y: auto;
}

/* 将下列呈现约束限定到 .ip-item，避免影响其他区域 */

.ip-item {
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 4px 0;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-family: monospace;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 13px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-secondary);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-bottom: 1px solid #f0f0f0;
}

/* 将下列呈现约束限定到 .ip-item:last-child，避免影响其他区域 */

.ip-item:last-child {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-bottom: none;
}
</style>

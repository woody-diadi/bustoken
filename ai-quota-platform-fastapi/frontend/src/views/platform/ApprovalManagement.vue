<template>
  <PageContainer :title="t('approvals.pageTitle')">
    <LicensingNotice v-if="canManage" :message="licenseGate.notice('workflow.approval_templates')" :manage="authStore.isAdmin" />
    <el-tabs v-model="activeTab">
      <el-tab-pane v-if="canManage" :label="t('approvals.templates')" name="templates">
        <el-card>
          <template #header>
            <div class="flex-between">
              <span>{{ t('approvals.templateManagement') }}</span>
              <el-button type="primary" :disabled="!templatesAllowed" @click="showCreateTemplate" v-if="canManage">{{ t('approvals.createTemplate') }}</el-button>
            </div>
          </template>
          <div class="filter-row">
            <el-input v-model="query.templateKeyword" clearable :placeholder="t('approvals.templateName')" @keyup.enter="queryTemplates" />
            <FilterActions @search="queryTemplates" @reset="resetTemplateQuery" />
          </div>
          <el-table :data="templates" v-loading="loadingTemplates" stripe>
            <el-table-column prop="id" label="ID" width="60" />
            <el-table-column prop="name" :label="t('approvals.templateName')" min-width="140" />
            <el-table-column prop="code" :label="t('approvals.templateCode')" width="140" />
            <el-table-column :label="t('approvals.scope')" width="150">
              <template #default="{ row }">
                <el-tag :type="row.scope_type === 'system' ? 'info' : 'success'" size="small">
                  {{ row.scope_type === 'system' ? t('approvals.systemScope') : t('approvals.enterpriseScope') }}
                </el-tag>
                <span v-if="row.scope_type === 'enterprise' && row.enterprise_name" class="scope-enterprise">{{ row.enterprise_name }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="description" :label="t('approvals.description')" min-width="200" show-overflow-tooltip />
            <el-table-column prop="biz_type" :label="t('approvals.businessType')" width="120">
              <template #default="{ row }"><el-tag>{{ approvalBusinessTypeLabel(t, row.biz_type) }}</el-tag></template>
            </el-table-column>
            <el-table-column :label="t('approvals.adminOnly')" width="100">
              <template #default="{ row }"><el-tag v-if="row.is_admin_only" type="danger" size="small">{{ t('approvals.adminOnly') }}</el-tag></template>
            </el-table-column>
            <el-table-column :label="t('approvals.steps')" width="240">
              <template #default="{ row }"><el-tag v-for="s in row.steps" :key="s.id" size="small" class="tag-gap">{{ s.step_order }}.{{ s.approver_value }}</el-tag></template>
            </el-table-column>
            <el-table-column prop="is_active" :label="t('common.enable')" width="80">
              <template #default="{ row }"><el-switch :model-value="row.is_active" @change="(v)=>toggleTemplate(row,v)" :disabled="!canManageTemplate(row) || (!row.is_active && !templatesAllowed)" /></template>
            </el-table-column>
            <el-table-column :label="t('common.operation')" width="100">
              <template #default="{ row }"><el-button type="danger" link @click="deleteTemplate(row)" :disabled="!canManageTemplate(row)">{{ t('approvals.delete') }}</el-button></template>
            </el-table-column>
            <template #empty><EmptyState compact :description="t('common.emptyDescription')" /></template>
          </el-table>
        </el-card>
      </el-tab-pane>
      <el-tab-pane :label="t('approvals.myRequests')" name="myRequests">
        <el-card>
          <div class="filter-row">
            <el-button v-if="catalog.options.length" type="primary" @click="openApplication">{{ t('approvals.newRequest') }}</el-button>
            <el-input v-model="query.requestKeyword" clearable :placeholder="t('approvals.title')" @keyup.enter="queryRequests" />
            <el-select v-model="query.requestStatus" clearable :placeholder="t('approvals.status')">
              <el-option :label="t('approvals.statuses.pending')" value="pending" />
              <el-option :label="t('approvals.statuses.approved')" value="approved" />
              <el-option :label="t('approvals.statuses.rejected')" value="rejected" />
              <el-option :label="t('approvals.statuses.cancelled')" value="cancelled" />
            </el-select>
            <FilterActions @search="queryRequests" @reset="resetRequestQuery" />
          </div>
          <el-table :data="myRequests" v-loading="loadingMy" stripe>
            <el-table-column prop="id" label="ID" width="60" />
            <el-table-column prop="title" :label="t('approvals.title')" min-width="180">
              <template #default="{ row }">
                {{ row.title }}
                <el-tag v-if="row.supported === false && row.status === 'pending'" type="warning">{{ t('approvals.unsupported') }}</el-tag>
                <el-tag v-if="row.status === 'pending' && row.funding_status">
                  {{ t(`approvals.funding.${row.funding_status}`) }}
                </el-tag>
                <el-tag v-if="row.biz_detail?.issuance_id && isEmployee" type="success">{{ t('approvals.claim') }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="biz_type" :label="t('approvals.businessType')" width="100">
              <template #default="{ row }">{{ approvalBusinessTypeLabel(t, row.biz_type) }}</template>
            </el-table-column>
            <el-table-column prop="current_step" :label="t('approvals.currentStep')" width="80" />
            <el-table-column prop="status" :label="t('approvals.status')" width="100">
              <template #default="{ row }"><ApprovalStatusTag :status="row.status" /></template>
            </el-table-column>
            <el-table-column prop="created_at" :label="t('approvals.submittedAt')" width="180"><template #default="{ row }"><DateTimeText :value="row.created_at" /></template></el-table-column>
            <el-table-column :label="t('common.operation')" width="120">
              <template #default="{ row }">
                <el-button link @click="viewDetail(row)">{{ t('approvals.details') }}</el-button>
                <el-button v-if="row.status==='pending'" type="danger" link :disabled="busy.has(row.id)" @click="cancelReq(row)">{{ t('approvals.cancel') }}</el-button>
              </template>
            </el-table-column>
            <template #empty><EmptyState compact :description="t('common.emptyDescription')" /></template>
          </el-table>
          <AppPagination v-model:page="mine.page" v-model:page-size="mine.size" :total="mine.total" @change="fetchMyRequests" />
        </el-card>
      </el-tab-pane>
      <el-tab-pane :label="t('approvals.pendingTasks')" name="pendingTasks" v-if="!isEmployee">
        <el-card>
          <div class="filter-row">
            <el-input v-model="query.pendingKeyword" clearable :placeholder="t('approvals.title')" @keyup.enter="queryPendingTasks" />
            <FilterActions @search="queryPendingTasks" @reset="resetPendingQuery" />
          </div>
          <el-table :data="pendingTasks" v-loading="loadingPending" stripe>
            <el-table-column prop="id" label="ID" width="60" />
            <el-table-column prop="title" :label="t('approvals.title')" min-width="180">
              <template #default="{ row }">
                {{ row.title }}
                <el-tag v-if="row.supported === false && row.status === 'pending'" type="warning">{{ t('approvals.unsupported') }}</el-tag>
                <el-tag v-if="row.status === 'pending' && row.funding_status">
                  {{ t(`approvals.funding.${row.funding_status}`) }}
                </el-tag>
                <el-tag v-if="row.biz_detail?.issuance_id && isEmployee" type="success">{{ t('approvals.claim') }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="applicant_name" :label="t('approvals.applicant')" width="100" />
            <el-table-column prop="biz_type" :label="t('approvals.businessType')" width="100">
              <template #default="{ row }">{{ approvalBusinessTypeLabel(t, row.biz_type) }}</template>
            </el-table-column>
            <el-table-column prop="current_step" :label="t('approvals.currentStep')" width="80" />
            <el-table-column prop="created_at" :label="t('approvals.submittedAt')" width="180"><template #default="{ row }"><DateTimeText :value="row.created_at" /></template></el-table-column>
            <el-table-column :label="t('approvals.amount')" min-width="130">
              <template #default="{ row }">{{ row.biz_detail?.amount_quota_eq || '—' }}</template>
            </el-table-column>
            <el-table-column :label="t('common.operation')" min-width="210">
              <template #default="{ row }">
                <el-button v-if="row.funding_needed && row.funding_status !== 'pending'" type="primary" link :disabled="busy.has(row.id)" @click="requestFunding(row)">
                  {{ t(row.biz_detail.project_id ? 'approvals.askProject' : 'approvals.askFinance') }}
                </el-button>
                <el-button v-else type="success" link :disabled="busy.has(row.id) || row.funding_status === 'pending'" @click="decide(row, true)">
                  {{ t(row.funding_status === 'approved' ? 'approvals.confirmOriginal' : 'approvals.actions.approved') }}
                </el-button>
                <el-button type="danger" link :disabled="busy.has(row.id) || row.funding_status === 'pending'" @click="decide(row, false)">{{ t('approvals.actions.rejected') }}</el-button>
                <el-button link @click="viewDetail(row)">{{ t('approvals.details') }}</el-button>
              </template>
            </el-table-column>
            <template #empty><EmptyState compact :description="t('common.emptyDescription')" /></template>
          </el-table>
          <AppPagination v-model:page="pending.page" v-model:page-size="pending.size" :total="pending.total" @change="fetchPendingTasks" />
        </el-card>
      </el-tab-pane>
      <el-tab-pane :label="t('approvals.workflowToggle')" name="workflowToggle" v-if="canManage">
        <el-card>
          <template #header><span>{{ t('approvals.workflowToggle') }}</span></template>
          <el-table :data="workflowStatus" v-loading="loadingWF">
            <el-table-column prop="code" :label="t('approvals.templateCode')" width="180" />
            <el-table-column :label="t('approvals.status')" width="200">
              <template #default="{ row }">
                <el-switch :model-value="row.enabled" :disabled="!row.enabled && !templatesAllowed" @change="(v)=>toggleWorkflow(row,v)" />
                <span class="ml-10">{{ row.enabled ? t('approvals.enabled') : t('approvals.disabled') }}</span>
              </template>
            </el-table-column>
            <el-table-column :label="t('approvals.description')"><template #default="{ row }">{{ t('approvals.workflowDescription', { code: row.code }) }}</template></el-table-column>
            <template #empty><EmptyState compact :description="t('common.emptyDescription')" /></template>
          </el-table>
        </el-card>
      </el-tab-pane>
    </el-tabs>
    <el-dialog v-model="applicationVisible" :title="t('approvals.newRequest')" width="min(540px, 95vw)" :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent="submitApplication">
        <el-form-item :label="t('approvals.businessType')" required>
          <el-select v-model="form.template" @change="resetDetails">
            <el-option v-for="option in catalog.options" :key="option.template_code" :value="option.template_code"
              :label="option.biz_type === 'employee_quota' ? t('approvals.employeeQuota') : option.name" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('approvals.title')" required><el-input v-model.trim="form.title" maxlength="256" /></el-form-item>
        <template v-if="selected?.biz_type === 'employee_quota'">
          <el-form-item :label="t('approvals.target')" required>
            <el-select v-model="form.target" filterable :no-data-text="t('approvals.noAccounts')">
              <el-option v-for="(target, index) in selected.targets" :key="index" :value="index"
                :label="target.access_key_id ? target.label : t('approvals.newKey', { name: target.label })" />
            </el-select>
          </el-form-item>
          <template v-if="target && !target.access_key_id">
            <el-form-item :label="t('approvals.keyName')" required><el-input v-model.trim="form.keyName" maxlength="128" /></el-form-item>
            <el-form-item :label="t('approvals.protocols')" required>
              <el-checkbox-group v-model="form.clients">
                <el-checkbox v-for="client in selected.client_types" :key="client" :value="client">{{ client }}</el-checkbox>
              </el-checkbox-group>
            </el-form-item>
          </template>
        </template>
        <el-form-item v-if="selected?.required_fields.includes('amount_quota_eq')" :label="t('approvals.amount')" required>
          <el-input v-model.trim="form.amount" inputmode="decimal" maxlength="30" />
        </el-form-item>
        <el-form-item v-for="field in ids" :key="field" :label="t(`approvals.fields.${field}`)" required>
          <el-input v-model.trim="form.ids[field]" inputmode="numeric" maxlength="16" />
        </el-form-item>
        <el-checkbox v-if="selected?.biz_type === 'cost_version_publish'" v-model="form.supersede">{{ t('approvals.supersede') }}</el-checkbox>
        <el-form-item :label="t('approvals.description')"><el-input v-model="form.description" type="textarea" maxlength="1024" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applicationVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="sending" :disabled="!validRequest" @click="submitApplication">{{ t('approvals.submit') }}</el-button>
      </template>
    </el-dialog>
    <WorkflowPanel v-model:workflow-visible="detailVisible" :approval-request="detailData" @refresh="fetchMyRequests" />
    <el-dialog v-model="createVisible" :title="t('approvals.createTemplateTitle')" width="550px" :close-on-press-escape="true">
      <el-form ref="createFormRef" :model="createForm" label-position="top" scroll-to-error @keydown.enter="handleCreateEnter">
        <el-form-item :label="t('approvals.templateName')" prop="name" :rules="[{required:true}]"><el-input v-model="createForm.name" /></el-form-item>
        <el-form-item :label="t('approvals.templateCode')" prop="code" :rules="[{required:true}]"><el-input v-model="createForm.code" /></el-form-item>
        <el-form-item v-if="authStore.isAdmin" :label="t('approvals.scope')" prop="scope_type">
          <el-select v-model="createForm.scope_type" @change="createForm.steps = []">
            <el-option :label="t('approvals.systemScope')" value="system" />
            <el-option :label="t('approvals.enterpriseScope')" value="enterprise" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="authStore.isAdmin && createForm.scope_type === 'enterprise'" :label="t('approvals.enterprise')" prop="enterprise_id" :rules="[{required:true, message:t('common.selectPlaceholder')}]">
          <LazyRemoteSelect v-model="createForm.enterprise_id" :load-options="enterpriseLookup" label-key="name" value-key="id" />
        </el-form-item>
        <el-form-item :label="t('approvals.description')"><el-input v-model="createForm.description" type="textarea" :rows="2" /></el-form-item>
        <el-form-item :label="t('approvals.businessType')" prop="biz_type" :rules="[{required:true}]">
          <el-select v-model="createForm.biz_type">
            <el-option v-for="kind in catalog.template_types" :key="kind" :label="approvalBusinessTypeLabel(t, kind)" :value="kind" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('approvals.steps')">
          <div v-for="(s,i) in createForm.steps" :key="i" class="step-row">
            <el-tag>{{ t('approvals.step', { number: i + 1 }) }}</el-tag>
            <el-select v-model="s.approver_type" class="w-140" @change="s.approver_value = ''">
              <el-option :label="t('approvals.role')" value="role" />
              <el-option v-if="createForm.scope_type === 'enterprise'" :label="t('approvals.specifiedUser')" value="user" />
            </el-select>
            <LazyRemoteSelect
              v-if="s.approver_type === 'user'"
              :model-value="s.approver_value ? Number(s.approver_value) : null"
              :load-options="userLookup"
              label-key="username"
              value-key="id"
              :placeholder="t('approvals.approverPlaceholder')"
              class="w-180"
              @update:model-value="s.approver_value = $event == null ? '' : String($event)"
            />
            <el-select v-else v-model="s.approver_value" class="w-180">
              <el-option v-for="role in catalog.approver_roles" :key="role" :value="role"
                :label="t(role === 'finance_admin' ? 'roles.financeAdmin' : 'roles.enterpriseOwner')" />
            </el-select>
            <el-button type="danger" :icon="'Delete'" circle size="small" @click="createForm.steps.splice(i,1)" />
          </div>
          <el-button size="small" @click="createForm.steps.push({step_order:createForm.steps.length+1,approver_type:'role',approver_value:'',is_parallel:false,timeout_hours:48})">{{ t('approvals.addStep') }}</el-button>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible=false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :disabled="!templatesAllowed" @click="submitCreate" :loading="submitting">{{ t('common.add') }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>
<script setup>
/**
 * 审批工作流页面逻辑。
 *
 * 为什么需要审批工作流？
 * 当企业需要控制资源消耗时，可以通过审批流限制用户的额度变更等敏感操作。
 * 例如：员工申请增加额度 → 部门主账号审批 → 企业主账号审批。
 *
 * 审批流程：
 *   1. 用户发起申请（系统自动创建审批请求）
 *   2. 按照模板定义的步骤依次审批
 *   3. 所有步骤通过 → 申请生效 | 任一步骤驳回 → 申请终止
 */
import { ref, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../utils/request'
import { useAuthStore } from '../../stores/auth'
import WorkflowPanel from './WorkflowPanel.vue'
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import { createIdempotencyKey } from '../../utils/idempotency'
import ApprovalStatusTag from '../../components/common/ApprovalStatusTag.vue'
import DateTimeText from '../../components/common/DateTimeText.vue'
import EmptyState from '../../components/common/EmptyState.vue'
import FilterActions from '../../components/common/FilterActions.vue'
import PageContainer from '../../components/common/PageContainer.vue'
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
import { useI18n } from '../../composables/useI18n.js'
import { approvalBusinessTypeLabel } from '../../utils/approvalDisplay'
import { createEnterSubmitHandler } from '../../utils/formEvents'
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
import LicensingNotice from '../../components/LicensingNotice.vue'
const authStore = useAuthStore()
const { t } = useI18n()
const licenseGate = useLicensingCapabilities()
const templatesAllowed = computed(() => licenseGate.allowed('workflow.approval_templates'))
async function ensureTemplates() {
  if (await licenseGate.ensure('workflow.approval_templates')) return true
  ElMessage.warning(licenseGate.reason('workflow.approval_templates'))
  return false
}
const activeTab = ref(authStore.isEmployee ? 'myRequests' : (authStore.isAdmin || authStore.isEnterpriseOwner) ? 'templates' : 'pendingTasks')  // 当前激活的标签页
const isEmployee = computed(() => authStore.isEmployee)
const busy = ref(new Set())
const canManage = computed(() => authStore.isAdmin || authStore.isEnterpriseOwner)
const loadingTemplates = ref(false), templates = ref([])       // 审批模板列表及加载状态
const loadingMy = ref(false), myRequests = ref([])             // 我的申请列表及加载状态
const loadingPending = ref(false), pendingTasks = ref([])      // 待我审批的任务列表及加载状态
const loadingWF = ref(false), workflowStatus = ref([])         // 工作流启用/禁用状态（企业主专用）
const detailVisible = ref(false), detailData = ref(null)       // 审批详情面板的显示状态和数据
const createVisible = ref(false), submitting = ref(false), createFormRef = ref(null)  // 新建模板对话框相关状态
const createForm = ref({ name: '', code: '', description: '', biz_type: 'quota_change', scope_type: 'system', enterprise_id: null, steps: [] })  // 新建模板表单数据
const query = ref({ templateKeyword: '', requestKeyword: '', requestStatus: '', pendingKeyword: '' })
const userLookup = createLookupLoader('users')
/** 处理 canManageTemplate 相关的页面状态与交互。 */
const canManageTemplate = (template) => authStore.isAdmin
  || (template?.scope_type === 'enterprise'
    && authStore.enterpriseId != null
    && String(template.enterprise_id) === String(authStore.enterpriseId))
/** 获取审批模板列表，供企业主/管理员管理审批流配置 */
const fetchTemplates = async (params = {}) => { loadingTemplates.value = true; try { const res = await request.get('/approval/templates', { params }); if (res.code === 200) templates.value = res.data } finally { loadingTemplates.value = false } }
const catalog = ref({ options: [], template_types: [], approver_roles: [] })
const applicationVisible = ref(false)
const sending = ref(false)
const form = ref({ ids: {} })
const selected = computed(() => catalog.value.options.find(item => item.template_code === form.value.template))
const target = computed(() => selected.value?.targets?.[form.value.target])
const ids = computed(() => (selected.value?.required_fields || []).filter(id => id.endsWith('_id') && id !== 'source_quota_account_id'))
const validRequest = computed(() => {
  const data = form.value
  if (!selected.value || !data.title || ids.value.some(id => !/^[1-9]\d*$/.test(data.ids[id]) || !Number.isSafeInteger(Number(data.ids[id])))) return false
  if (selected.value.required_fields.includes('amount_quota_eq') && (!/^\d+(\.\d{1,12})?$/.test(data.amount) || Number(data.amount) <= 0)) return false
  return selected.value.biz_type !== 'employee_quota' || Boolean(target.value && (target.value.access_key_id || (data.keyName && data.clients.length)))
})
async function loadCatalog() {
  const res = await request.get('/approval/catalog')
  if (res.code === 200) catalog.value = res.data
}
function resetDetails() {
  Object.assign(form.value, { ids: {}, target: null, clients: [], amount: '', keyName: '', supersede: false })
}
async function openApplication() {
  await loadCatalog()
  form.value = { template: catalog.value.options[0]?.template_code, title: '', description: '' }
  resetDetails()
  applicationVisible.value = true
}
async function submitApplication() {
  if (!validRequest.value || sending.value) return
  const data = form.value
  const detail = Object.fromEntries(ids.value.map(id => [id, Number(data.ids[id])]))
  if (data.amount) detail.amount_quota_eq = data.amount
  if (selected.value.biz_type === 'cost_version_publish') detail.supersede_active = data.supersede
  if (target.value) {
    detail.source_quota_account_id = target.value.source_quota_account_id
    if (target.value.access_key_id) detail.access_key_id = target.value.access_key_id
    else Object.assign(detail, { key_name: data.keyName, allowed_client_types: data.clients })
  }
  sending.value = true
  try {
    const res = await request.post('/approval/requests', {
      template_code: data.template, title: data.title, description: data.description,
      biz_type: selected.value.biz_type, biz_detail: detail
    })
    if (res.code === 200) {
      applicationVisible.value = false
      ElMessage.success(t('approvals.sent'))
      await queryRequests()
    }
  } finally { sending.value = false }
}
const mine = ref({ page: 1, size: 20, total: 0, serial: 0 })
const pending = ref({ page: 1, size: 20, total: 0, serial: 0 })
async function fetchTasks(own) {
  const state = own ? mine.value : pending.value
  const loading = own ? loadingMy : loadingPending
  const rows = own ? myRequests : pendingTasks
  const serial = ++state.serial
  loading.value = true
  try {
    const params = {
      page: state.page, per_page: state.size,
      keyword: (own ? query.value.requestKeyword : query.value.pendingKeyword) || undefined,
      status: own ? query.value.requestStatus || undefined : undefined
    }
    const res = await request.get(own ? '/approval/tasks/my' : '/approval/tasks/pending', { params })
    if (state.serial !== serial || res.code !== 200) return
    state.total = res.data.total
    const last = Math.max(1, Math.ceil(state.total / state.size))
    if (state.page > last) {
      state.page = last
      return await fetchTasks(own)
    }
    rows.value = res.data.data
  } catch (error) {
    if (state.serial === serial) rows.value = []
    throw error
  } finally {
    if (state.serial === serial) loading.value = false
  }
}
const fetchMyRequests = () => fetchTasks(true)
const fetchPendingTasks = () => fetchTasks(false)
const queryTemplates = () => fetchTemplates({ keyword: query.value.templateKeyword || undefined })
const resetTemplateQuery = () => { query.value.templateKeyword = ''; queryTemplates() }
const queryRequests = () => { mine.value.page = 1; return fetchMyRequests() }
const resetRequestQuery = () => { query.value.requestKeyword = ''; query.value.requestStatus = ''; queryRequests() }
const queryPendingTasks = () => { pending.value.page = 1; return fetchPendingTasks() }
const resetPendingQuery = () => { query.value.pendingKeyword = ''; queryPendingTasks() }
/** 获取各工作流的启用/禁用状态，仅企业主可见，用于控制审批流是否生效 */
const fetchWorkflowStatus = async () => { loadingWF.value = true; try { const res = await request.get('/approval/workflows/status'); if (res.code === 200) { const data = res.data || {}; workflowStatus.value = Object.entries(data).map(([code, enabled]) => ({ code, enabled })) } } finally { loadingWF.value = false } }
/** 模板启用/禁用切换，失败时回滚本地状态以保持与服务端一致 */
const toggleTemplate = async (row, val) => {
  if (val && !await ensureTemplates()) return
  if (!canManageTemplate(row)) return
  try { const res = await request.put(`/approval/templates/${row.id}/toggle`, { is_active: val }); if (res.code === 200) { row.is_active = val; ElMessage.success(val ? t('approvals.enabled') : t('approvals.disabled')) } } catch { row.is_active = !val }
}
/** 删除模板，需要二次确认以防误操作，成功后刷新模板列表 */
const deleteTemplate = async (row) => {
  if (!canManageTemplate(row)) return
  try { await ElMessageBox.confirm(t('approvals.messages.deleteTemplate'), t('common.hint'), { type: 'warning' }); const res = await request.delete(`/approval/templates/${row.id}`); if (res.code === 200) { ElMessage.success(t('approvals.messages.templateDeleted')); fetchTemplates() } } catch (e) { if (e !== 'cancel') console.error(e) }
}
/** 重置表单并打开新建模板对话框 */
const showCreateTemplate = async () => {
  if (!await ensureTemplates()) return
  createForm.value = {
    name: '',
    code: '',
    description: '',
    biz_type: 'quota_change',
    scope_type: authStore.isAdmin ? 'system' : 'enterprise',
    enterprise_id: null,
    steps: [{ step_order: 1, approver_type: 'role', approver_value: 'finance_admin', is_parallel: false, timeout_hours: 48 }]
  }
  createVisible.value = true
}
/** 提交新建模板，先校验表单再发送请求，步骤的 step_order 按数组下标自动编号 */
const submitCreate = async () => {
  if (!await ensureTemplates()) return
  try { await createFormRef.value.validate() } catch { return }
  if (!createForm.value.steps.length || createForm.value.steps.some(step => !step.approver_value)) return ElMessage.warning(t('approvals.stepRequired'))
  submitting.value = true
  try {
    const body = {
      ...createForm.value,
      enterprise_id: createForm.value.scope_type === 'enterprise' ? createForm.value.enterprise_id : null,
      steps: createForm.value.steps.map((s, i) => ({ ...s, step_order: i + 1 }))
    }
    const res = await request.post('/approval/templates', body)
    if (res.code === 200) { ElMessage.success(t('approvals.messages.templateCreated')); createVisible.value = false; fetchTemplates(); loadCatalog() }
  } finally { submitting.value = false }
}
const handleCreateEnter = createEnterSubmitHandler(submitCreate)
/** 获取申请详情并打开 WorkflowPanel 面板，展示审批时间线 */
const viewDetail = async (row) => { try { const res = await request.get(`/approval/requests/${row.id}`); if (res.code === 200) { detailData.value = res.data; detailVisible.value = true } } catch (e) { console.error(e) } }
async function withDecision(row, prompt, send) {
  if (busy.value.has(row.id)) return
  busy.value.add(row.id)
  try {
    let answer
    try {
      answer = await prompt()
    } catch (reason) {
      if (reason === 'cancel' || reason === 'close') return
      throw reason
    }
    try {
      await send(answer)
    } catch (error) {
      if (!error?.response) ElMessage.warning(t('approvals.unknownResult'))
    } finally {
      await Promise.allSettled([fetchMyRequests(), ...(!isEmployee.value ? [fetchPendingTasks()] : [])])
    }
  } finally {
    busy.value.delete(row.id)
  }
}
const cancelReq = row => withDecision(row,
  () => ElMessageBox.confirm(t('approvals.messages.cancelRequest'), t('common.hint'), { type: 'warning' }),
  async () => {
    const res = await request.put(`/approval/requests/${row.id}/cancel`)
    if (res.code === 200) ElMessage.success(t('approvals.messages.requestCancelled'))
  })
const decide = (row, approve) => withDecision(row,
  () => ElMessageBox.prompt(
    t(approve ? 'approvals.messages.approvalComment' : 'approvals.messages.rejectReason'),
    t(approve ? 'approvals.messages.approvalTitle' : 'approvals.messages.rejectTitle') + ' · ' + row.title,
    {
      inputType: 'textarea',
      inputValidator: value => (approve || Boolean(value?.trim())) && (value?.length || 0) <= 2000 || t('approvals.commentValidation'),
      inputPlaceholder: t(approve ? 'approvals.messages.approvalCommentPlaceholder' : 'approvals.messages.rejectReasonPlaceholder'),
      confirmButtonText: t(approve ? 'approvals.actions.approved' : 'approvals.actions.rejected')
    }
  ),
  async ({ value }) => {
    const decision = {
      comment: value?.trim() || '', expected_step: row.current_step,
      expected_version: row.version, decision_id: createIdempotencyKey('approval')
    }
    const res = approve
      ? await request.put(`/approval/requests/${row.id}/approve`, decision)
      : await request.put(`/approval/requests/${row.id}/reject`, decision)
    if (res.code === 200) ElMessage.success(t(approve ? 'approvals.messages.approved' : 'approvals.messages.rejected'))
  })
const requestFunding = row => withDecision(row,
  () => ElMessageBox.confirm(t('approvals.fundingConfirm', { amount: row.funding_needed }),
    t(row.biz_detail.project_id ? 'approvals.askProject' : 'approvals.askFinance')),
  async () => {
    const res = await request.post(`/approval/requests/${row.id}/funding`, { expected_version: row.version })
    if (res.code === 200) ElMessage.success(t('approvals.sent'))
  })
/** 企业主切换工作流启用/禁用状态，控制对应业务类型是否走审批流程 */
const toggleWorkflow = async (row, val) => {
  if (val && !await ensureTemplates()) return
  try { const res = await request.put(`/approval/workflows/${row.code}/toggle`, { is_active: val }); if (res.code === 200) { ElMessage.success(t('approvals.messages.workflowUpdated', { action: val ? t('common.enable') : t('common.disable') })); row.enabled = val } } catch (e) { console.error(e) }
}
onMounted(() => {
  loadCatalog()
  fetchMyRequests()
  if (!isEmployee.value) fetchPendingTasks()
  if (canManage.value) {
    fetchTemplates()
    fetchWorkflowStatus()
  }
})
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.flex-between { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .filter-row，避免影响其他区域 */
.filter-row { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; }
/* 将下列呈现约束限定到 .filter-row .el-input，避免影响其他区域 */
.filter-row .el-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 240px; }
/* 将下列呈现约束限定到 .filter-row .el-select，避免影响其他区域 */
.filter-row .el-select { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 150px; }
/* 将下列呈现约束限定到 .tag-gap，避免影响其他区域 */
.tag-gap { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 2px; }
/* 将下列呈现约束限定到 .ml-10，避免影响其他区域 */
.ml-10 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 10px; }
/* 将下列呈现约束限定到 .scope-enterprise，避免影响其他区域 */
.scope-enterprise { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 2px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .section-title，避免影响其他区域 */
.section-title { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 16px 0 8px; }
/* 将下列呈现约束限定到 .step-row，避免影响其他区域 */
.step-row { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 8px; }
/* 将下列呈现约束限定到 .w-140，避免影响其他区域 */
.w-140 { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 140px; }
/* 将下列呈现约束限定到 .w-180，避免影响其他区域 */
.w-180 { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 180px; }
</style>

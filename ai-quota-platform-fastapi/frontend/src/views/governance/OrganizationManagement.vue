<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    layout="domain-page"
    :title="t('organization.title')"
    :subtitle="t('organization.description')"
    :busy="loading"
    :error-message="loadError"
    @retry="loadAll"
  >
    <!-- 品牌页签复用品牌模块已有翻译，避免动态构造不存在的组织翻译键。 -->
    <template #before><!-- 用 BreadcrumbBar 组织此区域的内容层级与展示边界 --><BreadcrumbBar :items="[{ label: t('menu.groups.supply') }, { label: t('organization.title') }, { label: tab === 'branding' ? t('brand.title') : t(`organization.tabs.${tab}`) }]" /></template>
    <!-- Recover the original money request before starting another operation. -->
    <QuotaMutationRecovery @completed="finishQuotaMutation" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" class="enterprise-input" :load-options="enterpriseLookup" :placeholder="t('organization.enterpriseId')" @change="handleEnterpriseChange" />
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 queryKeyword；处理 keyup 事件 --><el-input v-model="queryKeyword" clearable :placeholder="t('organization.filters.keyword')" class="query-input" @keyup.enter="applyFilters" />
      <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions :search-icon="Search" @search="applyFilters" @reset="resetFilters">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :title="t('organization.refresh')" :aria-label="t('organization.refresh')" @click="loadAll" />
      </FilterActions>
    </template>

    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 tab --><el-tabs v-model="tab">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；在 auth.isAdmin 时显示 --><el-tab-pane v-if="auth.isAdmin" :label="t('organization.tabs.enterprises')" name="enterprises">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.counts.enterprises', { count: enterprisePagination.total }) }}</span><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="Plus" @click="openCreateEnterprise">{{ t('organization.actions.createEnterprise') }}</el-button></TableToolbar>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="enterprises" v-loading="loading">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('organization.columns.code')" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('organization.columns.name')" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="contact_name" :label="t('organization.columns.contactName')" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="contact_email" :label="t('organization.columns.contactEmail')" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.status')" width="120">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-switch
                :model-value="row.is_active"
                :active-text="t('organization.options.status.active')"
                :inactive-text="t('organization.options.status.disabled')"
                :loading="enterpriseToggleId === row.id"
                :disabled="enterpriseToggleId !== null"
                @change="value => toggleEnterprise(row, value)"
              />
            </template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.operation')" width="90">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-button link type="primary" @click="openEditEnterprise(row)">{{ t('common.edit') }}</el-button>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 enterprisePagination.page；绑定 enterprisePagination.pageSize；处理 size-change … --><AppPagination v-model:page="enterprisePagination.page" v-model:page-size="enterprisePagination.pageSize" :page-sizes="[20, 50, 100]" :total="enterprisePagination.total" @size-change="enterprisePagination.page = 1" @change="loadEnterprises" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('organization.tabs.departments')" name="departments">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.counts.departments', { count: departmentPagination.total }) }}</span><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManageOrganization 时显示；处理 click 事件 --><el-button v-if="canManageOrganization" type="primary" :icon="Plus" @click="openCreateDepartment">{{ t('organization.actions.createDepartment') }}</el-button></TableToolbar>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="departments" v-loading="loading">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.enterprise')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ enterpriseDisplayName(row) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('organization.columns.code')" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('organization.columns.name')" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.parentDepartment')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ departmentName(row.parent_department_id) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.adminUser')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ userName(row.admin_user_id) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.status')" width="160">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-switch
                v-if="canManageOrganization && row.status !== 'archived'"
                :model-value="row.status === 'active'"
                :active-text="t('organization.options.status.active')"
                :inactive-text="t('organization.options.status.disabled')"
                :loading="departmentToggleId === row.id"
                :disabled="departmentToggleId !== null"
                @change="value => toggleDepartment(row, value)"
              />
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ valueLabel('status', row.status) }}</span>
            </template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canManageOrganization 时显示 --><el-table-column v-if="canManageOrganization" :label="t('common.operation')" width="90">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-button link type="primary" @click="openEditDepartment(row)">{{ t('common.edit') }}</el-button>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 departmentPagination.page；绑定 departmentPagination.pageSize；处理 size-change … --><AppPagination v-model:page="departmentPagination.page" v-model:page-size="departmentPagination.pageSize" :page-sizes="[20, 50, 100]" :total="departmentPagination.total" @size-change="departmentPagination.page = 1" @change="loadDepartments" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('organization.tabs.projects')" name="projects">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.counts.projects', { count: projectPagination.total }) }}</span><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canCreateProject 时显示；处理 click 事件 --><el-button v-if="canCreateProject" type="primary" :icon="Plus" @click="openCreateProject">{{ t('organization.actions.createProject') }}</el-button></TableToolbar>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="projects" v-loading="loading">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.enterprise')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ enterpriseDisplayName(row) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('organization.columns.code')" min-width="130" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('organization.columns.name')" min-width="170" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.projectManager')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ userName(row.project_manager_id) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.lifecycle')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="lifecycleTagType(row.lifecycle)">{{ valueLabel('lifecycle', row.lifecycle) }}</el-tag></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.startAt')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.start_at" /></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.endAt')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.end_at" /></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.operation')" width="260">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-button link type="primary" @click="openProject(row)">{{ canManageProject(row) ? t('organization.actions.quotaManage') : t('organization.actions.quotaView') }}</el-button>
              <el-button v-if="canManageOrganization && row.lifecycle === 'planned'" link type="success" @click="activateProject(row)">{{ t('organization.actions.activateProject') }}</el-button>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canEndProject(row) && ['planned', 'active'].inc… 时显示；处理 click 事件 --><el-button v-if="canEndProject(row) && ['planned', 'active'].includes(row.lifecycle)" link type="danger" @click="endProject(row)">{{ t('organization.actions.endProject') }}</el-button>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canEndProject(row) && row.lifecycle === 'closin… 时显示；处理 click 事件 --><el-button v-if="canEndProject(row) && row.lifecycle === 'closing'" link type="danger" @click="closeProject(row)">{{ t('organization.actions.closeProject') }}</el-button>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canCreateSuccessor && row.lifecycle === 'comple… 时显示；处理 click 事件 --><el-button v-if="canCreateSuccessor && row.lifecycle === 'completed'" link type="primary" @click="openSuccessorDialog(row)">{{ t('organization.actions.createSuccessor') }}</el-button>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 projectPagination.page；绑定 projectPagination.pageSize；处理 size-change 事件；处理 … --><AppPagination v-model:page="projectPagination.page" v-model:page-size="projectPagination.pageSize" :page-sizes="[20, 50, 100]" :total="projectPagination.total" @size-change="projectPagination.page = 1" @change="loadProjects" />
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；在 auth.isAdmin || auth.isEnterpriseOwner 时显示 --><el-tab-pane v-if="auth.isAdmin || auth.isEnterpriseOwner" :label="t('brand.title')" name="branding">
        <!-- 用 BrandEditor 组织此区域的内容层级与展示边界 --><BrandEditor scope="enterprise" :enterprise-id="auth.isAdmin ? enterpriseId : null" />
      </el-tab-pane>
    </el-tabs>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 enterpriseDialog；处理 closed 事件 --><el-dialog v-model="enterpriseDialog" :title="enterpriseEditId ? t('organization.dialogs.editEnterprise') : t('organization.dialogs.createEnterprise')" width="600px" @closed="resetEnterpriseForm">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 enterpriseForm.code --><el-input v-model="enterpriseForm.code" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 enterpriseForm.name --><el-input v-model="enterpriseForm.name" /></el-form-item>
        <!-- Business timezone is configured once at enterprise creation, independent of the operator browser. -->
        <!-- 企业账期时区从服务端目录选择，编辑时保留不可变约束。 -->
        <el-form-item :label="t('common.businessTimezone')"><!-- 用 BusinessTimezoneSelect 组织此区域的内容层级与展示边界；绑定 enterpriseForm.financial_timezone --><BusinessTimezoneSelect v-model="enterpriseForm.financial_timezone" :disabled="!!enterpriseEditId" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.contactName')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 enterpriseForm.contact_name --><el-input v-model="enterpriseForm.contact_name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.contactEmail')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 enterpriseForm.contact_email --><el-input v-model="enterpriseForm.contact_email" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="enterpriseDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="saveEnterprise">{{ t('common.save') }}</el-button></template>
    </el-dialog>

    <!-- 关闭后销毁表单校验实例，避免取消后重新打开仍显示旧错误。 -->
    <el-dialog v-model="departmentDialog" :title="departmentEditId ? t('organization.dialogs.editDepartment') : t('organization.dialogs.createDepartment')" width="620px" destroy-on-close @closed="resetDepartmentForm">
      <!-- 部门必填与长度约束在请求前反馈，服务端仍独立校验所有输入。 -->
      <el-form ref="departmentFormRef" :model="departmentForm" :rules="departmentRules" :validate-on-rule-change="false" label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item prop="code" :label="t('organization.fields.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 departmentForm.code --><el-input v-model.trim="departmentForm.code" :maxlength="64" :disabled="!!departmentEditId" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item prop="name" :label="t('organization.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 departmentForm.name --><el-input v-model.trim="departmentForm.name" :maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.parentDepartment')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 departmentForm.parent_department_id --><LazyRemoteSelect :key="`organization-parent-${enterpriseId || 'all'}-${departmentEditId || 'new'}`" v-model="departmentForm.parent_department_id" :load-options="parentDepartmentLookup" clearable /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.adminUser')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 departmentForm.admin_user_id --><LazyRemoteSelect :key="`organization-department-admin-${enterpriseId || 'all'}`" v-model="departmentForm.admin_user_id" :load-options="departmentAdminLookup" clearable /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="departmentDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="saveDepartment">{{ t('common.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 projectDialog；处理 closed 事件 --><el-dialog v-model="projectDialog" :title="t('organization.dialogs.createProject')" width="680px" @closed="resetProjectForm">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectForm.code --><el-input v-model="projectForm.code" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectForm.name --><el-input v-model="projectForm.name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.projectManager')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 projectForm.project_manager_id --><LazyRemoteSelect :key="`organization-project-manager-${enterpriseId || 'all'}`" v-model="projectForm.project_manager_id" :load-options="projectManagerLookup" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.description')" class="span-2"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectForm.description --><el-input v-model="projectForm.description" type="textarea" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="createProject">{{ t('organization.actions.create') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 successorDialog --><el-dialog v-model="successorDialog" :title="t('organization.dialogs.createSuccessor', { name: successorSource?.name || '' })" width="680px">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" show-icon :title="t('organization.messages.successorNote')" class="successor-note" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 successorForm.code --><el-input v-model="successorForm.code" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 successorForm.name --><el-input v-model="successorForm.name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.projectManager')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 successorForm.project_manager_id --><LazyRemoteSelect :key="`organization-successor-manager-${enterpriseId || 'all'}`" v-model="successorForm.project_manager_id" :load-options="projectManagerLookup" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.description')" class="span-2"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 successorForm.description --><el-input v-model="successorForm.description" type="textarea" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="successorDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="createSuccessor">{{ t('organization.actions.create') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 projectAllocationDialog --><el-dialog v-model="projectAllocationDialog" :title="t('organization.dialogs.projectAllocation')" width="620px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectAllocationForm.amount --><el-input v-model="projectAllocationForm.amount" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.operationReason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 projectAllocationForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="projectAllocationForm.operationReasonCode" scene="project_quota_allocation" :enterprise-id="reasonEnterpriseId" @change="item => setReasonPolicy(projectAllocationForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 projectAllocationForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="projectAllocationForm.notePolicy !== 'forbidden'" :label="t('organization.fields.note')" :required="projectAllocationForm.notePolicy === 'required'"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectAllocationForm.note --><el-input v-model="projectAllocationForm.note" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectAllocationDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="allocateProject">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 projectCreditDialog --><el-dialog v-model="projectCreditDialog" :title="t('organization.dialogs.projectCredit')" width="620px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectCreditForm.amount --><el-input v-model="projectCreditForm.amount" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.operationReason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 projectCreditForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="projectCreditForm.operationReasonCode" scene="project_quota_adjustment_credit" :enterprise-id="reasonEnterpriseId" @change="item => setReasonPolicy(projectCreditForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 projectCreditForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="projectCreditForm.notePolicy !== 'forbidden'" :label="t('organization.fields.note')" :required="projectCreditForm.notePolicy === 'required'"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectCreditForm.note --><el-input v-model="projectCreditForm.note" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectCreditDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="adjustProject('credit')">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 projectDebitDialog --><el-dialog v-model="projectDebitDialog" :title="t('organization.dialogs.projectDebit')" width="620px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectDebitForm.amount --><el-input v-model="projectDebitForm.amount" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.operationReason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 projectDebitForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="projectDebitForm.operationReasonCode" scene="project_quota_adjustment_debit" :enterprise-id="reasonEnterpriseId" @change="item => setReasonPolicy(projectDebitForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 projectDebitForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="projectDebitForm.notePolicy !== 'forbidden'" :label="t('organization.fields.note')" :required="projectDebitForm.notePolicy === 'required'"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectDebitForm.note --><el-input v-model="projectDebitForm.note" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectDebitDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="adjustProject('debit')">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 projectDepartmentDialog --><el-dialog v-model="projectDepartmentDialog" :title="t('organization.dialogs.projectDepartmentAllocation')" width="660px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.department')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 projectDepartmentForm.department_id --><LazyRemoteSelect :key="`organization-dialog-department-${selectedProject?.id}`" v-model="projectDepartmentForm.department_id" :load-options="projectDepartmentLookup" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectDepartmentForm.amount --><el-input v-model="projectDepartmentForm.amount" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.operationReason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 projectDepartmentForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="projectDepartmentForm.operationReasonCode" scene="project_department_allocation" :enterprise-id="reasonEnterpriseId" @change="item => setReasonPolicy(projectDepartmentForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 projectDepartmentForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="projectDepartmentForm.notePolicy !== 'forbidden'" :label="t('organization.fields.note')" :required="projectDepartmentForm.notePolicy === 'required'"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectDepartmentForm.note --><el-input v-model="projectDepartmentForm.note" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectDepartmentDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="allocateDepartment">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 projectCloseDialog --><el-dialog v-model="projectCloseDialog" :title="t('organization.dialogs.projectClose')" width="680px">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="warning" :closable="false" show-icon :title="t('organization.messages.closeRiskTitle')" />
      <!-- 用 ul 组织此区域的内容层级与展示边界 --><ul class="risk-list">
        <!-- 用 li 组织此区域的内容层级与展示边界 --><li>{{ t('organization.messages.closeRiskKeys') }}</li>
        <!-- 用 li 组织此区域的内容层级与展示边界 --><li>{{ t('organization.messages.closeRiskBalances') }}</li>
        <!-- 用 li 组织此区域的内容层级与展示边界 --><li>{{ t('organization.messages.closeRiskReason') }}</li>
        <!-- 用 li 组织此区域的内容层级与展示边界 --><li>{{ t('organization.messages.closeRiskIrreversible') }}</li>
      </ul>
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('organization.fields.operationReason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 projectCloseForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="projectCloseForm.operationReasonCode" scene="project_close" :enterprise-id="reasonEnterpriseId" @change="item => setReasonPolicy(projectCloseForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 projectCloseForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="projectCloseForm.notePolicy !== 'forbidden'" :label="t('organization.fields.note')" :required="projectCloseForm.notePolicy === 'required'"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 projectCloseForm.note --><el-input v-model="projectCloseForm.note" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectCloseDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="danger" :loading="submitting" @click="submitCloseProject">{{ t('organization.actions.closeProject') }}</el-button></template>
    </el-dialog>

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 projectDrawer --><el-drawer v-model="projectDrawer" :title="selectedProject ? `${selectedProject.name} · ${t('organization.drawer.title')}` : t('organization.drawer.title')" size="min(960px, 96vw)">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" show-icon :title="t('organization.drawer.independenceNote')" />

      <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="quota-section">
        <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('organization.drawer.projectAccount') }}</h3>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 projectAccount 时显示 --><div v-if="projectAccount" class="account-summary">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="account-line">
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-name">{{ projectAccount.name }}（{{ projectAccount.code }}）</span>
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="projectAccount.status === 'active' ? 'success' : 'info'">{{ valueLabel('status', projectAccount.status) }}</el-tag>
          </div>
          <!-- 用 div 组织此区域的内容层级与展示边界；在 projectBalance 时显示 --><div v-if="projectBalance" class="balance-cell">
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.values.credited') }} {{ formatQuotaEq(projectBalance.credited_quota_eq) }}</span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.values.debited') }} {{ formatQuotaEq(projectBalance.debited_quota_eq) }}</span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.values.reserved') }} {{ formatQuotaEq(projectBalance.reserved_quota_eq) }}</span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="balance-available">{{ t('organization.values.available') }} {{ formatQuotaEq(projectBalance.available_quota_eq) }}</span>
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 projectBalance.overdrawn 时显示 --><el-tag v-if="projectBalance.overdrawn" type="danger">{{ t('organization.values.overdrawn') }}</el-tag>
          </div>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else class="balance-loading">{{ t('common.loading') }}</span>
        </div>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert v-else type="warning" :closable="false" show-icon :title="t('organization.drawer.noProjectAccount')" />
      </section>

      <!-- 用 section 组织此区域的内容层级与展示边界；在 canManageProject(selectedProject) && ['planned'… 时显示 --><section v-if="canFundSelectedProject && canManageProject(selectedProject) && ['planned', 'active'].includes(selectedProject?.lifecycle)" class="quota-section">
        <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('organization.drawer.funding') }}</h3>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="source-line">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.drawer.fixedSource') }}</span>
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ fundingSource ? `${fundingSource.name}（${fundingSource.code}）` : t('organization.drawer.sourceLoading') }}</strong>
          <!-- 用 span 组织此区域的内容层级与展示边界；在 fundingSourceBalance 时显示 --><span v-if="fundingSourceBalance">{{ t('organization.values.available') }} {{ formatQuotaEq(fundingSourceBalance.available_quota_eq) }}</span>
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="drawer-toolbar">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="openProjectOperation('allocation')">{{ t('organization.actions.allocateToProject') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 projectAccount 时显示；处理 click 事件 --><el-button v-if="projectAccount" @click="openProjectOperation('credit')">{{ t('organization.actions.increaseProject') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 projectAccount 时显示；处理 click 事件 --><el-button v-if="projectAccount" @click="openProjectOperation('debit')">{{ t('organization.actions.decreaseProject') }}</el-button>
        </div>
      </section>

      <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="quota-section">
        <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('organization.drawer.departmentAllocations') }}</h3>
        <div v-if="canManageProject(selectedProject) && selectedProject && ['planned', 'active'].includes(selectedProject.lifecycle) && projectAccount" class="drawer-toolbar">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="openProjectOperation('department')">{{ t('organization.actions.allocateToDepartment') }}</el-button>
        </div>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="allocations" v-loading="allocationsLoading">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.department')" min-width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ departmentName(row.department_id) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.quotaAccount')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ allocationAccountName(row) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.allocationBalance')" min-width="300">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <div v-if="allocationBalance(row)" class="balance-cell">
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.values.credited') }} {{ formatQuotaEq(allocationBalance(row).credited_quota_eq) }}</span>
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.values.debited') }} {{ formatQuotaEq(allocationBalance(row).debited_quota_eq) }}</span>
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('organization.values.reserved') }} {{ formatQuotaEq(allocationBalance(row).reserved_quota_eq) }}</span>
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="balance-available">{{ t('organization.values.available') }} {{ formatQuotaEq(allocationBalance(row).available_quota_eq) }}</span>
              </div>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>-</span>
            </template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="allocation_version" :label="t('organization.columns.allocationVersion')" width="100" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('allocationStatus', row.status) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('organization.columns.validFrom')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.valid_from" /></template></el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 allocationPagination.page；绑定 allocationPagination.pageSize；处理 size-change … --><AppPagination v-model:page="allocationPagination.page" v-model:page-size="allocationPagination.pageSize" :page-sizes="[20, 50, 100]" :total="allocationPagination.total" @size-change="allocationPagination.page = 1" @change="loadProjectAllocations(selectedProject)" />
      </section>
    </el-drawer>
  </PageContainer>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { parseScaled } from '../../api/client'
// 复用 ../../utils/operationReasons.js 的正式接口，避免在本模块复制其实现
import { setReasonPolicy, operationReasonPayload as buildOperationReasonPayload } from '../../utils/operationReasons.js'
/**
 * 组织治理：企业 / 部门 / 项目的树表与成员维护。
 * 依赖 governance API；按钮显隐由 permissions.js 角色矩阵控制。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/governance 的正式接口，避免在本模块复制其实现
import { governance } from '../../api/governance'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { formatDecimal, normalizeDecimalInput, normalizePage } from '../../api/client'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 与后端时区校验共用选项来源。
import BusinessTimezoneSelect from '../../components/BusinessTimezoneSelect.vue'
// 复用 ../../components/governance/OperationReasonSelect.vue 的正式接口，避免在本模块复制其实现
import OperationReasonSelect from '../../components/governance/OperationReasonSelect.vue'
// Money retries share a persisted operation with the recovery controls on both pages.
import QuotaMutationRecovery from '../../components/governance/QuotaMutationRecovery.vue'
// 复用 ../../stores/quotaMutation.js 的正式接口，避免在本模块复制其实现
import { useQuotaMutationStore } from '../../stores/quotaMutation.js'
// 复用 ../../components/common/BreadcrumbBar.vue 的正式接口，避免在本模块复制其实现
import BreadcrumbBar from '../../components/common/BreadcrumbBar.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'
// 复用 ../../components/BrandEditor.vue 的正式接口，避免在本模块复制其实现
import BrandEditor from '../../components/BrandEditor.vue'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../../utils/display'
// 复用 ./permissions 的正式接口，避免在本模块复制其实现
import { canManageProjectForRole, governanceRolePolicy } from './permissions'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// A single unresolved operation survives dialog close, navigation and page reload.
const quotaMutation = useQuotaMutationStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { enterpriseId, enterpriseQuery, scopeBody: withEnterprise, scopeQuery, resetEnterprise } = useEnterpriseScope(auth, t)

// 初始化或更新当前状态，供后续渲染和交互使用。
const queryKeyword = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const tab = ref(auth.isAdmin ? 'enterprises' : 'departments')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadError = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const submitting = ref(false)

// 初始化或更新当前状态，供后续渲染和交互使用。
const enterprises = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const departments = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const projects = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterprisePagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectPagination = reactive({ page: 1, pageSize: 20, total: 0 })

// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseEditId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseToggleId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentEditId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentToggleId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const successorDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedProject = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const successorSource = ref(null)

// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseForm = reactive({ code: '', name: '', contact_name: '', contact_email: '', financial_timezone: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentForm = reactive({ code: '', name: '', parent_department_id: null, admin_user_id: null })
// 字段长度与部门列契约一致；不可编辑的旧编码不能阻止用户修正名称。
const departmentFormRef = ref(null)
// 从响应式依赖派生 departmentRules，避免维护另一份可漂移状态
const departmentRules = computed(() => ({
  code: departmentEditId.value ? [] : [{
    type: 'string', required: true, whitespace: true, max: 64,
    message: t('organization.messages.departmentCodeInvalid'), trigger: 'blur'
  }],
  name: [{
    type: 'string', required: true, whitespace: true, max: 128,
    message: t('organization.messages.departmentNameInvalid'), trigger: 'blur'
  }]
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectForm = reactive({ code: '', name: '', project_manager_id: null, description: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const successorForm = reactive({ code: '', name: '', project_manager_id: null, description: '' })

// 初始化或更新当前状态，供后续渲染和交互使用。
const projectAllocationDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectCreditDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectDebitDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectDepartmentDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectCloseDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectAllocationForm = reactive({ amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectCreditForm = reactive({ amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectDebitForm = reactive({ amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectDepartmentForm = reactive({ department_id: null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectCloseForm = reactive({ operationReasonCode: '', note: '', notePolicy: 'optional' })

// 初始化或更新当前状态，供后续渲染和交互使用。
const projectAccount = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectBalance = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const fundingSource = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const fundingSourceBalance = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocations = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocationsLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocationPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocationAccounts = ref(new Map()) // allocation_id -> account
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocationBalances = ref(new Map()) // allocation_id -> balance

// ------------------------------------------------------------------
// 名称目录（best-effort，无权限时静默降级，绝不显示裸 ID）
// ------------------------------------------------------------------
const departmentNames = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const userNames = reactive(new Map())

// 初始化或更新当前状态，供后续渲染和交互使用。
const role = computed(() => auth.user?.role)
// 依赖角色矩阵：组织/项目/继任按钮显隐
const rolePolicy = computed(() => governanceRolePolicy(role.value))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canManageOrganization = computed(() => rolePolicy.value.canManageOrganization)
// 初始化或更新当前状态，供后续渲染和交互使用。
const canCreateProject = computed(() => rolePolicy.value.canCreateProject)
// 初始化或更新当前状态，供后续渲染和交互使用。
const canFundSelectedProject = computed(() => !isProjectManager.value || (
  fundingSource.value && (!projectAccount.value || projectAccount.value.parent_quota_account_id === fundingSource.value.id)
))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canCreateSuccessor = computed(() => rolePolicy.value.canCreateSuccessor)
// 初始化或更新当前状态，供后续渲染和交互使用。
const isProjectManager = computed(() => role.value === 'project_manager')

/** 判断当前角色是否可以管理指定项目。 */
const canManageProject = (project) => canManageProjectForRole({
  role: role.value,
  userId: auth.user?.id,
  project
})
// department_admin 明确无结束/关闭项目与企业额度调整入口（15.2）
const canEndProject = (project) => canManageProject(project)

// 初始化或更新当前状态，供后续渲染和交互使用。
const query = computed(() => ({
  ...enterpriseQuery.value,
  ...(queryKeyword.value.trim() ? { keyword: queryKeyword.value.trim() } : {})
}))

/** 将部门 ID 映射为当前已加载部门选项中的显示名称。 */
function departmentName(id) {
  // 根据当前状态选择对应的界面或交互分支。
  if (id === null || id === undefined) return '-'
  // 结束当前分支并向调用方传递结果或错误。
  return departmentNames.get(String(id)) || '—'
}

/** 处理 userName 相关的页面状态与交互。 */
function userName(id) {
  // 根据当前状态选择对应的界面或交互分支。
  if (id === null || id === undefined) return '-'
  // 当前身份已知自己的姓名，无需通过受限用户列表再次获取。
  if (String(id) === String(auth.user?.id) && auth.user?.username) return auth.user.username
  // 其他用户仍只从已授权返回的名称缓存展示，缺失时保留占位。
  return userNames.get(String(id)) || '—'
}

/** 处理 allocationAccountName 相关的页面状态与交互。 */
function allocationAccountName(row) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const account = allocationAccounts.value.get(String(row.id))
  // 结束当前分支并向调用方传递结果或错误。
  return account ? `${account.name}（${account.code}）` : '—'
}

/** 处理 allocationBalance 相关的页面状态与交互。 */
function allocationBalance(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return allocationBalances.value.get(String(row.id)) || null
}

// ------------------------------------------------------------------
// Decimal 精确比较（仅展示/提交前校验）
// ------------------------------------------------------------------


/** 处理 validatedAmount 相关的页面状态与交互。 */
function validatedAmount(value) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const normalized = normalizeDecimalInput(value, t('organization.fields.amountQuotaEq'))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const scaled = parseScaled(normalized)
    // 根据当前状态选择对应的界面或交互分支。
    if (scaled === null || scaled <= 0n) throw new Error(t('organization.messages.amountPositive'))
    // 结束当前分支并向调用方传递结果或错误。
    return normalized
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(error.message)
    // 结束当前分支并向调用方传递结果或错误。
    return null
  }
}

/** 处理 formatQuotaEq 相关的页面状态与交互。 */
function formatQuotaEq(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return formatDecimal(value) || '-'
}

/** 处理 resetReasonForm 相关的页面状态与交互。 */
function resetReasonForm(form, values = {}) {
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(form, { amount: '', operationReasonCode: '', note: '', notePolicy: 'optional', ...values })
}

/** 处理 setReasonPolicy 相关的页面状态与交互。 */


/** 处理 operationReasonPayload 相关的页面状态与交互。 */
function operationReasonPayload(form) {
  // 结束当前分支并向调用方传递结果或错误。
  return buildOperationReasonPayload(form, {
    reasonRequired: t('organization.messages.operationReasonRequired'),
    noteRequired: t('organization.messages.noteRequired'),
    warn: message => ElMessage.warning(message)
  })
}

/** 处理 openProjectOperation 相关的页面状态与交互。 */
function openProjectOperation(action) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const targets = {
    allocation: [projectAllocationDialog, projectAllocationForm],
    credit: [projectCreditDialog, projectCreditForm],
    debit: [projectDebitDialog, projectDebitForm],
    department: [projectDepartmentDialog, projectDepartmentForm]
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const target = targets[action]
  // 根据当前状态选择对应的界面或交互分支。
  if (!target) return
  // 通过 resetReasonForm 完成 OrganizationManagement 此阶段的边界操作
  resetReasonForm(target[1], action === 'department' ? { department_id: null } : {})
  // 同步 target[0].value 的阶段状态，使后续读取反映本次处理结果
  target[0].value = true
}

/** 处理 valueLabel 相关的页面状态与交互。 */
const valueLabel = (group, value) => translatedValue(t, `organization.options.${group}`, value)

/** 处理 lifecycleTagType 相关的页面状态与交互。 */
function lifecycleTagType(lifecycle) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({ planned: 'info', active: 'success', closing: 'warning', completed: 'info', cancelled: 'danger', archived: 'info' })[lifecycle] || 'info'
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const reasonEnterpriseId = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const value = selectedProject.value?.enterprise_id || enterpriseId.value || auth.user?.enterprise_id
  // 结束当前分支并向调用方传递结果或错误。
  return value ? Number(value) : null
})

// ------------------------------------------------------------------
// 远程选择器
// ------------------------------------------------------------------
const projectDepartmentLookup = createLookupLoader('departments', () => ({
  ...scopeQuery(selectedProject.value),
  allocation_project_id: isProjectManager.value ? selectedProject.value?.id : undefined
}))
const departmentLookup = createLookupLoader('departments', () => ({ enterprise_id: enterpriseId.value || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentAdminLookup = createLookupLoader('users', () => ({ enterprise_id: enterpriseId.value || undefined, role: 'department_admin' }))
// 定义 parentDepartmentLookup 的前端行为与交互边界。
async function parentDepartmentLookup(query) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await departmentLookup(query)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const currentId = departmentEditId.value
  // 根据当前状态选择对应的界面或交互分支。
  if (!currentId) return result
  // 结束当前分支并向调用方传递结果或错误。
  return { ...result, items: (result.items || []).filter((item) => String(item.id) !== String(currentId)) }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectManagerLookup = createLookupLoader('users', () => ({ enterprise_id: enterpriseId.value || undefined, role: 'project_manager' }))

// 切换企业后重拉部门/项目树
watch(enterpriseId, () => {
  // 同步 departmentForm.parent_department_id 的阶段状态，使后续读取反映本次处理结果
  departmentForm.parent_department_id = null
  // 同步 departmentForm.admin_user_id 的阶段状态，使后续读取反映本次处理结果
  departmentForm.admin_user_id = null
  // 同步 departmentEditId.value 的阶段状态，使后续读取反映本次处理结果
  departmentEditId.value = null
  // 同步 projectForm.project_manager_id 的阶段状态，使后续读取反映本次处理结果
  projectForm.project_manager_id = null
  // 同步 selectedProject.value 的阶段状态，使后续读取反映本次处理结果
  selectedProject.value = null
  // 同步 projectDrawer.value 的阶段状态，使后续读取反映本次处理结果
  projectDrawer.value = false
  // 同步 allocations.value 的阶段状态，使后续读取反映本次处理结果
  allocations.value = []
  // 同步 projectAccount.value 的阶段状态，使后续读取反映本次处理结果
  projectAccount.value = null
  // 同步 projectBalance.value 的阶段状态，使后续读取反映本次处理结果
  projectBalance.value = null
  // 同步 fundingSource.value 的阶段状态，使后续读取反映本次处理结果
  fundingSource.value = null
  // 同步 fundingSourceBalance.value 的阶段状态，使后续读取反映本次处理结果
  fundingSourceBalance.value = null
})

// ------------------------------------------------------------------
// 数据加载
// ------------------------------------------------------------------
/** 仅为有用户列表权限的角色预取负责人名称。 */
async function primeNameCaches() {
  // 无权角色直接沿用登录用户名；请求前跳过目录，避免 403 已被公共拦截器提示后才 catch。
  if (!auth.isAdmin && !auth.isEnterpriseOwner && !auth.isDepartmentAdmin) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const safe = (promise) => promise.catch(() => ({ items: [] }))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const enterpriseParam = auth.isAdmin && enterpriseId.value ? { enterprise_id: Number(enterpriseId.value) } : {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const [users] = await Promise.all([
    safe(createLookupLoader('users', () => enterpriseParam)({ page: 1, pageSize: 100 }))
  ])
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of users.items || []) userNames.set(String(row.id), row.label || row.username)
}

/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
  loadError.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (auth.isAdmin) {
      // 通过 loadEnterprises 完成 OrganizationManagement 此阶段的边界操作
      await loadEnterprises()
      // 根据当前状态选择对应的界面或交互分支。
      if (!enterpriseId.value) {
        // 同步 departments.value 的阶段状态，使后续读取反映本次处理结果
        departments.value = []
        // 同步 projects.value 的阶段状态，使后续读取反映本次处理结果
        projects.value = []
        // 同步 departmentPagination.total 的阶段状态，使后续读取反映本次处理结果
        departmentPagination.total = 0
        // 同步 projectPagination.total 的阶段状态，使后续读取反映本次处理结果
        projectPagination.total = 0
        // 结束当前分支并向调用方传递结果或错误。
        return
      }
    }
    // 通过 Promise.all 完成 OrganizationManagement 此阶段的边界操作
    await Promise.all([loadDepartments(), loadProjects()])
    // 通过 primeNameCaches 完成 OrganizationManagement 此阶段的边界操作
    await primeNameCaches()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
    loadError.value = error?.message || t('common.loadFailed')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** 处理 loadEnterprises 相关的页面状态与交互。 */
async function loadEnterprises() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.enterprises({
    ...(queryKeyword.value.trim() ? { keyword: queryKeyword.value.trim() } : {}),
    page: enterprisePagination.page,
    per_page: enterprisePagination.pageSize
  }))
  // 同步 enterprises.value 的阶段状态，使后续读取反映本次处理结果
  enterprises.value = result.items
  // 同步 enterprisePagination.total 的阶段状态，使后续读取反映本次处理结果
  enterprisePagination.total = result.total
}

/** 处理 loadDepartments 相关的页面状态与交互。 */
async function loadDepartments() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.departments({
    ...query.value,
    page: departmentPagination.page,
    per_page: departmentPagination.pageSize
  }))
  // 同步 departments.value 的阶段状态，使后续读取反映本次处理结果
  departments.value = result.items
  // 同步 departmentPagination.total 的阶段状态，使后续读取反映本次处理结果
  departmentPagination.total = result.total
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of departments.value) departmentNames.set(String(row.id), row.name)
}

/** 处理 loadProjects 相关的页面状态与交互。 */
async function loadProjects() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.projects({
    ...query.value,
    page: projectPagination.page,
    per_page: projectPagination.pageSize
  }))
  // 同步 projects.value 的阶段状态，使后续读取反映本次处理结果
  projects.value = result.items
  // 同步 projectPagination.total 的阶段状态，使后续读取反映本次处理结果
  projectPagination.total = result.total
}

/** 处理 resetEnterpriseForm 相关的页面状态与交互。 */
function resetEnterpriseForm() {
  // 同步 enterpriseEditId.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseEditId.value = null
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(enterpriseForm, { code: '', name: '', contact_name: '', contact_email: '', financial_timezone: '' })
}

/** 处理 openCreateEnterprise 相关的页面状态与交互。 */
function openCreateEnterprise() {
  // 通过 resetEnterpriseForm 完成 OrganizationManagement 此阶段的边界操作
  resetEnterpriseForm()
  // 同步 enterpriseDialog.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseDialog.value = true
}

/** 处理 resetDepartmentForm 相关的页面状态与交互。 */
function resetDepartmentForm() {
  // 对话框关闭后同时清除输入和校验提示，避免下一次打开继承错误状态。
  departmentEditId.value = null
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(departmentForm, { code: '', name: '', parent_department_id: null, admin_user_id: null })
  // 通过 departmentFormRef.value?.clearValidate 完成 OrganizationManagement 此阶段的边界操作
  departmentFormRef.value?.clearValidate()
}

/** 处理 openCreateDepartment 相关的页面状态与交互。 */
function openCreateDepartment() {
  // 通过 resetDepartmentForm 完成 OrganizationManagement 此阶段的边界操作
  resetDepartmentForm()
  // 同步 departmentDialog.value 的阶段状态，使后续读取反映本次处理结果
  departmentDialog.value = true
}

/** 处理 openEditDepartment 相关的页面状态与交互。 */
function openEditDepartment(row) {
  // 同步 departmentEditId.value 的阶段状态，使后续读取反映本次处理结果
  departmentEditId.value = row.id
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(departmentForm, {
    code: row.code || '',
    name: row.name || '',
    parent_department_id: row.parent_department_id ?? null,
    admin_user_id: row.admin_user_id ?? null
  })
  // 同步 departmentDialog.value 的阶段状态，使后续读取反映本次处理结果
  departmentDialog.value = true
}

/** 处理 resetProjectForm 相关的页面状态与交互。 */
function resetProjectForm() {
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(projectForm, { code: '', name: '', project_manager_id: null, description: '' })
}

/** 处理 openCreateProject 相关的页面状态与交互。 */
function openCreateProject() {
  // 通过 resetProjectForm 完成 OrganizationManagement 此阶段的边界操作
  resetProjectForm()
  // 同步 projectDialog.value 的阶段状态，使后续读取反映本次处理结果
  projectDialog.value = true
}

/** 处理 openEditEnterprise 相关的页面状态与交互。 */
function openEditEnterprise(row) {
  // 同步 enterpriseEditId.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseEditId.value = row.id
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(enterpriseForm, {
    code: row.code || '',
    name: row.name || '',
    contact_name: row.contact_name || '',
    contact_email: row.contact_email || '',
    // Existing enterprise calendars remain visible and immutable in ordinary edits.
    financial_timezone: row.financial_timezone || ''
  })
  // 同步 enterpriseDialog.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseDialog.value = true
}

/** 处理 saveEnterprise 相关的页面状态与交互。 */
async function saveEnterprise() {
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (enterpriseEditId.value) {
      // 通过 governance.updateEnterprise 完成 OrganizationManagement 此阶段的边界操作
      await governance.updateEnterprise(enterpriseEditId.value, {
        ...enterpriseForm,
        comment: t('organization.audit.editEnterprise')
      })
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('organization.messages.enterpriseUpdated'))
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const row = await governance.createEnterprise({ ...enterpriseForm, comment: t('organization.audit.createEnterprise') })
      // 同步 enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
      enterpriseId.value = row.id
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('organization.messages.enterpriseCreated'))
    }
    // 同步 enterpriseDialog.value 的阶段状态，使后续读取反映本次处理结果
    enterpriseDialog.value = false
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 toggleEnterprise 相关的页面状态与交互。 */
async function toggleEnterprise(row, targetActive) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(
      targetActive
        ? t('organization.messages.enableConfirm', { name: row.name })
        : t('organization.messages.disableConfirm', { name: row.name }),
      t('organization.messages.toggleTitle'),
      { type: 'warning' }
    )
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 同步 enterpriseToggleId.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseToggleId.value = row.id
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.toggleEnterprise 完成 OrganizationManagement 此阶段的边界操作
    await governance.toggleEnterprise(row.id, {
      is_active: targetActive,
      comment: t(targetActive ? 'organization.audit.enableEnterprise' : 'organization.audit.disableEnterprise')
    })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t(targetActive ? 'organization.messages.enterpriseEnabled' : 'organization.messages.enterpriseDisabled'))
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 enterpriseToggleId.value 的阶段状态，使后续读取反映本次处理结果
    enterpriseToggleId.value = null
  }
}

/** 处理 saveDepartment 相关的页面状态与交互。 */
async function saveDepartment() {
  // 先规范化再校验；无效表单保留在原处，不能发起创建或编辑请求。
  departmentForm.code = departmentForm.code.trim()
  // 同步 departmentForm.name 的阶段状态，使后续读取反映本次处理结果
  departmentForm.name = departmentForm.name.trim()
  // 根据 departmentFormRef、value、validate、catch 区分处理路径，只推进当前适用的逻辑
  if (!await departmentFormRef.value?.validate().catch(() => false)) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = departmentEditId.value
    ? withEnterprise({
        name: departmentForm.name,
        parent_department_id: departmentForm.parent_department_id || null,
        admin_user_id: departmentForm.admin_user_id || null,
        comment: t('organization.audit.editDepartment')
      })
    : withEnterprise({ ...departmentForm, comment: t('organization.audit.createDepartment') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (departmentEditId.value) {
      // 通过 governance.updateDepartment 完成 OrganizationManagement 此阶段的边界操作
      await governance.updateDepartment(departmentEditId.value, body)
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('organization.messages.departmentUpdated'))
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 通过 governance.createDepartment 完成 OrganizationManagement 此阶段的边界操作
      await governance.createDepartment(body)
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('organization.messages.departmentCreated'))
    }
    // 同步 departmentDialog.value 的阶段状态，使后续读取反映本次处理结果
    departmentDialog.value = false
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 toggleDepartment 相关的页面状态与交互。 */
async function toggleDepartment(row, targetActive) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(
      targetActive
        ? t('organization.messages.departmentEnableConfirm', { name: row.name })
        : t('organization.messages.departmentDisableConfirm', { name: row.name }),
      t('organization.messages.departmentToggleTitle'),
      { type: 'warning' }
    )
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    status: targetActive ? 'active' : 'disabled',
    comment: t(targetActive ? 'organization.audit.enableDepartment' : 'organization.audit.disableDepartment')
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 departmentToggleId.value 的阶段状态，使后续读取反映本次处理结果
  departmentToggleId.value = row.id
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.updateDepartment 完成 OrganizationManagement 此阶段的边界操作
    await governance.updateDepartment(row.id, body)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t(targetActive ? 'organization.messages.departmentEnabled' : 'organization.messages.departmentDisabled'))
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 departmentToggleId.value 的阶段状态，使后续读取反映本次处理结果
    departmentToggleId.value = null
  }
}

/** 处理 createProject 相关的页面状态与交互。 */
async function createProject() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!projectForm.code.trim() || !projectForm.name.trim() || !projectForm.project_manager_id) {
    // 结束当前分支并向调用方传递结果或错误。
    return ElMessage.warning(t('organization.messages.projectRequired'))
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    code: projectForm.code.trim(),
    name: projectForm.name.trim(),
    project_manager_id: Number(projectForm.project_manager_id),
    description: projectForm.description || undefined,
    comment: t('organization.audit.createProject')
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.createProject 完成 OrganizationManagement 此阶段的边界操作
    await governance.createProject(body)
    // 同步 projectDialog.value 的阶段状态，使后续读取反映本次处理结果
    projectDialog.value = false
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

// ------------------------------------------------------------------
// 项目额度抽屉
// ------------------------------------------------------------------
async function findProjectAccount(projectId) {
  // 项目行 ID 必须为正安全整数，空值或错误类型不能退化为未筛选的账户查询。
  if (!Number.isSafeInteger(projectId) || projectId <= 0) return null
  // 后端先按项目、企业和角色范围筛选，账户不再受全企业前 100 条分页位置限制。
  const result = normalizePage(await governance.quotaAccounts({ ...scopeQuery(selectedProject.value), scope_type: 'project', project_id: projectId, page: 1, per_page: 100 }))
  // 即使响应异常地包含其他项目，也只接受当前项目的账户。
  return result.items.find((row) => String(row.project_id) === String(projectId)) || null
}

/** 按当前角色和项目关系解析可用的资金来源。 */
async function findFundingSource(project) {
  // 根据当前状态选择对应的界面或交互分支。
  if (isProjectManager.value) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = normalizePage(await governance.quotaAccounts({ ...scopeQuery(project), scope_type: 'project_manager', page: 1, per_page: 100 }))
    // 结束当前分支并向调用方传递结果或错误。
    return result.items.find((row) => String(row.user_id) === String(auth.user?.id)) || null
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.quotaAccounts({ ...scopeQuery(project), scope_type: 'enterprise', page: 1, per_page: 100 }))
  // 结束当前分支并向调用方传递结果或错误。
  return result.items.find((row) => row.subject_key === `enterprise:${project.enterprise_id}`) || result.items[0] || null
}

/** 处理 openProject 相关的页面状态与交互。 */
async function openProject(row) {
  // 同步 selectedProject.value 的阶段状态，使后续读取反映本次处理结果
  selectedProject.value = row
  // 同步 projectDrawer.value 的阶段状态，使后续读取反映本次处理结果
  projectDrawer.value = true
  // 同步 projectAccount.value 的阶段状态，使后续读取反映本次处理结果
  projectAccount.value = null
  // 同步 projectBalance.value 的阶段状态，使后续读取反映本次处理结果
  projectBalance.value = null
  // 同步 fundingSource.value 的阶段状态，使后续读取反映本次处理结果
  fundingSource.value = null
  // 同步 fundingSourceBalance.value 的阶段状态，使后续读取反映本次处理结果
  fundingSourceBalance.value = null
  // 同步 projectAllocationDialog.value 的阶段状态，使后续读取反映本次处理结果
  projectAllocationDialog.value = false
  // 同步 projectCreditDialog.value 的阶段状态，使后续读取反映本次处理结果
  projectCreditDialog.value = false
  // 同步 projectDebitDialog.value 的阶段状态，使后续读取反映本次处理结果
  projectDebitDialog.value = false
  // 同步 projectDepartmentDialog.value 的阶段状态，使后续读取反映本次处理结果
  projectDepartmentDialog.value = false
  // 同步 allocationPagination.page 的阶段状态，使后续读取反映本次处理结果
  allocationPagination.page = 1
  // 同步 allocationsLoading.value 的阶段状态，使后续读取反映本次处理结果
  allocationsLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const [account, allocationResult] = await Promise.all([
      findProjectAccount(row.id).catch(() => null),
      governance.projectDepartmentAllocations(row.id, {
        ...scopeQuery(row),
        page: allocationPagination.page,
        per_page: allocationPagination.pageSize
      }).catch(() => ({ items: [], total: 0 }))
    ])
    // 同步 projectAccount.value 的阶段状态，使后续读取反映本次处理结果
    projectAccount.value = account
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const allocationPage = normalizePage(allocationResult)
    // 同步 allocations.value 的阶段状态，使后续读取反映本次处理结果
    allocations.value = allocationPage.items
    // 同步 allocationPagination.total 的阶段状态，使后续读取反映本次处理结果
    allocationPagination.total = allocationPage.total
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const tasks = []
    // 根据当前状态选择对应的界面或交互分支。
    if (account) {
      // 经 tasks.push 累积本轮成员，让后续处理使用完整列表
      tasks.push(
        governance.quotaAccountBalance(account.id, scopeQuery(row))
          .then((detail) => { projectBalance.value = detail.balance })
          .catch(() => { projectBalance.value = null })
      )
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (canManageProject(row)) {
      // 经 tasks.push 累积本轮成员，让后续处理使用完整列表
      tasks.push(
        findFundingSource(row).then(async (source) => {
          // 同步 fundingSource.value 的阶段状态，使后续读取反映本次处理结果
          fundingSource.value = source
          // 根据当前状态选择对应的界面或交互分支。
          if (source) {
            // 统一处理异步操作失败和资源收尾。
            try {
              // 初始化或更新当前状态，供后续渲染和交互使用。
              const detail = await governance.quotaAccountBalance(source.id, scopeQuery(row))
              // 同步 fundingSourceBalance.value 的阶段状态，使后续读取反映本次处理结果
              fundingSourceBalance.value = detail.balance
            // 在当前边界接管失败，按下方规则恢复状态或向上层报告
            } catch { fundingSourceBalance.value = null }
          }
        }).catch(() => { fundingSource.value = null })
      )
    }
    // 经 tasks.push 累积本轮成员，让后续处理使用完整列表
    tasks.push(loadAllocationAccounts(row))
    // 通过 Promise.all 完成 OrganizationManagement 此阶段的边界操作
    await Promise.all(tasks)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 allocationsLoading.value 的阶段状态，使后续读取反映本次处理结果
    allocationsLoading.value = false
  }
}

/** 处理 loadProjectAllocations 相关的页面状态与交互。 */
async function loadProjectAllocations(project) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!project) return
  // 同步 allocationsLoading.value 的阶段状态，使后续读取反映本次处理结果
  allocationsLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = normalizePage(await governance.projectDepartmentAllocations(project.id, {
      ...scopeQuery(project),
      page: allocationPagination.page,
      per_page: allocationPagination.pageSize
    }))
    // 同步 allocations.value 的阶段状态，使后续读取反映本次处理结果
    allocations.value = result.items
    // 同步 allocationPagination.total 的阶段状态，使后续读取反映本次处理结果
    allocationPagination.total = result.total
    // 通过 loadAllocationAccounts 完成 OrganizationManagement 此阶段的边界操作
    await loadAllocationAccounts(project)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 allocationsLoading.value 的阶段状态，使后续读取反映本次处理结果
    allocationsLoading.value = false
  }
}

/** 处理 loadAllocationAccounts 相关的页面状态与交互。 */
async function loadAllocationAccounts(project) {
  // 同步 allocationAccounts.value 的阶段状态，使后续读取反映本次处理结果
  allocationAccounts.value = new Map()
  // 同步 allocationBalances.value 的阶段状态，使后续读取反映本次处理结果
  allocationBalances.value = new Map()
  // 根据当前状态选择对应的界面或交互分支。
  if (!allocations.value.length) return
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = normalizePage(await governance.quotaAccounts({ ...scopeQuery(project), scope_type: 'project_department', page: 1, per_page: 100 }))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const accountMap = new Map()
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const account of result.items) {
      // 根据当前状态选择对应的界面或交互分支。
      if (account.project_department_allocation_id != null) accountMap.set(String(account.project_department_allocation_id), account)
    }
    // 同步 allocationAccounts.value 的阶段状态，使后续读取反映本次处理结果
    allocationAccounts.value = accountMap
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const entries = await Promise.all(allocations.value.map(async (allocation) => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const account = accountMap.get(String(allocation.id))
      // 根据当前状态选择对应的界面或交互分支。
      if (!account) return [String(allocation.id), null]
      // 统一处理异步操作失败和资源收尾。
      try {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const detail = await governance.quotaAccountBalance(account.id, scopeQuery(project))
        // 结束当前分支并向调用方传递结果或错误。
        return [String(allocation.id), detail.balance]
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch {
        // 结束当前分支并向调用方传递结果或错误。
        return [String(allocation.id), null]
      }
    }))
    // 同步 allocationBalances.value 的阶段状态，使后续读取反映本次处理结果
    allocationBalances.value = new Map(entries)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 同步 allocationAccounts.value 的阶段状态，使后续读取反映本次处理结果
    allocationAccounts.value = new Map()
    // 同步 allocationBalances.value 的阶段状态，使后续读取反映本次处理结果
    allocationBalances.value = new Map()
  }
}

/** Close a confirmed money operation, then refresh only the currently relevant project. */
async function finishQuotaMutation({ operation }) {
  // Recovery from another page must not close an unrelated project form.
  const dialogs = { allocateProjectQuota: projectAllocationDialog, allocateProjectDepartment: projectDepartmentDialog,
    adjustProjectQuota: operation.body.direction === 'credit' ? projectCreditDialog : projectDebitDialog }
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('common.quotaMutation.succeeded'))
  // 根据 operation、targetId、selectedProject、value、id 区分处理路径，只推进当前适用的逻辑
  if (operation.targetId !== selectedProject.value?.id) return
  // Keep a newly selected project's draft open when the completed operation belongs to another project.
  if (dialogs[operation.action]) dialogs[operation.action].value = false
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 openProject 完成 OrganizationManagement 此阶段的边界操作
    await openProject(selectedProject.value)
    // Existing project loaders tolerate failed reads; expose that partial refresh as a read failure.
    if (!projectAccount.value || !projectBalance.value) ElMessage.warning(t('common.quotaMutation.refreshFailed'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(t('common.quotaMutation.refreshFailed'))
  }
}

/** 处理 allocateProject 相关的页面状态与交互。 */
async function allocateProject() {
  // Protect programmatic double submissions and another in-flight money operation.
  if (submitting.value || quotaMutation.busy) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(projectAllocationForm.amount)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(projectAllocationForm)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount || !reason) return
  // 根据当前状态选择对应的界面或交互分支。
  if (fundingSourceBalance.value) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const available = parseScaled(fundingSourceBalance.value.available_quota_eq)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const requested = parseScaled(amount)
    // 根据当前状态选择对应的界面或交互分支。
    if (available !== null && requested !== null && requested > available) {
      // 结束当前分支并向调用方传递结果或错误。
      return ElMessage.warning(t('organization.messages.insufficientSource'))
    }
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    amount_quota_eq: amount,
    ...(fundingSource.value ? { source_quota_account_id: Number(fundingSource.value.id) } : {}),
    ...reason
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // Bind the project ID and payload now; retries never read a later project selection.
    const completed = await quotaMutation.submit({ action: 'allocateProjectQuota', targetId: selectedProject.value.id, body,
      summary: [selectedProject.value.name, body.department_id ? departmentName(body.department_id) : ''].filter(Boolean).join(' · ') })
    // 根据 completed 区分处理路径，只推进当前适用的逻辑
    if (completed) await finishQuotaMutation(completed)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 adjustProject 相关的页面状态与交互。 */
async function adjustProject(direction) {
  // Protect programmatic double submissions and another in-flight money operation.
  if (submitting.value || quotaMutation.busy) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const form = direction === 'credit' ? projectCreditForm : projectDebitForm
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(form.amount)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(form)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount || !reason) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    direction,
    amount_quota_eq: amount,
    ...(projectAccount.value?.parent_quota_account_id ? { source_quota_account_id: Number(projectAccount.value.parent_quota_account_id) } : {}),
    ...reason
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // Bind the project ID and payload now; retries never read a later project selection.
    const completed = await quotaMutation.submit({ action: 'adjustProjectQuota', targetId: selectedProject.value.id, body,
      summary: [selectedProject.value.name, body.department_id ? departmentName(body.department_id) : ''].filter(Boolean).join(' · ') })
    // 根据 completed 区分处理路径，只推进当前适用的逻辑
    if (completed) await finishQuotaMutation(completed)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 allocateDepartment 相关的页面状态与交互。 */
async function allocateDepartment() {
  // Protect programmatic double submissions and another in-flight money operation.
  if (submitting.value || quotaMutation.busy) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(projectDepartmentForm.amount)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(projectDepartmentForm)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount || !reason) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!projectDepartmentForm.department_id) return ElMessage.warning(t('organization.messages.departmentRequired'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    department_id: Number(projectDepartmentForm.department_id),
    amount_quota_eq: amount,
    project_quota_account_id: Number(projectAccount.value.id),
    ...reason
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // Bind the project ID and payload now; retries never read a later project selection.
    const completed = await quotaMutation.submit({ action: 'allocateProjectDepartment', targetId: selectedProject.value.id, body,
      summary: [selectedProject.value.name, body.department_id ? departmentName(body.department_id) : ''].filter(Boolean).join(' · ') })
    // 根据 completed 区分处理路径，只推进当前适用的逻辑
    if (completed) await finishQuotaMutation(completed)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** Funding does not start a project or grant an employee key. */
async function activateProject(row) {
  try {
    await ElMessageBox.confirm(t('organization.messages.activateConfirm'), t('organization.actions.activateProject'), { type: 'warning' })
  } catch { return }
  await governance.activateProject(row.id, scopeQuery(row))
  ElMessage.success(t('organization.messages.activated'))
  await loadAll()
}

/** 处理 endProject 相关的页面状态与交互。 */
async function endProject(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('organization.messages.endConfirm'), t('organization.messages.endTitle'), { type: 'warning' })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 通过 governance.endProject 完成 OrganizationManagement 此阶段的边界操作
  await governance.endProject(row.id, scopeQuery(row))
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('organization.messages.ended'))
  // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
  await loadAll()
}

/** 处理 closeProject 相关的页面状态与交互。 */
function closeProject(row) {
  // 同步 selectedProject.value 的阶段状态，使后续读取反映本次处理结果
  selectedProject.value = row
  // 通过 resetReasonForm 完成 OrganizationManagement 此阶段的边界操作
  resetReasonForm(projectCloseForm)
  // 同步 projectCloseDialog.value 的阶段状态，使后续读取反映本次处理结果
  projectCloseDialog.value = true
}

/** 处理 submitCloseProject 相关的页面状态与交互。 */
async function submitCloseProject() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(projectCloseForm)
  // 根据当前状态选择对应的界面或交互分支。
  if (!reason || !selectedProject.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise(reason)
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.closeProject 完成 OrganizationManagement 此阶段的边界操作
    await governance.closeProject(selectedProject.value.id, body)
    // 同步 projectCloseDialog.value 的阶段状态，使后续读取反映本次处理结果
    projectCloseDialog.value = false
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('organization.messages.closed'))
    // 同步 projectDrawer.value 的阶段状态，使后续读取反映本次处理结果
    projectDrawer.value = false
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 openSuccessorDialog 相关的页面状态与交互。 */
function openSuccessorDialog(row) {
  // 同步 successorSource.value 的阶段状态，使后续读取反映本次处理结果
  successorSource.value = row
  // 通过 Object.assign 完成 OrganizationManagement 此阶段的边界操作
  Object.assign(successorForm, { code: '', name: '', project_manager_id: null, description: '' })
  // 同步 successorDialog.value 的阶段状态，使后续读取反映本次处理结果
  successorDialog.value = true
}

/** 处理 createSuccessor 相关的页面状态与交互。 */
async function createSuccessor() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!successorForm.code.trim() || !successorForm.name.trim() || !successorForm.project_manager_id) {
    // 结束当前分支并向调用方传递结果或错误。
    return ElMessage.warning(t('organization.messages.projectRequired'))
  }
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.successorProject 完成 OrganizationManagement 此阶段的边界操作
    await governance.successorProject(successorSource.value.id, {
      code: successorForm.code.trim(),
      name: successorForm.name.trim(),
      project_manager_id: Number(successorForm.project_manager_id),
      description: successorForm.description || undefined,
      comment: t('organization.audit.createSuccessor')
    }, scopeQuery(successorSource.value))
    // 同步 successorDialog.value 的阶段状态，使后续读取反映本次处理结果
    successorDialog.value = false
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('organization.messages.successorCreated'))
    // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
    await loadAll()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 resetFilters 相关的页面状态与交互。 */
function resetFilters() {
  // 通过 resetEnterprise 完成 OrganizationManagement 此阶段的边界操作
  resetEnterprise()
  // 同步 queryKeyword.value 的阶段状态，使后续读取反映本次处理结果
  queryKeyword.value = ''
  // 同步 enterprisePagination.page 的阶段状态，使后续读取反映本次处理结果
  enterprisePagination.page = 1
  // 同步 departmentPagination.page 的阶段状态，使后续读取反映本次处理结果
  departmentPagination.page = 1
  // 同步 projectPagination.page 的阶段状态，使后续读取反映本次处理结果
  projectPagination.page = 1
  // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
  loadAll()
}

/** 处理 handleEnterpriseChange 相关的页面状态与交互。 */
function handleEnterpriseChange() {
  // 同步 departmentPagination.page 的阶段状态，使后续读取反映本次处理结果
  departmentPagination.page = 1
  // 同步 projectPagination.page 的阶段状态，使后续读取反映本次处理结果
  projectPagination.page = 1
  // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
  loadAll()
}

/** 处理 applyFilters 相关的页面状态与交互。 */
function applyFilters() {
  // 同步 enterprisePagination.page 的阶段状态，使后续读取反映本次处理结果
  enterprisePagination.page = 1
  // 同步 departmentPagination.page 的阶段状态，使后续读取反映本次处理结果
  departmentPagination.page = 1
  // 同步 projectPagination.page 的阶段状态，使后续读取反映本次处理结果
  projectPagination.page = 1
  // 通过 loadAll 完成 OrganizationManagement 此阶段的边界操作
  loadAll()
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAll)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 12px; }
/* 将下列呈现约束限定到 .enterprise-input，避免影响其他区域 */
.enterprise-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 220px; }
/* 将下列呈现约束限定到 .query-input，避免影响其他区域 */
.query-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 180px; }
/* 将下列呈现约束限定到 .quota-section，避免影响其他区域 */
.quota-section { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 22px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding-top: 18px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-top: 1px solid var(--el-border-color-lighter); }
/* 将下列呈现约束限定到 .drawer-toolbar，避免影响其他区域 */
.drawer-toolbar { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 10px 0; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; }
/* 将下列呈现约束限定到 .amount-input，避免影响其他区域 */
.amount-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 220px; }
/* 将下列呈现约束限定到 .account-summary，避免影响其他区域 */
.account-summary { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-direction: column; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; }
/* 将下列呈现约束限定到 .account-line，避免影响其他区域 */
.account-line { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .account-name，避免影响其他区域 */
.account-name { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .source-line，避免影响其他区域 */
.source-line { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 10px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .balance-cell，避免影响其他区域 */
.balance-cell { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 4px 14px; }
/* 将下列呈现约束限定到 .balance-available，避免影响其他区域 */
.balance-available { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .balance-loading，避免影响其他区域 */
.balance-loading { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .successor-note，避免影响其他区域 */
.successor-note { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; }
/* 将下列呈现约束限定到 .risk-list，避免影响其他区域 */
.risk-list { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 14px 0 18px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding-left: 22px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.8; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
</style>

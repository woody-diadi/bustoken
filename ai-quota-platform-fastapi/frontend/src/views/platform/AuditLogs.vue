<template>
  <!--
    ============================================
    审计日志页面
    ============================================
    功能：
       1. 记录所有管理员操作（登录、用户管理、额度变更等）
       2. 支持按时间范围、操作类型、操作人筛选
       3. 可查看每次操作的详细变更内容（JSON格式）
       4. 满足企业安全合规和等保要求
    使用者：系统管理员、企业主账号、部门主账号（员工不可见）
  -->
  <PageContainer :title="t('audit.title')">
    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 activeTab --><el-tabs v-model="activeTab" class="audit-tabs">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('audit.title')" name="logs">

    <!-- 搜索和筛选栏：按操作人、操作类型、日期范围筛选 -->
<ExportDeliveryNotice v-if="deliveryJob" :key="deliveryJob" :job-id="deliveryJob" @close="deliveryJob = null" />
    <el-card class="search-card">
      <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="20" class="audit-filter-row">
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="6" :lg="3">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filterUserId --><LazyRemoteSelect v-model="filterUserId" :load-options="userLookup" :selected-options="userList" label-key="username" value-key="id" :placeholder="t('audit.operator')" />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="6" :lg="3">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filterAction --><el-select v-model="filterAction" :placeholder="t('audit.actionType')" clearable filterable>
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 action in AUDIT_ACTIONS 重复渲染 --><el-option v-for="action in AUDIT_ACTIONS" :key="action" :label="getActionLabel(action)" :value="action" />
          </el-select>
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="12" :md="6" :lg="3">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filterResourceType --><el-select v-model="filterResourceType" :placeholder="t('audit.resourceType')" clearable>
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('audit.resources.user')" value="user" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="API Key" value="api_key" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('audit.resources.quota')" value="quota" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('audit.resources.config')" value="config" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('audit.resources.provider')" value="provider" />
          </el-select>
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="12" :sm="8" :md="4" :lg="2">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filterPrivileged --><el-select v-model="filterPrivileged" :placeholder="t('audit.privileged')" clearable>
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('audit.yes')" :value="true" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('audit.no')" :value="false" />
          </el-select>
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界；在 authStore.isAdmin 时显示 --><el-col :xs="12" :sm="8" :md="4" :lg="3" v-if="authStore.isAdmin">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filterEnterprise --><LazyRemoteSelect v-model="filterEnterprise" :load-options="enterpriseLookup" :selected-options="enterpriseList" label-key="name" value-key="id" :placeholder="t('audit.enterprise')" />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :sm="16" :md="10" :lg="5">
          <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 dateRange --><el-date-picker v-model="dateRange" type="datetimerange" :default-time="dateTimeRangeDefaultTime" range-separator="-" :start-placeholder="t('audit.startDate')" :end-placeholder="t('audit.endDate')" value-format="YYYY-MM-DDTHH:mm:ssZ" />
        </el-col>
        <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="12" :sm="8" :md="6" :lg="3">
          <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 includeArchived；处理 change 事件 --><el-switch v-model="includeArchived" :active-text="t('audit.includeArchived')" @change="fetchLogs" style="margin-right: 12px;" />
        </el-col>
      </el-row>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="audit-actions">
        <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="fetchLogs" @reset="resetFilters">
          <!-- 用 el-dropdown 组织此区域的内容层级与展示边界；处理 command 事件 --><el-dropdown @command="handleExport">
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button type="success" :loading="exporting">
              <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 Download 组织此区域的内容层级与展示边界 --><Download /></el-icon> {{ t('audit.export') }}
            </el-button>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #dropdown>
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-dropdown-menu>
                <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界 --><el-dropdown-item command="csv">{{ t('audit.exportCsv') }}</el-dropdown-item>
                <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界 --><el-dropdown-item command="json">{{ t('audit.exportJson') }}</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </FilterActions>
      </div>
    </el-card>

    <!-- 审计日志列表：包含操作人、类型、对象、详情、IP、时间 -->
    <el-card>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="logs" class="full-width" v-loading="loading" stripe>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" label="ID" width="80" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="storage_tier" :label="t('audit.storageTier')" width="100">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-tag :type="storageTierTagType(row.storage_tier)" size="small">
              {{ t(`audit.storageTiers.${row.storage_tier || 'hot'}`) }}
            </el-tag>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="username" :label="t('audit.operator')" width="120" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('audit.enterprise')" width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ enterpriseDisplayName(row, '-') }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="action" :label="t('audit.actionType')" min-width="200" show-overflow-tooltip>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="getActionType(row.action)">{{ getActionLabel(row.action) }}</el-tag></template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="is_privileged" :label="t('audit.privileged')" width="80">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-tag v-if="row.is_privileged" type="danger" size="small">{{ t('audit.yes') }}</el-tag>
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag v-else type="info" size="small">{{ t('audit.no') }}</el-tag>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="target_type" :label="t('audit.target')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ getTargetTypeLabel(row.target_type) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="target_id" :label="t('audit.targetId')" width="100" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="resource_type" :label="t('audit.resourceType')" width="120">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <span v-if="row.resource_type">{{ getResourceTypeLabel(row.resource_type) }}</span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else style="color: var(--app-text-muted);">-</span>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="resource_id" :label="t('audit.resourceId')" width="120">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <EllipsisText v-if="row.resource_id" :value="row.resource_id" />
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else style="color: var(--app-text-muted);">-</span>
          </template>
        </el-table-column>
        <!-- 操作详情：hover 显示 JSON 格式的变更内容 -->
        <el-table-column :label="t('audit.details')" min-width="200">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 用 el-popover 组织此区域的内容层级与展示边界 --><el-popover trigger="hover" width="400">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #reference><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button type="primary" link>{{ t('audit.viewDetails') }}</el-button></template>
              <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 row.storage_tier === 'cold' 时显示 --><el-alert
                v-if="row.storage_tier === 'cold'"
                :title="t('audit.coldPayloadHint')"
                type="info"
                :closable="false"
                class="cold-payload-hint"
              />
              <!-- 用 div 组织此区域的内容层级与展示边界；在 row.manifest_id 时显示 --><div v-if="row.manifest_id" class="manifest-id">
                Manifest: {{ row.manifest_id }}
              </div>
              <!-- 用 div 组织此区域的内容层级与展示边界；在 row.action_detail 时显示 --><div v-if="row.action_detail" style="margin-bottom: 10px; font-size: 13px;">{{ row.action_detail }}</div>
              <!-- 用 div 组织此区域的内容层级与展示边界；在 row.comment 时显示 --><div v-if="row.comment" style="margin-bottom: 10px; font-size: 13px; color: var(--app-text-secondary);">
                <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('audit.comment') }}:</strong>{{ row.comment }}
              </div>
              <!-- 用 JsonPreview 组织此区域的内容层级与展示边界 --><JsonPreview :value="row.detail" />
            </el-popover>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="comment" :label="t('audit.comment')" min-width="200" show-overflow-tooltip />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="ip_address" :label="t('audit.ipAddress')" width="150" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="trace_id" label="Trace ID" width="140">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <span v-if="row.trace_id">
              {{ row.trace_id }}
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link @click="copyTraceId(row.trace_id)" style="margin-left: 4px;" :title="t('audit.copy')">
                <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 CopyDocument 组织此区域的内容层级与展示边界 --><CopyDocument /></el-icon>
              </el-button>
            </span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else style="color: var(--app-text-muted);">-</span>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="response_status" :label="t('audit.responseStatus')" width="90">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-tag v-if="row.response_status" :type="row.response_status < 400 ? 'success' : 'danger'" size="small">{{ row.response_status }}</el-tag>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else style="color: var(--app-text-muted);">-</span>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="response_time_ms" :label="t('audit.duration')" width="100">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <span v-if="row.response_time_ms !== null && row.response_time_ms !== undefined">{{ row.response_time_ms }}</span>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else style="color: var(--app-text-muted);">-</span>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="user_agent" label="User Agent" width="200"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="row.user_agent" /></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('audit.operationTime')" width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.created_at" /></template></el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('common.emptyDescription')" /></template>
      </el-table>

      <!-- 分页 -->
      <AppPagination v-model:page="currentPage" v-model:page-size="pageSize" :page-sizes="[20, 50, 100]" :total="total" @change="fetchLogs" />
    </el-card>
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；在 canViewCompliance 时显示 --><el-tab-pane v-if="canViewCompliance" :label="t('compliance.tabTitle')" name="compliance" lazy>
        <!-- 用 AuditCompliancePanel 组织此区域的内容层级与展示边界 --><AuditCompliancePanel />
      </el-tab-pane>
    </el-tabs>
  </PageContainer>
</template>

<script setup>
// Instant inputs retain the browser offset for conversion to UTC at the API boundary.
/**
 * 审计日志页面逻辑。
 *
 * 为什么需要审计日志？
 * 审计日志是等保合规的必要组件，记录所有敏感操作（用户创建/删除、额度变更等），
 * 包括操作人、操作时间、操作对象、IP地址和详细变更内容。
 * 当出现安全事件时，可以通过审计日志追溯责任人。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref, onMounted } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Download, CopyDocument } from '@element-plus/icons-vue'
// 复用 ../../utils/request 的正式接口，避免在本模块复制其实现
import request from '../../utils/request'
// 复用 ../../utils/download 的正式接口，避免在本模块复制其实现
import { downloadBlob } from '../../utils/download'
// 复用 ../../composables/useDownload 的正式接口，避免在本模块复制其实现
import ExportDeliveryNotice from '../../components/ExportDeliveryNotice.vue'
import { useDownload } from '../../composables/useDownload'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/EllipsisText.vue 的正式接口，避免在本模块复制其实现
import EllipsisText from '../../components/EllipsisText.vue'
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
// 复用 ./AuditCompliancePanel.vue 的正式接口，避免在本模块复制其实现
import AuditCompliancePanel from './AuditCompliancePanel.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/auditDisplay 的正式接口，避免在本模块复制其实现
import { AUDIT_ACTIONS, auditActionLabel, auditActionType, auditResourceLabel, auditTargetLabel } from '../../utils/auditDisplay'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { createDateTimeRangeDefaultTime, createTodayDateTimeRange, inclusiveDateTimeParams } from '../../utils/dateTime'
// 复用 ../../utils/entityDisplay 的正式接口，避免在本模块复制其实现
import { enterpriseDisplayName } from '../../utils/entityDisplay'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// ============================================================
// 响应式状态
// ============================================================
const logs = ref([])                  // 审计日志列表
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)            // 加载状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const { downloading: exporting, runDownload, deliveryJob } = useDownload() // Shared export lifecycle.
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentPage = ref(1)            // 当前页码
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageSize = ref(20)              // 每页条数
// 初始化或更新当前状态，供后续渲染和交互使用。
const total = ref(0)                  // 总记录数
// 初始化或更新当前状态，供后续渲染和交互使用。
const filterUserId = ref('')          // 操作人筛选
// 初始化或更新当前状态，供后续渲染和交互使用。
const filterAction = ref('')          // 操作类型筛选
// 初始化或更新当前状态，供后续渲染和交互使用。
const filterResourceType = ref('')    // 资源类型筛选（SOC 2）
// 初始化或更新当前状态，供后续渲染和交互使用。
const filterPrivileged = ref(null)    // 特权标识筛选（SOC 2）
// 初始化或更新当前状态，供后续渲染和交互使用。
const filterEnterprise = ref('')          // 企业筛选（管理员可用）
// 初始化或更新当前状态，供后续渲染和交互使用。
const includeArchived = ref(false)    // 是否包含归档数据
// 初始化或更新当前状态，供后续渲染和交互使用。
const dateRange = ref(createTodayDateTimeRange({ includeOffset: true }))             // 日期范围筛选
// 初始化或更新当前状态，供后续渲染和交互使用。
const dateTimeRangeDefaultTime = createDateTimeRangeDefaultTime()
// 初始化或更新当前状态，供后续渲染和交互使用。
const userList = ref([])              // 用户列表（筛选下拉用）
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseList = ref([])            // 企业列表（筛选下拉用）
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeTab = ref('logs')
// 初始化或更新当前状态，供后续渲染和交互使用。
const canViewCompliance = computed(() => authStore.hasCapability('audit:compliance:read'))

/** 处理 storageTierTagType 相关的页面状态与交互。 */
const storageTierTagType = (tier) => ({
  hot: 'danger',
  warm: 'warning',
  cold: 'primary'
}[tier] || 'info')
// 初始化或更新当前状态，供后续渲染和交互使用。
const userLookup = createLookupLoader('users')

// ============================================================
// 工具函数
// ============================================================
/** 将操作类型代码映射为中文标签 */
const getActionLabel = (action) => auditActionLabel(t, action, 'audit')
/** 将操作类型映射为 Element Plus Tag 样式 */
const getActionType = auditActionType
/** 将操作对象类型映射为中文 */
const getTargetTypeLabel = (type) => auditTargetLabel(t, type)
// 初始化或更新当前状态，供后续渲染和交互使用。
const getResourceTypeLabel = (type) => auditResourceLabel(t, type)

// ============================================================
// 数据获取
// ============================================================
/**
 * 获取审计日志列表。
 * 支持多条件组合筛选（操作人、类型、资源类型、特权标识、日期范围、归档数据），
 * 筛选参数为空时不传给后端以减少无效查询。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
function auditFilters() {
  const params = inclusiveDateTimeParams(dateRange.value)
  if (filterUserId.value) params.user_id = filterUserId.value
  if (filterAction.value) params.action = filterAction.value
  if (filterResourceType.value) params.resource_type = filterResourceType.value
  if (typeof filterPrivileged.value === 'boolean') params.is_privileged = filterPrivileged.value
  if (filterEnterprise.value) params.enterprise_id = filterEnterprise.value
  if (includeArchived.value) params.include_archived = true
  return params
}

const fetchLogs = async () => {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { ...auditFilters(), page: currentPage.value, per_page: pageSize.value }
    const res = await request.get('/audit/logs', { params })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) { logs.value = res.data.logs; total.value = res.data.total }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { console.error('获取审计日志失败:', error) }
  // 统一处理异步操作失败和资源收尾。
  finally { loading.value = false }
}

/** 重置所有筛选条件并重新拉取日志 */
const resetFilters = () => {
  // 同步 filterUserId.value 的阶段状态，使后续读取反映本次处理结果
  filterUserId.value = ''
  // 同步 filterAction.value 的阶段状态，使后续读取反映本次处理结果
  filterAction.value = ''
  // 同步 filterResourceType.value 的阶段状态，使后续读取反映本次处理结果
  filterResourceType.value = ''
  // 同步 filterPrivileged.value 的阶段状态，使后续读取反映本次处理结果
  filterPrivileged.value = null
  // 同步 filterEnterprise.value 的阶段状态，使后续读取反映本次处理结果
  filterEnterprise.value = null
  // 同步 includeArchived.value 的阶段状态，使后续读取反映本次处理结果
  includeArchived.value = false
  // 同步 dateRange.value 的阶段状态，使后续读取反映本次处理结果
  dateRange.value = createTodayDateTimeRange({ includeOffset: true })
  // 执行当前页面逻辑，保持状态变化可追踪。
  fetchLogs()
}

/** 将 Trace ID 复制到剪贴板，方便用户在排查问题时关联后端日志 */
const copyTraceId = async (traceId) => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 navigator.clipboard.writeText 完成 AuditLogs 此阶段的边界操作
    await navigator.clipboard.writeText(traceId)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('audit.copyTraceId'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(t('audit.copyFailed'))
  }
}

/**
 * 导出审计日志。
 * 支持 CSV 和 JSON 两种格式，通过认证请求下载 Blob。
 * 导出继承冻结契约支持的操作人、操作类型、时间与归档筛选。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const handleExport = async (format) => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { format, ...auditFilters() }
    await runDownload(
      (signal) => downloadBlob('/audit-logs/export', params, signal),
      `audit-logs-${new Date().toISOString().slice(0, 10)}.${format}`
    )
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 console.error 输出此处的诊断或检查结果
    console.error('导出审计日志失败:', error)
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(errorMessage(error, t('common.requestFailed')))
  }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(() => { fetchLogs() })
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.audit-actions {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: flex-end;
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 12px;
}

/* 将下列呈现约束限定到 .audit-actions :deep(.filter-actions)，避免影响其他区域 */

.audit-actions :deep(.filter-actions) {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-wrap: nowrap;
}

/* 将下列呈现约束限定到 .audit-filter-row :deep(.el-date-editor－datetimerange)，避免影响其他区域 */

.audit-filter-row :deep(.el-date-editor--datetimerange) {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
}

/* 将下列呈现约束限定到 .cold-payload-hint，避免影响其他区域 */

.cold-payload-hint {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 10px;
}

/* 将下列呈现约束限定到 .manifest-id，避免影响其他区域 */

.manifest-id {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 10px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--app-text-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-family: monospace;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 12px;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  word-break: break-all;
}

</style>

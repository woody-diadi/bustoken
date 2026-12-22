<template>
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="compliance-panel">
    <ExportDeliveryNotice v-if="deliveryJob" :key="deliveryJob" :job-id="deliveryJob" @close="deliveryJob = null" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
      :title="t('compliance.integrityDisclaimer')"
      type="info"
      :closable="false"
      show-icon
      class="section-gap"
    />

    <!-- 用 el-skeleton 组织此区域的内容层级与展示边界；在 summaryLoading 时显示 --><el-skeleton v-if="summaryLoading" :rows="3" animated />
    <!-- 用 el-row 组织此区域的内容层级与展示边界；在 complianceAllowed 时显示 --><el-row v-else-if="complianceAllowed" :gutter="16" class="summary-grid section-gap">
      <!-- 用 el-col 组织此区域的内容层级与展示边界；按 card in summaryCards 重复渲染 --><el-col v-for="card in summaryCards" :key="card.key" :xs="12" :sm="8" :lg="4">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" class="summary-card">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="summary-label">{{ card.label }}</div>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="summary-value">{{ card.value }}</div>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="summary-help">{{ card.help }}</div>
        </el-card>
      </el-col>
    </el-row>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert v-else :title="licenseGate.reason('audit.compliance')" type="warning" :closable="false" show-icon class="section-gap" />

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="section-gap" shadow="never">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <div class="card-header">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('compliance.verificationTitle') }}</span>
          <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 summary?.latest_verification 时显示 --><el-tag v-if="summary?.latest_verification" :type="statusTag(summary.latest_verification.status)">
            {{ statusLabel(summary.latest_verification.status) }}
          </el-tag>
        </div>
      </template>
      <!-- 集中管理此组输入的校验与提交边界 --><el-form :model="verificationForm" label-position="top">
        <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="16">
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="6">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.chainScope')">
              <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 verificationForm.chain_scope；处理 change 事件 --><el-select v-model="verificationForm.chain_scope" :disabled="!authStore.isAdmin" class="full-width" @change="onVerificationScopeChange">
                <!-- 向所属选择控件声明一个可选值及其展示内容；在 authStore.isAdmin 时显示 --><el-option v-if="authStore.isAdmin" :label="t('compliance.systemChain')" value="system" />
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.enterpriseChain')" value="enterprise" />
              </el-select>
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界；在 verificationForm.chain_scope === 'enterprise' &… 时显示 --><el-col v-if="verificationForm.chain_scope === 'enterprise' && authStore.isAdmin" :xs="24" :md="6">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.enterprise')">
              <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 verificationForm.enterprise_id --><LazyRemoteSelect
                v-model="verificationForm.enterprise_id"
                :load-options="enterpriseLookup"
                :selected-options="selectedEnterprises"
                label-key="name"
                value-key="id"
                :placeholder="t('compliance.selectEnterprise')"
              />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="8">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.timeRange')">
              <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 verificationRange --><el-date-picker
                v-model="verificationRange"
                type="datetimerange"
                :start-placeholder="t('compliance.startDate')"
                :end-placeholder="t('compliance.endDate')"
                class="full-width"
              />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.archiveCoverage')">
              <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 verificationForm.include_archived --><el-switch v-model="verificationForm.include_archived" :active-text="t('compliance.includeArchived')" />
            </el-form-item>
          </el-col>
        </el-row>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !verificationForm.include_archived 时显示 --><el-alert
          v-if="!verificationForm.include_archived"
          :title="t('compliance.hotOnlyWarning')"
          type="warning"
          :closable="false"
          show-icon
          class="section-gap"
        />
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canCreateVerification 时显示；处理 click 事件 --><el-button v-if="canCreateVerification" type="primary" :loading="verificationCreating" @click="submitVerification">
          {{ t('compliance.startVerification') }}
        </el-button>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert v-else :title="complianceAllowed ? t('compliance.readOnlyHint') : licenseGate.reason('audit.compliance')" type="info" :closable="false" />
      </el-form>
    </el-card>

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="section-gap" shadow="never">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('compliance.verificationHistory') }}</span></template>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="verifications" v-loading="verificationLoading" stripe>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('compliance.requestedAt')" min-width="170">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.created_at" /></template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="chain_scope" :label="t('compliance.chainScope')" min-width="150" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('compliance.verificationStatus')" width="130">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="statusTag(row.status)">{{ statusLabel(row.status) }}</el-tag></template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="total_records" :label="t('compliance.totalLogs')" width="110" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('compliance.storageCoverage')" min-width="180">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.hot_records }} / {{ row.warm_records }} / {{ row.cold_records }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('compliance.anomalies')" width="110">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.broken_records + row.manifest_errors + row.archive_read_errors }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('compliance.actions')" width="180" fixed="right">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button link type="primary" @click="openVerification(row)">{{ t('compliance.view') }}</el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canRetryVerification && ['failed', 'incomplete'… 时显示；处理 click 事件 --><el-button v-if="canRetryVerification && ['failed', 'incomplete', 'error'].includes(row.status)" link type="warning" @click="retryVerification(row)">{{ t('common.retry') }}</el-button>
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('compliance.noVerificationHistory')" /></template>
      </el-table>
      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 verificationPage；绑定 verificationPageSize；处理 change 事件 --><AppPagination v-model:page="verificationPage" v-model:page-size="verificationPageSize" :total="verificationTotal" @change="fetchVerifications" />
    </el-card>

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="section-gap" shadow="never">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('compliance.reportTitle') }}</span></template>
      <!-- 集中管理此组输入的校验与提交边界 --><el-form :model="reportForm" label-position="top">
        <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="16">
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="5">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.reportType')">
              <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 reportForm.report_type；处理 change 事件 --><el-select v-model="reportForm.report_type" class="full-width" @change="onReportTypeChange">
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.accessControl')" value="access_control" />
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.privilegedOperations')" value="privileged_operations" />
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.riskAccess')" value="risk_access" />
              </el-select>
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界；在 authStore.isAdmin 时显示 --><el-col v-if="authStore.isAdmin" :xs="24" :md="5">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.reportScope')">
              <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 reportForm.scope_type；处理 change 事件 --><el-select v-model="reportForm.scope_type" class="full-width" @change="onReportScopeChange">
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.platformScope')" value="platform" />
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.systemScope')" value="system" />
                <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('compliance.enterpriseScope')" value="enterprise" />
              </el-select>
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界；在 reportForm.scope_type === 'enterprise' && authS… 时显示 --><el-col v-if="reportForm.scope_type === 'enterprise' && authStore.isAdmin" :xs="24" :md="5">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.enterprise')">
              <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 reportForm.enterprise_id --><LazyRemoteSelect
                v-model="reportForm.enterprise_id"
                :load-options="enterpriseLookup"
                :selected-options="selectedEnterprises"
                label-key="name"
                value-key="id"
                :placeholder="t('compliance.selectEnterprise')"
              />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="9">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.timeRange')">
              <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 reportRange --><el-date-picker v-model="reportRange" type="datetimerange" class="full-width" />
            </el-form-item>
          </el-col>
        </el-row>
        <!-- 用 el-row 组织此区域的内容层级与展示边界 --><el-row :gutter="16">
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.operator')">
              <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 reportForm.user_id --><LazyRemoteSelect
                v-model="reportForm.user_id"
                :load-options="userLookup"
                :selected-options="selectedUsers"
                label-key="username"
                value-key="id"
                :placeholder="t('compliance.allOperators')"
              />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.resourceType')">
              <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 reportForm.resource_type --><el-input v-model.trim="reportForm.resource_type" clearable />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.actionFilter')">
              <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 reportForm.action --><el-input v-model.trim="reportForm.action" clearable />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界 --><el-col :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.responseStatus')">
              <!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 reportForm.response_status --><el-input-number v-model="reportForm.response_status" :min="100" :max="599" controls-position="right" class="full-width" />
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界；在 reportForm.report_type === 'risk_access' 时显示 --><el-col v-if="reportForm.report_type === 'risk_access'" :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.riskRule')">
              <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 reportForm.risk_rule --><el-select v-model="reportForm.risk_rule" clearable class="full-width">
                <!-- 向所属选择控件声明一个可选值及其展示内容；按 rule in riskRules 重复渲染 --><el-option v-for="rule in riskRules" :key="rule" :label="t(`compliance.riskRules.${rule}`)" :value="rule" />
              </el-select>
            </el-form-item>
          </el-col>
          <!-- 用 el-col 组织此区域的内容层级与展示边界；在 reportForm.report_type === 'risk_access' 时显示 --><el-col v-if="reportForm.report_type === 'risk_access'" :xs="24" :md="4">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('compliance.severity')">
              <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 reportForm.severity --><el-select v-model="reportForm.severity" clearable class="full-width">
                <!-- 向所属选择控件声明一个可选值及其展示内容；按 level in riskSeverities 重复渲染 --><el-option v-for="level in riskSeverities" :key="level" :label="t(`compliance.severities.${level}`)" :value="level" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canCreateReport 时显示；处理 click 事件 --><el-button v-if="canCreateReport" type="primary" :loading="reportCreating" @click="submitReport">{{ t('compliance.generateReport') }}</el-button>
      </el-form>

      <!-- 用 el-divider 组织此区域的内容层级与展示边界 --><el-divider />
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="reports" v-loading="reportLoading" stripe>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('compliance.requestedAt')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.created_at" /></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="report_type" :label="t('compliance.reportType')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ reportTypeLabel(row.report_type) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="scope" :label="t('compliance.reportScope')" min-width="150" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('compliance.verificationStatus')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="statusTag(row.status)">{{ statusLabel(row.status) }}</el-tag></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="row_count" :label="t('compliance.rows')" width="100" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="expires_at" :label="t('compliance.expiresAt')" min-width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.expires_at" /></template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('compliance.actions')" width="130" fixed="right">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button v-if="row.download_ready" link type="primary" @click="downloadReport(row)">{{ t('common.download') }}</el-button>
            <!-- 用 span 组织此区域的内容层级与展示边界；在 row.status === 'expired' 时显示 --><span v-else-if="row.status === 'expired'" class="muted">{{ t('compliance.regenerate') }}</span>
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState :description="t('compliance.noReports')" /></template>
      </el-table>
      <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 reportPage；绑定 reportPageSize；处理 change 事件 --><AppPagination v-model:page="reportPage" v-model:page-size="reportPageSize" :total="reportTotal" @change="fetchReports" />
    </el-card>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 detailVisible --><el-dialog v-model="detailVisible" :title="t('compliance.verificationDetails')" width="min(900px, 92vw)">
      <!-- 用 el-descriptions 组织此区域的内容层级与展示边界；在 selectedVerification 时显示 --><el-descriptions v-if="selectedVerification" :column="2" border>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('compliance.verificationStatus')"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="statusTag(selectedVerification.status)">{{ statusLabel(selectedVerification.status) }}</el-tag></el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('compliance.storageCoverage')">{{ selectedVerification.hot_records }} / {{ selectedVerification.warm_records }} / {{ selectedVerification.cold_records }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('compliance.predecessorHash')"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="selectedVerification.predecessor_hash" /></el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('compliance.successorHash')"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="selectedVerification.successor_hash" /></el-descriptions-item>
      </el-descriptions>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 selectedVerification?.status === 'incomplete' 时显示 --><el-alert v-if="selectedVerification?.status === 'incomplete'" :title="t('compliance.incompleteEvidence')" type="warning" :closable="false" show-icon class="section-gap" />
      <!-- 用 JsonPreview 组织此区域的内容层级与展示边界；在 selectedVerification 时显示 --><JsonPreview v-if="selectedVerification" :value="selectedVerification.result_detail || { error: selectedVerification.error_detail }" />
    </el-dialog>
  </div>
</template>

<script setup>
/**
 * 审计合规：完整性校验任务、合规报告生成与下载。
 * 依赖 auditCompliance；创建/重试带幂等键，下载走 blob。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/audit 的正式接口，避免在本模块复制其实现
import { auditCompliance } from '../../api/audit'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { toUtcIsoString } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/EllipsisText.vue 的正式接口，避免在本模块复制其实现
import EllipsisText from '../../components/EllipsisText.vue'
// 复用 ../../components/common/JsonPreview.vue 的正式接口，避免在本模块复制其实现
import JsonPreview from '../../components/common/JsonPreview.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../composables/useDownload 的正式接口，避免在本模块复制其实现
import ExportDeliveryNotice from '../../components/ExportDeliveryNotice.vue'
import { useDownload } from '../../composables/useDownload'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useLicensingCapabilities 的正式接口，避免在本模块复制其实现
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/auditTaskPermissions 的正式接口，避免在本模块复制其实现
import { canLaunchAuditTask } from '../../utils/auditTaskPermissions'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// The action capability mirrors the backend check; roles still control who can launch a task.
const licenseGate = useLicensingCapabilities()
// 从响应式依赖派生 complianceAllowed，避免维护另一份可漂移状态
const complianceAllowed = computed(() => licenseGate.allowed('audit.compliance'))
/** 处理 defaultStart 相关的页面状态与交互。 */
const defaultStart = () => new Date(Date.now() - 30 * 86400000)
/** 处理 defaultEnd 相关的页面状态与交互。 */
const defaultEnd = () => new Date()
// 每种任务分别检查当前组件、角色及对应的接口权限。
const canCreateVerification = computed(() => complianceAllowed.value && canLaunchAuditTask(authStore.user, 'create_integrity_verification'))
// 从响应式依赖派生 canRetryVerification，避免维护另一份可漂移状态
const canRetryVerification = computed(() => complianceAllowed.value && canLaunchAuditTask(authStore.user, 'retry_integrity_verification'))
// 从响应式依赖派生 canCreateReport，避免维护另一份可漂移状态
const canCreateReport = computed(() => complianceAllowed.value && canLaunchAuditTask(authStore.user, 'create_compliance_report'))

// 初始化或更新当前状态，供后续渲染和交互使用。
const summary = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const summaryLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const verifications = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationCreating = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationPage = ref(1)
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationPageSize = ref(20)
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationTotal = ref(0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reports = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportCreating = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportPage = ref(1)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportPageSize = ref(20)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportTotal = ref(0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedEnterprises = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedUsers = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedVerification = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationRange = ref([defaultStart(), defaultEnd()])
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportRange = ref([defaultStart(), defaultEnd()])
// 初始化或更新当前状态，供后续渲染和交互使用。
const verificationForm = reactive({
  chain_scope: authStore.isAdmin ? 'system' : 'enterprise',
  enterprise_id: authStore.isAdmin ? null : authStore.enterpriseId,
  include_archived: true
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportForm = reactive({
  report_type: 'access_control',
  scope_type: authStore.isAdmin ? 'platform' : 'enterprise',
  enterprise_id: authStore.isAdmin ? null : authStore.enterpriseId,
  user_id: null,
  resource_type: '',
  action: '',
  response_status: null,
  risk_rule: null,
  severity: null
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const userLookup = createLookupLoader('users')
// 初始化或更新当前状态，供后续渲染和交互使用。
const riskRules = ['failed_access', 'outside_working_hours', 'sensitive_resource', 'repeated_failures', 'high_frequency', 'unusual_ip']
// 初始化或更新当前状态，供后续渲染和交互使用。
const riskSeverities = ['low', 'medium', 'high', 'critical']

// 初始化或更新当前状态，供后续渲染和交互使用。
const summaryCards = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const value = summary.value || {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const storage = value.storage || {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const latest = value.latest_verification
  // 结束当前分支并向调用方传递结果或错误。
  return [
    { key: 'total', label: t('compliance.totalLogs'), value: value.total_logs ?? '-', help: value.scope || '-' },
    { key: 'privileged', label: t('compliance.privilegedOperations'), value: value.privileged_operations ?? '-', help: t('compliance.allTime') },
    { key: 'recent', label: t('compliance.last30Days'), value: value.last_30_days ?? '-', help: t('compliance.utcCalculated') },
    { key: 'archive', label: t('compliance.archivedLogs'), value: (storage.warm ?? 0) + (storage.cold ?? 0), help: `${storage.warm ?? 0} / ${storage.cold ?? 0}` },
    { key: 'manifest', label: t('compliance.manifests'), value: storage.manifests ?? '-', help: t('compliance.coldEvidence') },
    { key: 'chain', label: t('compliance.chainStatus'), value: latest ? statusLabel(latest.status) : t('compliance.notVerified'), help: latest?.finished_at || t('compliance.noVerification') }
  ]
})

/** 处理 statusTag 相关的页面状态与交互。 */
const statusTag = (status) => ({ passed: 'success', completed: 'success', failed: 'danger', error: 'danger', incomplete: 'warning', expired: 'info', cancelled: 'info', running: 'primary', queued: 'info' }[status] || 'info')
/** 处理 statusLabel 相关的页面状态与交互。 */
const statusLabel = (status) => t(`compliance.statuses.${status || 'unknown'}`)
/** 处理 reportTypeLabel 相关的页面状态与交互。 */
const reportTypeLabel = (type) => t(`compliance.reportTypes.${type}`)

/** 处理 fetchSummary 相关的页面状态与交互。 */
const fetchSummary = async () => {
  // 手工刷新摘要也属于新分析；历史任务轮询独立于该组件检查。
  if (!await licenseGate.ensure('audit.compliance')) { summary.value = null; return }
  // 检查期间离开页面后不再创建新的分析请求。
  if (!mounted) return
  // Old summary data is cleared when an account loses the component or its check fails.
  if (!complianceAllowed.value) { summary.value = null; return }
  // 身份切换和并发刷新均使旧摘要失效，即使新账号同样持有组件授权。
  const generation = ++summaryGeneration
  // 同步 summaryLoading.value 的阶段状态，使后续读取反映本次处理结果
  summaryLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 经 auditCompliance.summary 准备 data，供后续状态判断或输出复用
    const data = await auditCompliance.summary()
    // 检查失败或身份切换时，不让迟到响应恢复商业摘要。
    if (generation === summaryGeneration && complianceAllowed.value) summary.value = data
  }
  // 统一处理异步操作失败和资源收尾。
  catch { ElMessage.error(t('compliance.summaryFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { if (generation === summaryGeneration) summaryLoading.value = false }
}
/** 处理 fetchVerifications 相关的页面状态与交互。 */
const fetchVerifications = async () => {
  // 同步 verificationLoading.value 的阶段状态，使后续读取反映本次处理结果
  verificationLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await auditCompliance.listVerifications({ page: verificationPage.value, per_page: verificationPageSize.value })
    // 同步 verifications.value 的阶段状态，使后续读取反映本次处理结果
    verifications.value = result.items || []
    // 同步 verificationTotal.value 的阶段状态，使后续读取反映本次处理结果
    verificationTotal.value = result.total || 0
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { ElMessage.error(t('compliance.historyFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { verificationLoading.value = false }
}
/** 处理 fetchReports 相关的页面状态与交互。 */
const fetchReports = async () => {
  // 同步 reportLoading.value 的阶段状态，使后续读取反映本次处理结果
  reportLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await auditCompliance.listReports({ page: reportPage.value, per_page: reportPageSize.value })
    // 同步 reports.value 的阶段状态，使后续读取反映本次处理结果
    reports.value = result.items || []
    // 同步 reportTotal.value 的阶段状态，使后续读取反映本次处理结果
    reportTotal.value = result.total || 0
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { ElMessage.error(t('compliance.reportsFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { reportLoading.value = false }
}
/** 处理 onVerificationScopeChange 相关的页面状态与交互。 */
const onVerificationScopeChange = () => { verificationForm.enterprise_id = verificationForm.chain_scope === 'enterprise' && !authStore.isAdmin ? authStore.enterpriseId : null }
/** 处理 onReportScopeChange 相关的页面状态与交互。 */
const onReportScopeChange = () => { reportForm.enterprise_id = reportForm.scope_type === 'enterprise' && !authStore.isAdmin ? authStore.enterpriseId : null }
/** 处理 onReportTypeChange 相关的页面状态与交互。 */
const onReportTypeChange = () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (reportForm.report_type !== 'risk_access') {
    // 同步 reportForm.risk_rule 的阶段状态，使后续读取反映本次处理结果
    reportForm.risk_rule = null
    // 同步 reportForm.severity 的阶段状态，使后续读取反映本次处理结果
    reportForm.severity = null
  }
}
/** 处理 validateEnterprise 相关的页面状态与交互。 */
const validateEnterprise = (scope, enterpriseId) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (scope === 'enterprise' && !enterpriseId) { ElMessage.warning(t('compliance.enterpriseRequired')); return false }
  // 结束当前分支并向调用方传递结果或错误。
  return true
}
/** 处理 submitVerification 相关的页面状态与交互。 */
const submitVerification = async () => {
  // UI state is advisory; refuse locally while the current account has no component grant.
  if (!await licenseGate.ensure('audit.compliance') || !canCreateVerification.value) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!validateEnterprise(verificationForm.chain_scope, verificationForm.enterprise_id)) return
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('compliance.verificationConfirm'), t('common.confirm'), { type: 'warning' })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 同步 verificationCreating.value 的阶段状态，使后续读取反映本次处理结果
  verificationCreating.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 auditCompliance.createVerification 完成 AuditCompliancePanel 此阶段的边界操作
    await auditCompliance.createVerification({
      ...verificationForm,
      start_at: verificationRange.value?.[0] ? toUtcIsoString(verificationRange.value[0]) : null,
      end_at: verificationRange.value?.[1] ? toUtcIsoString(verificationRange.value[1]) : null
    })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('compliance.verificationQueued'))
    // 通过 Promise.all 完成 AuditCompliancePanel 此阶段的边界操作
    await Promise.all([fetchSummary(), fetchVerifications()])
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { ElMessage.error(t('compliance.verificationFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { verificationCreating.value = false }
}
/** 处理 retryVerification 相关的页面状态与交互。 */
const retryVerification = async (row) => {
  // Retrying creates a new task, so it follows the same grant as a first submission.
  if (!await licenseGate.ensure('audit.compliance') || !canRetryVerification.value) return
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 auditCompliance.retryVerification 完成 AuditCompliancePanel 此阶段的边界操作
    await auditCompliance.retryVerification(row.id)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('compliance.verificationQueued'))
    // 执行当前页面逻辑，保持状态变化可追踪。
    await fetchVerifications()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { ElMessage.error(t('compliance.verificationFailed')) }
}
/** 处理 openVerification 相关的页面状态与交互。 */
const openVerification = async (row) => {
  // 统一处理异步操作失败和资源收尾。
  try { selectedVerification.value = await auditCompliance.getVerification(row.id); detailVisible.value = true }
  // 统一处理异步操作失败和资源收尾。
  catch { ElMessage.error(t('compliance.detailsFailed')) }
}
/** 处理 submitReport 相关的页面状态与交互。 */
const submitReport = async () => {
  // Do not send a new report request after the per-account capability has been withdrawn.
  if (!await licenseGate.ensure('audit.compliance') || !canCreateReport.value) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!validateEnterprise(reportForm.scope_type, reportForm.enterprise_id)) return
  // 同步 reportCreating.value 的阶段状态，使后续读取反映本次处理结果
  reportCreating.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 auditCompliance.createReport 完成 AuditCompliancePanel 此阶段的边界操作
    await auditCompliance.createReport({
      ...reportForm,
      start_at: reportRange.value?.[0] ? toUtcIsoString(reportRange.value[0]) : null,
      end_at: reportRange.value?.[1] ? toUtcIsoString(reportRange.value[1]) : null
    })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('compliance.reportQueued'))
    // 执行当前页面逻辑，保持状态变化可追踪。
    await fetchReports()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { ElMessage.error(t('compliance.reportFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { reportCreating.value = false }
}
/** 处理 downloadReport 相关的页面状态与交互。 */
// All report downloads share page-lifetime cancellation and resource cleanup.
const { runDownload, deliveryJob } = useDownload()
// 为 downloadReport 固定可复用的处理边界，调用时再执行函数体
const downloadReport = async (row) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 runDownload 完成 AuditCompliancePanel 此阶段的边界操作
    await runDownload((signal) => auditCompliance.downloadReport(row.id, signal), `audit-compliance-${row.report_type}-${row.id}.csv`)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(error.message || t('common.requestFailed'))
  }
}

// 校验任务进行中轮询状态，离开页面清掉
let pollTimer
// 已受理任务仍轮询；切换身份和卸载后禁止迟到数据或新计时器恢复旧页面。
let mounted = false, summaryGeneration = 0
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [authStore.token, authStore.user?.id, complianceAllowed.value], () => {
  // 同步 summaryGeneration 的阶段状态，使后续读取反映本次处理结果
  summaryGeneration += 1
  // 同步 summary.value 的阶段状态，使后续读取反映本次处理结果
  summary.value = null
  // 同步 summaryLoading.value 的阶段状态，使后续读取反映本次处理结果
  summaryLoading.value = false
}, { flush: 'sync' })
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => {
  // 同步 mounted 的阶段状态，使后续读取反映本次处理结果
  mounted = true
  // Wait for a fresh capability response before deciding whether to query the commercial summary.
  await licenseGate.refresh()
  // 能力检查返回前已卸载时，连历史初始化请求也不再启动。
  if (!mounted) return
  // 通过 Promise.all 完成 AuditCompliancePanel 此阶段的边界操作
  await Promise.all([fetchSummary(), fetchVerifications(), fetchReports()])
  // 初始请求等待期间可能已离开页面，此时不再启动自动刷新。
  if (!mounted) return
  // 同步 pollTimer 的阶段状态，使后续读取反映本次处理结果
  pollTimer = window.setInterval(() => {
    // 根据当前状态选择对应的界面或交互分支。
    if (verifications.value.some(row => ['queued', 'running'].includes(row.status))) fetchVerifications()
    // 根据当前状态选择对应的界面或交互分支。
    if (reports.value.some(row => ['queued', 'running'].includes(row.status))) fetchReports()
  }, 5000)
})
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => {
  // 清理计时器并撤销尚未完成的摘要响应。
  mounted = false
  // 同步 summaryGeneration 的阶段状态，使后续读取反映本次处理结果
  summaryGeneration += 1
  // 通过 window.clearInterval 完成 AuditCompliancePanel 此阶段的边界操作
  window.clearInterval(pollTimer)
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.compliance-panel { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 240px; }
/* 将下列呈现约束限定到 .section-gap，避免影响其他区域 */
.section-gap { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .summary-grid，避免影响其他区域 */
.summary-grid { /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ row-gap: 16px; }
/* 将下列呈现约束限定到 .summary-card，避免影响其他区域 */
.summary-card { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 100%; }
/* 将下列呈现约束限定到 .summary-label, .summary-help, .muted，避免影响其他区域 */
.summary-label, .summary-help, .muted { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .summary-label，避免影响其他区域 */
.summary-label { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; }
/* 将下列呈现约束限定到 .summary-value，避免影响其他区域 */
.summary-value { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 24px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .summary-help，避免影响其他区域 */
.summary-help { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 18px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 .card-header，避免影响其他区域 */
.card-header { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; }
/* 将下列呈现约束限定到 .full-width，避免影响其他区域 */
.full-width { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
</style>

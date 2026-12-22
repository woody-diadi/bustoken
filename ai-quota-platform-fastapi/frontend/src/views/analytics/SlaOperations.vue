<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界 --><PageContainer>
    <!-- 用 PageHeader 组织此区域的内容层级与展示边界 --><PageHeader :title="t('sla.title')" :description="t('sla.subtitle')">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button type="primary" :loading="loading" @click="loadAll">{{ t('common.refresh') }}</el-button>
      </template>
    </PageHeader>

    <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="filter-card" shadow="never">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form :inline="true" label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 auth.isAdmin 时显示 --><el-form-item v-if="auth.isAdmin" :label="t('sla.filters.enterprise')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.enterpriseId --><LazyRemoteSelect v-model="filters.enterpriseId" :load-options="lookupLoaders.enterprises" class="filter-control" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.provider')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.providerId --><LazyRemoteSelect v-model="filters.providerId" :load-options="providerLoader" class="filter-control" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.pool')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.poolId --><LazyRemoteSelect v-model="filters.poolId" :load-options="poolLoader" class="filter-control" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.account')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.accountId --><LazyRemoteSelect v-model="filters.accountId" :load-options="accountLoader" class="filter-control" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.model')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 filters.modelId --><LazyRemoteSelect v-model="filters.modelId" :load-options="modelLoader" class="filter-control" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.protocol')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.protocol --><el-select v-model="filters.protocol" clearable class="filter-control">
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="OpenAI Chat" value="openai_chat" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="OpenAI Responses" value="openai_responses" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="Anthropic Messages" value="anthropic_messages" />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.range')">
          <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 filters.range --><el-date-picker v-model="filters.range" type="datetimerange" :start-placeholder="t('sla.filters.start')" :end-placeholder="t('sla.filters.end')" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.filters.granularity')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.granularity --><el-select v-model="filters.granularity" class="small-control">
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('sla.hour')" value="hour" />
            <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('sla.day')" value="day" />
          </el-select>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 当前 SLA 权益失败时只保留历史事件、任务和下载入口。 -->
    <LicensingNotice :message="licenseGate.notice('operations.sla')" :manage="auth.isAdmin" />
    <!-- 用 InlineError 组织此区域的内容层级与展示边界；在 error 时显示 --><InlineError v-if="error" :message="error" />
    <!-- 用 div 组织此区域的内容层级与展示边界；在 licenseGate.allowed('operations.sla') 时显示 --><div v-if="licenseGate.allowed('operations.sla')" class="freshness" :class="{ stale: summary.is_stale }">
      {{ t('sla.freshness', { watermark: formatDateTime(summary.watermark_at), version: summary.definition_version || '--' }) }}
    </div>

    <!-- 用 el-row 组织此区域的内容层级与展示边界；在 licenseGate.allowed('operations.sla') 时显示 --><el-row v-if="licenseGate.allowed('operations.sla')" :gutter="14" class="summary-grid">
      <!-- 用 el-col 组织此区域的内容层级与展示边界；按 card in summaryCards 重复渲染 --><el-col v-for="card in summaryCards" :key="card.key" :xs="12" :sm="8" :lg="4">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="hover" class="metric-card">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ card.label }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ card.value }}</strong><!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ card.hint }}</small>
        </el-card>
      </el-col>
    </el-row>

    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 activeTab --><el-tabs v-model="activeTab" class="content-tabs">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('sla.tabs.trends')" name="trends" :disabled="!licenseGate.allowed('operations.sla')">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
          <!-- 用 LineChart 组织此区域的内容层级与展示边界 --><LineChart :data="trendChart" :config="{ smooth: true, areaStyle: false }" />
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="trendRows" border class="detail-table">
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="bucket_start" :label="t('sla.columns.bucket')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.bucket_start) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="requests" :label="t('sla.requests')" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.successRate')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ percent(row.success_rate) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.errorRate')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ percent(row.error_rate) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="p95_latency_ms" label="P95 (ms)" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="routing_failures" :label="t('sla.routingFailures')" width="130" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.accountAvailability')" width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ percent(row.account_availability_rate) }}</template></el-table-column>
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('sla.tabs.health')" name="health" :disabled="!licenseGate.allowed('operations.sla')">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="health.items" border v-loading="loadingHealth">
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="provider_name" :label="t('sla.columns.provider')" min-width="140" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_label" :label="t('sla.columns.account')" min-width="160" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.pools')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.pools?.map(item => item.name).join(', ') || '--' }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.health')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="healthTag(row.health_status)">{{ t(`sla.status.${row.health_status}`) }}</el-tag></template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="last_probe_latency_ms" :label="t('sla.columns.latency')" width="120" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.lastProbe')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.last_probe_at) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="failure_reason" :label="t('sla.columns.reason')" min-width="200" show-overflow-tooltip />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.actions')" width="130" fixed="right">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canProbe 时显示；处理 click 事件 --><el-button v-if="canProbe" :disabled="!licenseGate.allowed('operations.sla')" link type="primary" :loading="probingId === row.account_id" @click="runProbe('provider_account', row.account_id)">{{ t('sla.runProbe') }}</el-button><!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>--</span></template>
            </el-table-column>
          </el-table>
          <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 health.page；绑定 health.pageSize；处理 change 事件 --><AppPagination v-model:page="health.page" v-model:page-size="health.pageSize" :total="health.total" @change="loadHealth" />
        </el-card>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('sla.tabs.events')" name="events">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="eventState.items" border>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="event_type" :label="t('sla.columns.event')" min-width="180" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.severity')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="severityTag(row.severity)">{{ row.severity }}</el-tag></template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('sla.columns.status')" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="scope_key" :label="t('sla.columns.scope')" min-width="160" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="message" :label="t('sla.columns.message')" min-width="220" show-overflow-tooltip />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.occurredAt')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.occurred_at) }}</template></el-table-column>
          </el-table>
          <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 eventState.page；绑定 eventState.pageSize；处理 change 事件 --><AppPagination v-model:page="eventState.page" v-model:page-size="eventState.pageSize" :total="eventState.total" @change="loadEvents" />
        </el-card>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('sla.tabs.reports')" name="reports">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" class="report-actions">
          <!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 reportForm.period --><el-radio-group v-model="reportForm.period"><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="day">{{ t('sla.day') }}</el-radio-button><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="week">{{ t('sla.week') }}</el-radio-button><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="month">{{ t('sla.month') }}</el-radio-button></el-radio-group>
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 reportForm.output_format --><el-select v-model="reportForm.output_format" class="small-control"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="CSV" value="csv" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="JSON" value="json" /></el-select>
          <!-- 预览与生成使用相同的后端报告权限，部门只保留列表查看。 -->
          <el-button v-if="canReport" :disabled="!licenseGate.allowed('operations.sla')" :loading="reporting" @click="submitReport('preview')">{{ t('sla.previewReport') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canReport 时显示；处理 click 事件 --><el-button v-if="canReport" :disabled="!licenseGate.allowed('operations.sla')" type="primary" :loading="reporting" @click="submitReport('generate')">{{ t('sla.generateReport') }}</el-button>
          <!-- SLA 日程需要内容与自动分发两项权益，人工历史查询继续原入口。 -->
          <el-button v-if="canSchedule" :disabled="!licenseGate.allowed('reports.delivery_automation.sla')" :loading="reporting" @click="openScheduleDialog">{{ t('sla.scheduleReport') }}</el-button>
        </el-card>
        <!-- 用 el-card 组织此区域的内容层级与展示边界；在 reportPreview 时显示 --><el-card v-if="reportPreview" shadow="never" class="preview-card">
          <!-- 用 pre 组织此区域的内容层级与展示边界 --><pre>{{ JSON.stringify(reportPreview, null, 2) }}</pre>
        </el-card>
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
        <!-- 定时分发和 SLA 内容两项授权须同时满足。 -->
        <LicensingNotice v-if="canSchedule" :message="licenseGate.notice('reports.delivery_automation.sla')" :manage="auth.isAdmin" />
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="reportState.items" border>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" :label="t('sla.columns.job')" min-width="230" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('sla.columns.status')" width="110" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="output_format" :label="t('sla.columns.format')" width="100" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.createdAt')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.created_at) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.expiresAt')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.expires_at) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.actions')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 row.download_ready 时显示；处理 click 事件 --><el-button v-if="row.download_ready" link type="primary" @click="download(row)">{{ t('common.download') }}</el-button><!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>--</span></template></el-table-column>
          </el-table>
          <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 reportState.page；绑定 reportState.pageSize；处理 change 事件 --><AppPagination v-model:page="reportState.page" v-model:page-size="reportState.pageSize" :total="reportState.total" @change="loadReports" />
        </el-card>
        <!-- 用 el-card 组织此区域的内容层级与展示边界；在 reportState.schedules.length 时显示 --><el-card v-if="reportState.schedules.length" shadow="never" class="schedule-card">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>{{ t('sla.schedules') }}</template>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="reportState.schedules" border><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('sla.columns.name')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="frequency" :label="t('sla.columns.frequency')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('sla.columns.status')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('sla.columns.nextRun')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatDateTime(row.next_run_at) }}</template></el-table-column></el-table>
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 scheduleVisible --><el-dialog v-model="scheduleVisible" :title="t('sla.scheduleReport')" width="520px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.columns.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 reportForm.schedule_name --><el-input v-model="reportForm.schedule_name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.columns.frequency')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 reportForm.schedule_frequency --><el-select v-model="reportForm.schedule_frequency"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('sla.day')" value="daily" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('sla.week')" value="weekly" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('sla.month')" value="monthly" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('sla.notificationChannel')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 reportForm.notification_channel_id --><LazyRemoteSelect v-model="reportForm.notification_channel_id" :load-options="notificationLoader" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="scheduleVisible = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!licenseGate.allowed('reports.delivery_automation.sla')" :loading="reporting" @click="submitReport('schedule')">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// 商业准入提示独立于已有 SLA 角色和数据范围。
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
// 复用 ../../components/LicensingNotice.vue 的正式接口，避免在本模块复制其实现
import LicensingNotice from '../../components/LicensingNotice.vue'
// 经 useLicensingCapabilities 准备 licenseGate，供后续状态判断或输出复用
const licenseGate = useLicensingCapabilities()
// 引入当前页面所需依赖，保持模块边界清晰。
import { formatPercent as percent } from '../../utils/display.js'
// 复用 ../../utils/dateTime.js 的正式接口，避免在本模块复制其实现
import { formatLocaleDateTime as formatDateTime } from '../../utils/dateTime.js'
/**
 * SLA 运营：汇总/趋势/账号健康、主动探测与报告生成下载。
 * 依赖 slaOperations；生成探测/报告带 Idempotency-Key。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref, watch } from 'vue'
// 复用 ../../composables/useDownload 的正式接口，避免在本模块复制其实现
import { useDownload } from '../../composables/useDownload'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/PageHeader.vue 的正式接口，避免在本模块复制其实现
import PageHeader from '../../components/common/PageHeader.vue'
// 复用 ../../components/common/InlineError.vue 的正式接口，避免在本模块复制其实现
import InlineError from '../../components/common/InlineError.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/dashboard/LineChart.vue 的正式接口，避免在本模块复制其实现
import LineChart from '../../components/dashboard/LineChart.vue'
// 复用 ../../api/sla 的正式接口，避免在本模块复制其实现
import { slaOperations } from '../../api/sla'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { lookupLoaders } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeTab = ref('trends')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadingHealth = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reporting = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const probingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const scheduleVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const error = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportPreview = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ enterpriseId: auth.enterpriseId || null, providerId: null, poolId: null, accountId: null, modelId: null, protocol: '', range: [new Date(Date.now() - 24 * 3600 * 1000), new Date()], granularity: 'hour' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const summary = reactive({})
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendRows = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const health = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const eventState = reactive({ items: [], total: 0, page: 1, pageSize: 20 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportState = reactive({ items: [], schedules: [], total: 0, page: 1, pageSize: 20 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const reportForm = reactive({ period: 'day', output_format: 'csv', schedule_name: '', schedule_frequency: 'daily', notification_channel_id: null })

// 初始化或更新当前状态，供后续渲染和交互使用。
const canProbe = computed(() => ['admin', 'enterprise_owner', 'operations_admin'].includes(auth.role))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canReport = computed(() => ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin'].includes(auth.role))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canSchedule = computed(() => ['admin', 'enterprise_owner'].includes(auth.role))
/** 处理 scopedLoader 相关的页面状态与交互。 */
const scopedLoader = loader => options => loader({ ...options, enterprise_id: filters.enterpriseId || undefined })
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerLoader = scopedLoader(lookupLoaders.providers)
// 初始化或更新当前状态，供后续渲染和交互使用。
const poolLoader = scopedLoader(lookupLoaders.accountPools)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountLoader = scopedLoader(lookupLoaders.providerAccounts)
// 初始化或更新当前状态，供后续渲染和交互使用。
const modelLoader = lookupLoaders.modelCollections
// 初始化或更新当前状态，供后续渲染和交互使用。
const notificationLoader = scopedLoader(lookupLoaders.notificationChannels)

// 初始化或更新当前状态，供后续渲染和交互使用。
const params = computed(() => ({ enterprise_id: filters.enterpriseId || undefined, provider_id: filters.providerId || undefined, pool_id: filters.poolId || undefined, account_id: filters.accountId || undefined, model_id: filters.modelId || undefined, protocol: filters.protocol || undefined, start_at: filters.range?.[0]?.toISOString?.(), end_at: filters.range?.[1]?.toISOString?.(), granularity: filters.granularity }))
/** 处理 percent 相关的页面状态与交互。 */

/** 处理 formatDateTime 相关的页面状态与交互。 */

// 从响应式依赖派生 summaryCards，避免维护另一份可漂移状态
const summaryCards = computed(() => [
  { key: 'requests', label: t('sla.requests'), value: summary.requests ?? 0, hint: t('sla.requestVolume') },
  { key: 'success', label: t('sla.successRate'), value: percent(summary.success_rate), hint: `${summary.successes || 0} ${t('sla.successes')}` },
  { key: 'error', label: t('sla.errorRate'), value: percent(summary.error_rate), hint: `${summary.errors || 0} ${t('sla.errors')}` },
  { key: 'p95', label: 'P95', value: summary.p95_latency_ms == null ? '--' : `${summary.p95_latency_ms} ms`, hint: `P50 ${summary.p50_latency_ms ?? '--'} / P99 ${summary.p99_latency_ms ?? '--'}` },
  { key: 'accounts', label: t('sla.healthyAccounts'), value: `${summary.healthy_accounts || 0}/${summary.total_accounts || 0}`, hint: t('sla.accountAvailability') },
  { key: 'pools', label: t('sla.unavailablePools'), value: summary.unavailable_pools ?? 0, hint: t('sla.poolExhaustion') }
])
// 初始化或更新当前状态，供后续渲染和交互使用。
const trendChart = computed(() => ({ dates: trendRows.value.map(row => formatDateTime(row.bucket_start)), series: [
  { name: t('sla.successRate'), color: '#67c23a', values: trendRows.value.map(row => Number(row.success_rate || 0) * 100) },
  { name: t('sla.errorRate'), color: '#f56c6c', values: trendRows.value.map(row => Number(row.error_rate || 0) * 100) },
  { name: t('sla.accountAvailability'), color: '#409eff', values: trendRows.value.map(row => Number(row.account_availability_rate || 0) * 100) }
] }))
/** 处理 healthTag 相关的页面状态与交互。 */
const healthTag = value => ({ healthy: 'success', degraded: 'warning', unavailable: 'danger', unknown: 'info' }[value] || 'info')
/** 处理 severityTag 相关的页面状态与交互。 */
const severityTag = value => ({ critical: 'danger', warning: 'warning', info: 'info' }[value] || 'info')

/** 处理 loadSummaryAndTrends 相关的页面状态与交互。 */
async function loadSummaryAndTrends() {
  // One filter snapshot keeps both sections consistent across the sequential requests.
  // 身份或权益变化使迟到聚合响应失效，不能恢复旧工作台数据。
  const generation = slaGeneration
  // 固定 query 的成员与顺序，使后续处理有明确输入范围
  const query = { ...params.value }
  // 经 slaOperations.summary 准备 summaryData，供后续状态判断或输出复用
  const summaryData = await slaOperations.summary(query)
  // 根据 generation、slaGeneration、licenseGate、allowed 区分处理路径，只推进当前适用的逻辑
  if (generation !== slaGeneration || !licenseGate.allowed('operations.sla')) return
  // Sequential reads also work when an operator lowers the server budget to one slot.
  const trendData = await slaOperations.trends(query)
  // 根据 generation、slaGeneration、licenseGate、allowed 区分处理路径，只推进当前适用的逻辑
  if (generation !== slaGeneration || !licenseGate.allowed('operations.sla')) return
  // 通过 Object.assign 完成 SlaOperations 此阶段的边界操作
  Object.assign(summary, summaryData)
  // 同步 trendRows.value 的阶段状态，使后续读取反映本次处理结果
  trendRows.value = trendData.points || []
}
/** 处理 loadHealth 相关的页面状态与交互。 */
async function loadHealth(refresh = true) {
  // 单独分页或刷新需重新检查；整体加载已检查时复用本轮结果。
  if (refresh && !await licenseGate.ensure('operations.sla')) return
  // 健康查询完成时再次比对当前身份/权益观察，丢弃失效请求的数据。
  if (!licenseGate.allowed('operations.sla')) return
  // 保存 generation 的阶段状态，供 SlaOperations 后续判断与输出使用
  const generation = slaGeneration
  // 同步 loadingHealth.value 的阶段状态，使后续读取反映本次处理结果
  loadingHealth.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 slaOperations.accountHealth 准备 data，供后续状态判断或输出复用
    const data = await slaOperations.accountHealth({ ...params.value, page: health.page, per_page: health.pageSize })
    // 根据 generation、slaGeneration、licenseGate、allowed 区分处理路径，只推进当前适用的逻辑
    if (generation !== slaGeneration || !licenseGate.allowed('operations.sla')) return
    // 同步 health.items 的阶段状态，使后续读取反映本次处理结果
    health.items = data.items || []
    // 同步 health.total 的阶段状态，使后续读取反映本次处理结果
    health.total = data.total || 0
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { loadingHealth.value = false }
}
/** 处理 loadEvents 相关的页面状态与交互。 */
async function loadEvents() { const data = await slaOperations.events({ enterprise_id: filters.enterpriseId || undefined, page: eventState.page, per_page: eventState.pageSize }); eventState.items = data.items || []; eventState.total = data.total || 0 }
/** 处理 loadReports 相关的页面状态与交互。 */
async function loadReports() { const data = await slaOperations.reports({ enterprise_id: filters.enterpriseId || undefined, page: reportState.page, per_page: reportState.pageSize }); reportState.items = data.items || []; reportState.schedules = data.schedules || []; reportState.total = data.total || 0 }
/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
  error.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // Finish aggregate reads before account health so normal loading needs only one bulk slot.
    // 本次检查通过才发起新分析；无 SLA 时仍刷新历史事件、任务和报表。
    const available = await licenseGate.ensure('operations.sla')
    // 根据 available 区分处理路径，只推进当前适用的逻辑
    if (available) await loadSummaryAndTrends()
    // 通过 Promise.all 完成 SlaOperations 此阶段的边界操作
    await Promise.all([...(available && licenseGate.allowed('operations.sla') ? [loadHealth(false)] : []), loadEvents(), loadReports()])
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (cause) {
    // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
    error.value = cause?.message || t('sla.loadFailed')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}
/** 处理 runProbe 相关的页面状态与交互。 */
async function runProbe(targetType, targetId) {
  // 主动探测会触达外部供应方，每次点击前重新检查当前授权。
  if (!await licenseGate.ensure('operations.sla')) return ElMessage.warning(licenseGate.reason('operations.sla'))
  // 同步 probingId.value 的阶段状态，使后续读取反映本次处理结果
  probingId.value = targetId
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 slaOperations.createProbe 完成 SlaOperations 此阶段的边界操作
    await slaOperations.createProbe({ enterprise_id: filters.enterpriseId || undefined, target_type: targetType, target_id: targetId })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('sla.probeQueued'))
    // 通过 loadEvents 完成 SlaOperations 此阶段的边界操作
    await loadEvents()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { probingId.value = null }
}
/** 处理 openScheduleDialog 相关的页面状态与交互。 */
function openScheduleDialog() { Object.assign(reportForm, { schedule_name: '', schedule_frequency: 'daily', notification_channel_id: null }); scheduleVisible.value = true }
/** 处理 reportBody 相关的页面状态与交互。 */
function reportBody(mode) { return { ...params.value, mode, period: reportForm.period, output_format: reportForm.output_format, schedule_name: reportForm.schedule_name || undefined, schedule_frequency: reportForm.schedule_frequency, notification_channel_id: reportForm.notification_channel_id || undefined } }
// mode=generate 才占幂等键；preview 只取预览
async function submitReport(mode) {
  // 定时分发需双方授权，人工预览和新报告只要求 SLA。
  const action = mode === 'schedule' ? 'reports.delivery_automation.sla' : 'operations.sla'
  // 根据 licenseGate、ensure、action 区分处理路径，只推进当前适用的逻辑
  if (!await licenseGate.ensure(action)) return ElMessage.warning(licenseGate.reason(action))
  // 同步 reporting.value 的阶段状态，使后续读取反映本次处理结果
  reporting.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 slaOperations.createReport 准备 data，供后续状态判断或输出复用
    const data = await slaOperations.createReport(reportBody(mode))
    // 已有报告与任务历史始终允许刷新和下载。
    if (mode === 'preview') reportPreview.value = data
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else {
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(mode === 'schedule' ? t('sla.scheduleCreated') : t('sla.reportQueued'))
      // 同步 scheduleVisible.value 的阶段状态，使后续读取反映本次处理结果
      scheduleVisible.value = false
      // 通过 loadReports 完成 SlaOperations 此阶段的边界操作
      await loadReports()
    }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { reporting.value = false }
}
// 定义 download 的前端行为与交互边界。
const { runDownload } = useDownload()
// 定义异步函数 download，接收 row
async function download(row) {
  // Shared cancellation prevents a completed response from downloading after leaving the page.
  try {
    // 通过 runDownload 完成 SlaOperations 此阶段的边界操作
    await runDownload(
      (signal) => slaOperations.downloadReport(row.id, signal),
      `sla-report-${row.id}.${row.output_format}`
    )
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(error.message || t('common.requestFailed'))
  }
}

// Token 或权益快照变化撤回当前分析，并使并发请求不能重新填回旧数据。
let slaGeneration = 0
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [auth.token, auth.user?.id, licenseGate.allowed('operations.sla')], ([, , allowed]) => {
  // 同步 slaGeneration 的阶段状态，使后续读取反映本次处理结果
  slaGeneration += 1
  // 即使旧快照仍显示允许，账号改变也要立即撤回已有商业内容。
  for (const key of Object.keys(summary)) delete summary[key]
  // 同步 trendRows.value 的阶段状态，使后续读取反映本次处理结果
  trendRows.value = []
  // 同步 health.items 的阶段状态，使后续读取反映本次处理结果
  health.items = []
  // 同步 health.total 的阶段状态，使后续读取反映本次处理结果
  health.total = 0
  // 同步 reportPreview.value 的阶段状态，使后续读取反映本次处理结果
  reportPreview.value = null
  // 同步 scheduleVisible.value 的阶段状态，使后续读取反映本次处理结果
  scheduleVisible.value = false
  // 根据 allowed 区分处理路径，只推进当前适用的逻辑
  if (!allowed) {
    // 同步 activeTab.value 的阶段状态，使后续读取反映本次处理结果
    activeTab.value = 'reports'
  }
}, { immediate: true, flush: 'sync' })

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAll)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.filter-card,.content-tabs,.summary-grid{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .filter-control，避免影响其他区域 */.filter-control{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:190px}/* 将下列呈现约束限定到 .small-control，避免影响其他区域 */.small-control{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:120px}/* 将下列呈现约束限定到 .freshness，避免影响其他区域 */.freshness{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:8px 0 14px;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--el-text-color-secondary);/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:13px}/* 将下列呈现约束限定到 .freshness.stale，避免影响其他区域 */.freshness.stale{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--el-color-warning)}/* 将下列呈现约束限定到 .metric-card :deep(.el-card__body)，避免影响其他区域 */.metric-card :deep(.el-card__body){/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-height:110px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:8px}/* 将下列呈现约束限定到 .metric-card span,.metric-card small，避免影响其他区域 */.metric-card span,.metric-card small{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--el-text-color-secondary)}/* 将下列呈现约束限定到 .metric-card strong，避免影响其他区域 */.metric-card strong{/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:24px}/* 将下列呈现约束限定到 .detail-table，避免影响其他区域 */.detail-table{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:18px}/* 将下列呈现约束限定到 .report-actions，避免影响其他区域 */.report-actions{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:14px}/* 将下列呈现约束限定到 .report-actions :deep(.el-card__body)，避免影响其他区域 */.report-actions :deep(.el-card__body){/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:10px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap}/* 将下列呈现约束限定到 .preview-card，避免影响其他区域 */.preview-card{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:14px}/* 将下列呈现约束限定到 .preview-card pre，避免影响其他区域 */.preview-card pre{/* 约束元素尺寸，使此区域遵守容器的空间分配 */max-height:360px;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */overflow:auto;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */white-space:pre-wrap}/* 将下列呈现约束限定到 .schedule-card，避免影响其他区域 */.schedule-card{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:14px}
</style>

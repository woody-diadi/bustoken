<template>
  <PageContainer
    layout="domain-page"
    :title="t('enterpriseAlerting.title')"
    :subtitle="t('enterpriseAlerting.description')"
    :busy="loading"
    :error-message="loadError"
    @retry="loadAll"
  >
    <template #actions>

      <LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="enterpriseId"
        class="enterprise-input"
        :load-options="enterpriseLookup"
        :selected-options="enterpriseOptions"
        :clearable="false"
        remote-show-suffix
        :placeholder="t('enterpriseAlerting.enterprisePlaceholder')"
        @change="handleEnterpriseChange"
      />
      <el-button :icon="Refresh" circle :title="t('enterpriseAlerting.actions.refresh')" @click="loadAll" />
    </template>

    <el-alert
      type="success"
      :closable="false"
      show-icon
      :title="t('enterpriseAlerting.operationalNotice')"
      class="skeleton-notice"
    />

    <el-tabs v-model="tab" class="alert-tabs">
      <el-tab-pane :label="t('enterpriseAlerting.tabs.templates')" name="templates">
        <div class="scenario-grid">
          <el-card v-for="scenario in scenarios" :key="scenario.code" shadow="hover" class="scenario-card">
            <div class="scenario-heading">
              <div>
                <h3>{{ scenario.name }}</h3>
                <p>{{ scenario.description }}</p>
              </div>
              <div class="scenario-tags">
                <el-tag effect="plain">{{ t('enterpriseAlerting.labels.builtin') }} v{{ scenario.version }}</el-tag>
                <el-tag :type="scenario.evaluation_status === 'ready' ? 'success' : 'warning'">
                  {{ t(`enterpriseAlerting.labels.${scenario.evaluation_status}`) }}
                </el-tag>
              </div>
            </div>
            <dl>
              <dt>{{ t('enterpriseAlerting.labels.source') }}</dt>
              <dd>{{ scenario.source }}</dd>
              <dt>{{ t('enterpriseAlerting.labels.configurableConditions') }}</dt>
              <dd class="setting-summary">
                <el-tag v-for="field in scenario.setting_fields" :key="field.key" size="small" effect="plain">
                  {{ field.label }}：{{ settingDefaultLabel(field) }}
                </el-tag>
              </dd>
            </dl>
            <el-button type="primary" plain @click="openTemplate(scenario)">
              {{ t('enterpriseAlerting.actions.applyTemplate') }}
            </el-button>
          </el-card>
        </div>
      </el-tab-pane>

      <el-tab-pane :label="t('enterpriseAlerting.tabs.policies')" name="policies">
        <el-table :data="policies" row-key="id" stripe>
          <el-table-column prop="name" :label="t('enterpriseAlerting.labels.policyName')" min-width="180" />
          <el-table-column :label="t('enterpriseAlerting.labels.scenario')" min-width="190">
            <template #default="{ row }">{{ row.scenario?.name || row.scenario_code }}</template>
          </el-table-column>
          <el-table-column :label="t('enterpriseAlerting.labels.severity')" width="100">
            <template #default="{ row }"><el-tag :type="severityType(row.severity)">{{ row.severity }}</el-tag></template>
          </el-table-column>
          <el-table-column :label="t('enterpriseAlerting.labels.recipients')" min-width="240">
            <template #default="{ row }">

              <div class="recipient-summary">
                <span>站内 {{ recipientCount(row, 'in_app') }}</span>
                <span>邮件 {{ recipientCount(row, 'email') }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('enterpriseAlerting.labels.status')" width="145">
            <template #default="{ row }">

              <el-tag v-if="row.enabled" type="success">{{ t('common.enable') }}</el-tag>
              <el-tag v-else type="info">{{ t('common.disable') }}</el-tag>
              <div v-if="row.last_error_code" class="text-warning">{{ evaluationIssue(row.last_error_code) }}</div>
            </template>
          </el-table-column>
          <el-table-column :label="t('common.operation')" width="150" fixed="right">
            <template #default="{ row }">

              <el-button link type="primary" @click="openPolicy(row)">{{ t('enterpriseAlerting.actions.edit') }}</el-button>
              <el-button link type="danger" @click="removePolicy(row)">{{ t('enterpriseAlerting.actions.remove') }}</el-button>
            </template>
          </el-table-column>
          <template #empty><EmptyState compact /></template>
        </el-table>
      </el-tab-pane>

      <el-tab-pane :label="t('enterpriseAlerting.tabs.channels')" name="channels">
        <TableToolbar>
          <span>SMTP</span>
          <el-button type="primary" :icon="Plus" @click="openChannel()">
            {{ t('enterpriseAlerting.actions.createChannel') }}
          </el-button>
        </TableToolbar>
        <el-table :data="emailChannels" row-key="id" stripe>
          <el-table-column prop="name" :label="t('enterpriseAlerting.labels.channelName')" min-width="180" />
          <el-table-column prop="channel_code" :label="t('enterpriseAlerting.labels.channelCode')" min-width="150" />
          <el-table-column :label="t('enterpriseAlerting.labels.host')" min-width="220">
            <template #default="{ row }">{{ row.public_config?.host || '-' }}:{{ row.public_config?.port || '-' }}</template>
          </el-table-column>
          <el-table-column prop="status" :label="t('enterpriseAlerting.labels.status')" width="110" />
          <el-table-column :label="t('common.operation')" width="90">
            <template #default="{ row }"><el-button link type="primary" @click="openChannel(row)">{{ t('common.edit') }}</el-button></template>
          </el-table-column>
          <template #empty><EmptyState compact /></template>
        </el-table>
      </el-tab-pane>

      <el-tab-pane :label="t('enterpriseAlerting.tabs.events')" name="events">
        <el-table :data="events" row-key="id" stripe>
          <el-table-column prop="title" :label="t('enterpriseAlerting.labels.eventTitle')" min-width="220">
            <template #default="{ row }">
              {{ row.title }}
              <div v-if="row.evidence?.threshold_source">
                {{ t(`costManagement.warnings.${row.evidence.threshold_source}`) }}
                <span v-if="row.evidence.threshold_percent != null">{{ row.evidence.threshold_percent }}%</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('enterpriseAlerting.labels.scenario')" min-width="190">
            <template #default="{ row }">{{ scenarioName(row.scenario_code) }}</template>
          </el-table-column>
          <el-table-column :label="t('enterpriseAlerting.labels.subject')" min-width="180">
            <template #default="{ row }">{{ row.subject_type }} · {{ row.subject_key }}</template>
          </el-table-column>
          <el-table-column prop="severity" :label="t('enterpriseAlerting.labels.severity')" width="100" />
          <el-table-column prop="status" :label="t('enterpriseAlerting.labels.status')" width="100" />
          <el-table-column :label="t('enterpriseAlerting.labels.lastSeen')" min-width="180">
            <template #default="{ row }"><DateTimeText :value="row.last_seen_at" /></template>
          </el-table-column>
          <template #empty><EmptyState compact /></template>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <el-dialog v-model="policyDialog" :title="selectedScenario?.name || t('enterpriseAlerting.labels.policyName')" width="760px">
      <el-form label-position="top" class="form-grid">
        <el-form-item :label="t('enterpriseAlerting.labels.policyName')">
          <el-input v-model.trim="policyForm.name" maxlength="128" />
        </el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.severity')">
          <el-select v-model="policyForm.severity">
            <el-option v-for="value in ['info', 'warning', 'critical']" :key="value" :label="value" :value="value" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.cooldown')">
          <el-select v-model="policyForm.cooldown_seconds">
            <el-option v-for="option in cooldownOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.notifyRecovery')">
          <el-switch v-model="policyForm.notify_on_recovery" />
        </el-form-item>
        <el-form-item
          v-for="field in selectedScenario?.setting_fields || []"
          :key="field.key"
          :class="{ 'span-2': field.control === 'multi_select' }"
          :label="field.label"
        >
          <el-select
            v-model="policyForm.settings[field.key]"
            :multiple="field.control === 'multi_select'"
            :clearable="false"
            filterable
          >
            <el-option v-for="option in field.options" :key="`${field.key}-${option.value}`" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item class="span-2" :label="t('enterpriseAlerting.labels.notificationMode')">
          <el-select v-model="policyForm.notification_mode">
            <el-option :label="t('enterpriseAlerting.options.inAppOnly')" value="in_app" />
            <el-option :label="t('enterpriseAlerting.options.emailOnly')" value="email" />
            <el-option :label="t('enterpriseAlerting.options.inAppAndEmail')" value="in_app_email" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="usesInApp" class="span-2" :label="t('enterpriseAlerting.labels.inAppUsers')">
          <el-select v-model="policyForm.in_app_user_ids" multiple filterable clearable :placeholder="t('enterpriseAlerting.placeholders.selectUsers')">
            <el-option v-for="user in recipientCandidates" :key="user.id" :value="user.id" :label="userLabel(user)" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="usesEmail" class="span-2" :label="t('enterpriseAlerting.labels.emailUsers')">
          <el-select v-model="policyForm.email_user_ids" multiple filterable clearable :placeholder="t('enterpriseAlerting.placeholders.selectEmailUsers')">
            <el-option v-for="user in recipientCandidates" :key="user.id" :value="user.id" :label="userLabel(user)" :disabled="!user.email_configured" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="usesEmail" class="span-2" :label="t('enterpriseAlerting.labels.emailChannel')">
          <el-select v-model="policyForm.email_channel_id" clearable :placeholder="t('enterpriseAlerting.placeholders.selectChannel')">
            <el-option v-for="channel in emailChannels" :key="channel.id" :value="channel.id" :label="channel.name" :disabled="channel.status !== 'active'" />
          </el-select>
        </el-form-item>
        <el-form-item class="span-2" :label="t('enterpriseAlerting.labels.enabled')">
          <el-switch v-model="policyForm.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>

        <el-button @click="policyDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="savePolicy">{{ t('enterpriseAlerting.actions.savePolicy') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="channelDialog" :title="t('enterpriseAlerting.actions.createChannel')" width="700px">
      <el-form label-position="top" class="form-grid">
        <el-form-item :label="t('enterpriseAlerting.labels.channelName')"><el-input v-model.trim="channelForm.name" /></el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.channelCode')"><el-input v-model.trim="channelForm.channel_code" :disabled="Boolean(channelForm.id)" /></el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.host')"><el-input v-model.trim="channelForm.host" /></el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.port')">
          <el-select v-model="channelForm.port"><el-option :value="465" label="465" /><el-option :value="587" label="587" /><el-option :value="25" label="25" /></el-select>
        </el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.username')"><el-input v-model.trim="channelForm.username" /></el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.sender')"><el-input v-model.trim="channelForm.sender" /></el-form-item>
        <el-form-item class="span-2" :label="t('enterpriseAlerting.labels.password')">
          <el-input v-model="channelForm.secret" type="password" show-password :placeholder="channelForm.id ? t('enterpriseAlerting.placeholders.passwordEdit') : ''" />
        </el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.smtpSecurity')">
          <el-select v-model="channelForm.security_mode">
            <el-option label="SSL/TLS" value="ssl" />
            <el-option label="STARTTLS" value="starttls" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('enterpriseAlerting.labels.status')">
          <el-select v-model="channelForm.status"><el-option value="active" /><el-option value="disabled" /></el-select>
        </el-form-item>
      </el-form>
      <template #footer>

        <el-button @click="channelDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="saveChannel">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
/**
 * 企业告警管理：场景、策略 CRUD、事件与站内信。
 * 依赖 api/alerts.enterpriseAlerts；写策略走幂等接口。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Plus, Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/alerts 的正式接口，避免在本模块复制其实现
import { enterpriseAlerts } from '../../api/alerts'
// 复用 ../../api/management 的正式接口，避免在本模块复制其实现
import { management } from '../../api/management'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { enterpriseId, enterpriseQuery } = useEnterpriseScope(auth, t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseOptions = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const tab = ref('templates')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadError = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const scenarios = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const policies = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const recipientCandidates = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const channels = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const events = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const channelDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const editPolicyId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedScenario = ref(null)

// 初始化或更新当前状态，供后续渲染和交互使用。
const emailChannels = computed(() => channels.value.filter((channel) => channel.channel_type === 'smtp'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const usesInApp = computed(() => ['in_app', 'in_app_email'].includes(policyForm.notification_mode))
// 依赖通知模式：决定是否展示邮件渠道/收件人
const usesEmail = computed(() => ['email', 'in_app_email'].includes(policyForm.notification_mode))
// 初始化或更新当前状态，供后续渲染和交互使用。
const cooldownOptions = computed(() => [
  { value: 0, label: t('enterpriseAlerting.options.everyEvaluation') },
  { value: 300, label: t('enterpriseAlerting.options.fiveMinutes') },
  { value: 900, label: t('enterpriseAlerting.options.fifteenMinutes') },
  { value: 1800, label: t('enterpriseAlerting.options.thirtyMinutes') },
  { value: 3600, label: t('enterpriseAlerting.options.oneHour') },
  { value: 21600, label: t('enterpriseAlerting.options.sixHours') },
  { value: 43200, label: t('enterpriseAlerting.options.twelveHours') },
  { value: 86400, label: t('enterpriseAlerting.options.oneDay') },
  { value: 259200, label: t('enterpriseAlerting.options.threeDays') },
  { value: 604800, label: t('enterpriseAlerting.options.sevenDays') }
])
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyForm = reactive({ name: '', severity: 'warning', cooldown_seconds: 86400, notify_on_recovery: true, enabled: false, settings: {}, notification_mode: 'in_app', in_app_user_ids: [], email_user_ids: [], email_channel_id: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const channelForm = reactive({ id: null, name: '', channel_code: '', host: '', port: 465, username: '', sender: '', secret: '', security_mode: 'ssl', status: 'disabled' })

/** 处理 hasEnterprise 相关的页面状态与交互。 */
function hasEnterprise() { return !auth.isAdmin || Boolean(enterpriseId.value) }
/** 处理 queryParams 相关的页面状态与交互。 */
function queryParams() { return enterpriseQuery.value || {} }
/** 处理 bodyScope 相关的页面状态与交互。 */
function bodyScope(body) { return auth.isAdmin ? { ...body, enterprise_id: Number(enterpriseId.value) } : body }
/** 处理 settingDefaultLabel 相关的页面状态与交互。 */
function evaluationIssue(code) {
  if (code === 'upstream_window_stale') return t('enterpriseAlerting.labels.stale')
  if (code === 'upstream_balance_not_computable') return t('enterpriseAlerting.labels.notComputable')
  return code
}
function settingDefaultLabel(field) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const values = Array.isArray(field.default) ? field.default : [field.default]
  // 结束当前分支并向调用方传递结果或错误。
  return values.map((value) => field.options.find((option) => option.value === value)?.label || value).join('、')
}
/** 处理 severityType 相关的页面状态与交互。 */
function severityType(value) { return ({ critical: 'danger', warning: 'warning', info: 'info' })[value] || 'info' }
/** 处理 scenarioName 相关的页面状态与交互。 */
function scenarioName(code) { return scenarios.value.find((item) => item.code === code)?.name || code }
/** 处理 recipientCount 相关的页面状态与交互。 */
function recipientCount(row, type) { return (row.recipients || []).filter((recipient) => recipient.channel_type === type).length }
/** 处理 userLabel 相关的页面状态与交互。 */
function userLabel(user) { return user.email_configured ? `${user.username} · ${user.email}` : `${user.username} · ${t('enterpriseAlerting.messages.noEmail')}` }

/** 加载企业名称，并在管理员尚未选择企业时默认选中内置企业。 */
async function initializeEnterprise() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!auth.isAdmin || enterpriseOptions.value.length) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { items = [] } = await enterpriseLookup()
  // 同步 enterpriseOptions.value 的阶段状态，使后续读取反映本次处理结果
  enterpriseOptions.value = items
  // 根据当前状态选择对应的界面或交互分支。
  if (!enterpriseId.value) {
    // 同步 enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
    enterpriseId.value = items.find((item) => item.code === 'default')?.value ?? items[0]?.value ?? null
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (enterpriseId.value && auth.enterpriseName && !items.some((item) => String(item.value) === String(enterpriseId.value))) {
    // 经 enterpriseOptions.value.push 累积本轮成员，让后续处理使用完整列表
    enterpriseOptions.value.push({ value: enterpriseId.value, label: auth.enterpriseName })
  }
}

/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
  loadError.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 initializeEnterprise 完成 AlertManagement 此阶段的边界操作
    await initializeEnterprise()
    // 根据当前状态选择对应的界面或交互分支。
    if (!hasEnterprise()) { scenarios.value = []; policies.value = []; recipientCandidates.value = []; channels.value = []; events.value = []; return }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = queryParams()
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const [scenarioData, policyData, candidateData, channelData, eventData] = await Promise.all([
      enterpriseAlerts.scenarios(params),
      enterpriseAlerts.policies({ ...params, per_page: 200 }),
      enterpriseAlerts.recipientCandidates({ ...params, per_page: 200 }),
      management.list('notification-channels', { ...params, per_page: 1000 }),
      enterpriseAlerts.events({ ...params, per_page: 100 })
    ])
    // 同步 scenarios.value 的阶段状态，使后续读取反映本次处理结果
    scenarios.value = scenarioData.items || []
    // 同步 policies.value 的阶段状态，使后续读取反映本次处理结果
    policies.value = policyData.items || []
    // 同步 recipientCandidates.value 的阶段状态，使后续读取反映本次处理结果
    recipientCandidates.value = candidateData.items || []
    // 同步 channels.value 的阶段状态，使后续读取反映本次处理结果
    channels.value = channelData.items || []
    // 同步 events.value 的阶段状态，使后续读取反映本次处理结果
    events.value = eventData.items || []
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
    loadError.value = getErrorMessage(error, t('common.loadFailedDescription'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { loading.value = false }
}

/** 复制接口返回的 JSON 配置，保留嵌套选项并隔离表单修改。 */
function clonePolicySettings(settings) {
  // Vue 会代理模板和已存策略；JSON 配置通过序列化深拷贝，避免 structuredClone 拒绝代理。
  return JSON.parse(JSON.stringify(settings || {}))
}
/** 处理 resetPolicyForm 相关的页面状态与交互。 */
function resetPolicyForm(scenario) {
  // 每次打开都恢复独立副本，取消编辑不得污染内置模板默认值。
  Object.assign(policyForm, { name: scenario?.name || '', severity: scenario?.default_severity || 'warning', cooldown_seconds: 86400, notify_on_recovery: true, enabled: false, settings: clonePolicySettings(scenario?.default_settings), notification_mode: 'in_app', in_app_user_ids: [], email_user_ids: [], email_channel_id: null })
}
/** 处理 openTemplate 相关的页面状态与交互。 */
function openTemplate(scenario) { editPolicyId.value = null; selectedScenario.value = scenario; resetPolicyForm(scenario); policyDialog.value = true }
/** 处理 openPolicy 相关的页面状态与交互。 */
function openPolicy(row) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scenario = scenarios.value.find((item) => item.code === row.scenario_code)
  // 同步 selectedScenario.value 的阶段状态，使后续读取反映本次处理结果
  selectedScenario.value = scenario
  // 同步 editPolicyId.value 的阶段状态，使后续读取反映本次处理结果
  editPolicyId.value = row.id
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const recipients = row.recipients || []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const hasInApp = recipients.some((item) => item.channel_type === 'in_app')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const hasEmail = recipients.some((item) => item.channel_type === 'email')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const notificationMode = hasInApp && hasEmail ? 'in_app_email' : (hasEmail ? 'email' : 'in_app')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const settingKeys = new Set((scenario?.setting_fields || []).map((field) => field.key))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const savedSettings = Object.fromEntries(Object.entries(row.settings || {}).filter(([key]) => settingKeys.has(key)))
  // 已存多选数组也可能是代理；深拷贝默认值和有效配置，避免弹窗异常及修改列表原数据。
  Object.assign(policyForm, { name: row.name, severity: row.severity, cooldown_seconds: row.cooldown_seconds, notify_on_recovery: row.notify_on_recovery, enabled: row.enabled, settings: { ...clonePolicySettings(scenario?.default_settings), ...clonePolicySettings(savedSettings) }, notification_mode: notificationMode, in_app_user_ids: recipients.filter((item) => item.channel_type === 'in_app').map((item) => item.user_id), email_user_ids: recipients.filter((item) => item.channel_type === 'email').map((item) => item.user_id), email_channel_id: recipients.find((item) => item.channel_type === 'email')?.notification_channel_id || null })
  // 同步 policyDialog.value 的阶段状态，使后续读取反映本次处理结果
  policyDialog.value = true
}
/** 处理 recipientBindings 相关的页面状态与交互。 */
function recipientBindings() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const bindings = []
  // 根据当前状态选择对应的界面或交互分支。
  if (usesInApp.value && policyForm.in_app_user_ids.length) bindings.push({ channel_type: 'in_app', user_ids: policyForm.in_app_user_ids })
  // 根据当前状态选择对应的界面或交互分支。
  if (usesEmail.value && policyForm.email_user_ids.length) bindings.push({ channel_type: 'email', user_ids: policyForm.email_user_ids, notification_channel_id: policyForm.email_channel_id })
  // 结束当前分支并向调用方传递结果或错误。
  return bindings
}
// 保存策略前校验企业作用域，避免 admin 未选企业提交
async function savePolicy() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!selectedScenario.value) return ElMessage.warning(t('enterpriseAlerting.messages.selectScenario'))
  // 根据当前状态选择对应的界面或交互分支。
  if (usesEmail.value && !policyForm.email_channel_id) return ElMessage.warning(t('enterpriseAlerting.messages.emailChannelRequired'))
  // 根据当前状态选择对应的界面或交互分支。
  if (policyForm.enabled && !recipientBindings().some((binding) => binding.user_ids.length)) return ElMessage.warning(t('enterpriseAlerting.messages.recipientRequired'))
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = bodyScope({ scenario_code: selectedScenario.value.code, name: policyForm.name, severity: policyForm.severity, settings: policyForm.settings, cooldown_seconds: policyForm.cooldown_seconds, notify_on_recovery: policyForm.notify_on_recovery, enabled: policyForm.enabled, recipients: recipientBindings() })
    // 根据当前状态选择对应的界面或交互分支。
    if (editPolicyId.value) await enterpriseAlerts.updatePolicy(editPolicyId.value, body)
    // 根据当前状态选择对应的界面或交互分支。
    else await enterpriseAlerts.createPolicy(body)
    // 同步 policyDialog.value 的阶段状态，使后续读取反映本次处理结果
    policyDialog.value = false
    // 通过 loadAll 完成 AlertManagement 此阶段的边界操作
    await loadAll()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('enterpriseAlerting.messages.policySaved'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, t('common.failed'))) } finally { saving.value = false }
}
/** 处理 removePolicy 相关的页面状态与交互。 */
async function removePolicy(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('enterpriseAlerting.messages.removeConfirm'), t('common.confirm'))
    // 通过 enterpriseAlerts.removePolicy 完成 AlertManagement 此阶段的边界操作
    await enterpriseAlerts.removePolicy(row.id, queryParams())
    // 通过 loadAll 完成 AlertManagement 此阶段的边界操作
    await loadAll()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('enterpriseAlerting.messages.policyRemoved'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { if (error !== 'cancel') ElMessage.error(getErrorMessage(error, t('common.failed'))) }
}

/** 处理 openChannel 相关的页面状态与交互。 */
function openChannel(row = null) {
  // 通过 Object.assign 完成 AlertManagement 此阶段的边界操作
  Object.assign(channelForm, { id: row?.id || null, name: row?.name || '', channel_code: row?.channel_code || '', host: row?.public_config?.host || '', port: Number(row?.public_config?.port || 465), username: row?.public_config?.username || '', sender: row?.public_config?.sender || '', secret: '', security_mode: row?.public_config?.use_ssl === false ? 'starttls' : 'ssl', status: row?.status || 'disabled' })
  // 同步 channelDialog.value 的阶段状态，使后续读取反映本次处理结果
  channelDialog.value = true
}
/** 处理 saveChannel 相关的页面状态与交互。 */
async function saveChannel() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!channelForm.id && channelForm.status === 'active' && !channelForm.secret) return ElMessage.warning(t('enterpriseAlerting.messages.channelSecretRequired'))
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const existing = channels.value.find((item) => item.id === channelForm.id)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = bodyScope({ name: channelForm.name, channel_code: channelForm.channel_code, channel_type: 'smtp', status: channelForm.status, public_config: { ...(existing?.public_config || {}), host: channelForm.host, port: channelForm.port, username: channelForm.username, sender: channelForm.sender, use_ssl: channelForm.security_mode === 'ssl', starttls: channelForm.security_mode === 'starttls' }, event_types: existing?.event_types ?? null, ...(channelForm.secret ? { secret: channelForm.secret } : {}) })
    // 根据当前状态选择对应的界面或交互分支。
    if (channelForm.id) await management.update('notification-channels', channelForm.id, body)
    // 根据当前状态选择对应的界面或交互分支。
    else await management.create('notification-channels', body)
    // 同步 channelDialog.value 的阶段状态，使后续读取反映本次处理结果
    channelDialog.value = false
    // 通过 loadAll 完成 AlertManagement 此阶段的边界操作
    await loadAll()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('enterpriseAlerting.messages.channelSaved'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, t('common.failed'))) } finally { saving.value = false }
}
/** 处理 handleEnterpriseChange 相关的页面状态与交互。 */
async function handleEnterpriseChange() { await loadAll() }
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAll)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.enterprise-input{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:220px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-shrink:0}
/* 将下列呈现约束限定到 .skeleton-notice，避免影响其他区域 */
.skeleton-notice{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .alert-tabs，避免影响其他区域 */.alert-tabs{/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-width:0}/* 将下列呈现约束限定到 .scenario-grid，避免影响其他区域 */.scenario-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(2,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px}/* 将下列呈现约束限定到 .scenario-card h3，避免影响其他区域 */.scenario-card h3{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0 0 8px}/* 将下列呈现约束限定到 .scenario-card p，避免影响其他区域 */.scenario-card p{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary);/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */line-height:1.6}/* 将下列呈现约束限定到 .scenario-heading，避免影响其他区域 */.scenario-heading{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:space-between;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px}/* 将下列呈现约束限定到 .scenario-tags,.setting-summary，避免影响其他区域 */.scenario-tags,.setting-summary{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:flex-start;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:6px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap}/* 将下列呈现约束限定到 .scenario-tags，避免影响其他区域 */.scenario-tags{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:flex-end}/* 将下列呈现约束限定到 .scenario-card dl，避免影响其他区域 */.scenario-card dl{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:110px 1fr;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:8px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:18px 0}/* 将下列呈现约束限定到 .scenario-card dt，避免影响其他区域 */.scenario-card dt{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary)}/* 将下列呈现约束限定到 .scenario-card dd，避免影响其他区域 */.scenario-card dd{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0;/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-width:0;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */overflow-wrap:anywhere}/* 将下列呈现约束限定到 .recipient-summary，避免影响其他区域 */.recipient-summary{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px}/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */.form-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(2,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:0 18px}/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */.span-2{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-column:1/-1}/* 将下列呈现约束限定到 .form-grid :deep(.el-select),.form-grid :deep(.el-input-number)，避免影响其他区域 */.form-grid :deep(.el-select),.form-grid :deep(.el-input-number){/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}/* 把下列样式限定在 @media 声明的作用范围内 */@media(max-width:900px){/* 将下列呈现约束限定到 .scenario-grid,.form-grid，避免影响其他区域 */.scenario-grid,.form-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:1fr}/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */.span-2{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-column:auto}/* 将下列呈现约束限定到 .scenario-heading，避免影响其他区域 */.scenario-heading{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column}/* 将下列呈现约束限定到 .scenario-tags，避免影响其他区域 */.scenario-tags{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:flex-start}}
</style>

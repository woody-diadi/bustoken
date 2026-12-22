<template>
  <!-- 仅管理员可达的部署管理页始终保留，不依据商业组件或超额隐藏。 -->
  <PageContainer :title="t('licensing.title')" :initial-loading="loading" :error-message="failure" @retry="load">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="loading" @click="load">{{ t('common.refresh') }}</el-button></template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('licensing.enforcementScope')" type="info" :closable="false" />
    <!-- 试用、续期和增购均沿用离线完整文件，提醒不会产生在线购买或自动续期。 -->
    <el-card>
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('licensing.lifecycle.helpTitle') }}</h3>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('licensing.lifecycle.trial') }}</p>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('licensing.lifecycle.renewal') }}</p>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('licensing.lifecycle.noGrace') }}</p>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><LicensingContact />
    </el-card>
    <!-- 验签、人数和组件分别展示，不把目录等同于购买权限。 -->
    <el-card v-if="status">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 status.verification_error_code 时显示 --><el-alert v-if="status.verification_error_code" :title="reason(status.verification_error_code)" type="error" :closable="false" />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 status.user_limit_exceeded 时显示 --><el-alert v-else-if="status.user_limit_exceeded" :title="reason('LICENSE_USER_LIMIT_EXCEEDED')" type="error" :closable="false" />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 modelInference 时显示 --><el-alert v-if="modelInference" :title="modelInference.allowed ? t('licensing.modelRequestsAllowed') : reason(modelInference.reason_code)" :type="modelInference.allowed ? 'success' : 'warning'" :closable="false" />
      <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.edition')">{{ status.effective_edition ? t(`licensing.${status.effective_edition}`) : t('licensing.invalid') }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.verification')">{{ t(`licensing.verificationValues.${status.license_verification}`) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.enabledAccounts')">{{ status.user_count }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.authorizedLimit')">{{ status.authorized_user_limit ?? t('licensing.invalid') }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.communityLimit')">{{ status.community_user_limit }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.expires')">{{ expiry(status.expires_at) }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.deployment')">{{ status.deployment_id || t('licensing.uninitialized') }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.acceptedRevision')">{{ status.accepted_revision }}</el-descriptions-item>
      </el-descriptions>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('licensing.countPolicy') }}</p>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 !status.deployment_id 时显示；处理 click 事件 --><el-button v-if="!status.deployment_id" :loading="initializing" @click="initialize">{{ t('licensing.initialize') }}</el-button>
    </el-card>
    <!-- 有效授权只来自服务端验签，精确区分目录归属、购买项和本轮执行范围。 -->
    <el-card>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="catalog" row-key="key">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('licensing.component')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ componentName(row.key) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="key" :label="t('licensing.componentKey')" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('licensing.classification')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(`licensing.${row.edition}`) }}</template></el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('licensing.authorization')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(authorized(row.key) ? 'licensing.authorized' : 'licensing.unauthorized') }}</template></el-table-column>
      </el-table>
    </el-card>
    <!-- 用 LicensingImport 组织此区域的内容层级与展示边界；处理 imported 事件 --><LicensingImport :initialized="Boolean(status?.deployment_id)" :installation-version="status?.installation_version || 0" @imported="refreshAfterChange" />
  </PageContainer>
</template>

<script setup>
// 状态查询和文件管理使用专用 API，不从浏览器缓存推导权益或跨企业人数。
import { computed, inject, onMounted, ref } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 ../../api/licensing 的正式接口，避免在本模块复制其实现
import { licensingApi } from '../../api/licensing'
// 授权期限和其他管理页面沿用相同的时间显示规则。
import { formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ./LicensingImport.vue 的正式接口，避免在本模块复制其实现
import LicensingImport from './LicensingImport.vue'
import LicensingContact from '../../components/LicensingContact.vue'
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 导入或初始化成功后同步刷新公共提醒，到期也能通过管理流程恢复。
const refreshLicensingLifecycle = inject('refreshLicensingLifecycle', null)
// 将 status 纳入响应式状态，使界面跟随其变化更新
const status = ref(null)
// 将 catalog 纳入响应式状态，使界面跟随其变化更新
const catalog = ref([])
// 将 capabilities 纳入响应式状态，使界面跟随其变化更新
const capabilities = ref(null)
// 将 loading 纳入响应式状态，使界面跟随其变化更新
const loading = ref(false)
// 将 initializing 纳入响应式状态，使界面跟随其变化更新
const initializing = ref(false)
// 将 failure 纳入响应式状态，使界面跟随其变化更新
const failure = ref('')
// 为 reason 固定可复用的处理边界，调用时再执行函数体
const reason = (code) => t(`licensing.reasons.${code}`)
// 从响应式依赖派生 modelInference，避免维护另一份可漂移状态
const modelInference = computed(() => capabilities.value?.actions?.['model.inference'] || null)
// 为 componentName 固定可复用的处理边界，调用时再执行函数体
const componentName = (key) => t(`licensing.components.${key.replaceAll('.', '_')}`)
// 为 authorized 固定可复用的处理边界，调用时再执行函数体
const authorized = (key) => status.value?.authorized_components.includes(key) === true
// 为 expiry 固定可复用的处理边界，调用时再执行函数体
const expiry = (value) => status.value?.license_verification !== 'verified' ? t('licensing.invalid')
  : value === null ? t('licensing.permanent') : formatDateTime(new Date(value * 1000).toISOString())

// 定义异步函数 load，接收 无显式参数
async function load() {
  // 请求失败清除旧授权展示，管理员仍可重试和进入恢复流程。
  loading.value = true
  // 同步 failure.value 的阶段状态，使后续读取反映本次处理结果
  failure.value = ''
  // 同步 status.value 的阶段状态，使后续读取反映本次处理结果
  status.value = null
  // 同步 capabilities.value 的阶段状态，使后续读取反映本次处理结果
  capabilities.value = null
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 Promise.all 准备 [current, components, currentCapabilities]，供后续状态判断或输出复用
    const [current, components, currentCapabilities] = await Promise.all([
      licensingApi.status(), licensingApi.components(), licensingApi.capabilities()
    ])
    // 同步 status.value 的阶段状态，使后续读取反映本次处理结果
    status.value = current
    // 同步 catalog.value 的阶段状态，使后续读取反映本次处理结果
    catalog.value = components.components
    // 同步 capabilities.value 的阶段状态，使后续读取反映本次处理结果
    capabilities.value = currentCapabilities
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (cause) { failure.value = errorMessage(cause, t('common.loadFailedDescription')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { loading.value = false }
}

// 定义异步函数 initialize，接收 无显式参数
async function initialize() {
  // 显式管理操作仅生成稳定绑定标识，不签发文件或授予商业权益。
  initializing.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { await licensingApi.initialize(); await refreshAfterChange() }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { initializing.value = false }
}

// 定义异步函数 refreshAfterChange，接收 无显式参数
async function refreshAfterChange() {
  // 页面与公共提醒分别重读服务端，完整授权替换后立即反映人数和期限变化。
  await Promise.all([load(), refreshLicensingLifecycle?.()])
}

// 页面重新进入时读取最新状态，许可导入后也立即刷新。
onMounted(load)
</script>

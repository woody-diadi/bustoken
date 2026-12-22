<template>
  <!-- 完整签名文件留在当前页内存，管理员先看差异再提交。 -->
  <el-card>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>{{ t('licensing.importTitle') }}</template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('licensing.importHelp') }}</p>
    <!-- 在此边界接收用户输入，并保持声明的表单属性；处理 change 事件 --><input type="file" accept=".json,application/json" :disabled="busy" :aria-label="t('licensing.chooseFile')" @change="readFile" />
    <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 document --><el-input v-model="document" type="textarea" :rows="5" :disabled="busy" :placeholder="t('licensing.documentPlaceholder')" />
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="busy" :disabled="!initialized || !document.trim()" @click="previewDocument">
      {{ t('licensing.preview') }}
    </el-button>
    <!-- 用 p 组织此区域的内容层级与展示边界；在 !initialized 时显示 --><p v-if="!initialized">{{ t('licensing.initializeFirst') }}</p>
    <!-- 人数变化和移除项明确可见，导入时后端还会核对版本与预览摘要。 -->
    <template v-if="preview">
      <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.revision')">{{ preview.revision }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.authorizedLimit')">{{ preview.authorized_user_limit }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.enabledAccounts')">{{ preview.user_count }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('licensing.expires')">{{ expiry(preview.expires_at) }}</el-descriptions-item>
      </el-descriptions>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 preview.user_limit_exceeded 时显示 --><el-alert v-if="preview.user_limit_exceeded" :title="t('licensing.overLimitPreview')" type="warning" :closable="false" />
      <!-- 用 p 组织此区域的内容层级与展示边界；按 group in differences 重复渲染 --><p v-for="group in differences" :key="group.key">
        <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t(`licensing.${group.key}`) }}：</strong>
        {{ preview[group.field].map(componentName).join('、') || t('licensing.none') }}
      </p>
      <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 confirmed --><el-checkbox v-model="confirmed">{{ t('licensing.confirmChanges') }}</el-checkbox>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="busy" :disabled="!confirmed" @click="importDocument">{{ t('licensing.import') }}</el-button>
    </template>
  </el-card>
</template>

<script setup>
// 文件读取有字节限制；前端既不验签也不从 commercial 标记推导组件。
import { computed, ref, watch } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../api/licensing 的正式接口，避免在本模块复制其实现
import { licensingApi } from '../../api/licensing'
// 授权期限和其他管理页面沿用相同的时间显示规则。
import { formatDateTime } from '../../utils/dateTime'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ initialized: Boolean, installationVersion: { type: Number, default: 0 } })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['imported'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 document 纳入响应式状态，使界面跟随其变化更新
const document = ref('')
// 将 preview 纳入响应式状态，使界面跟随其变化更新
const preview = ref(null)
// 将 confirmed 纳入响应式状态，使界面跟随其变化更新
const confirmed = ref(false)
// 将 busy 纳入响应式状态，使界面跟随其变化更新
const busy = ref(false)
// 从响应式依赖派生 differences，避免维护另一份可漂移状态
const differences = computed(() => [
  { key: 'added', field: 'added_components' }, { key: 'removed', field: 'removed_components' },
  { key: 'retained', field: 'retained_components' }
])
// 为 componentName 固定可复用的处理边界，调用时再执行函数体
const componentName = (key) => t(`licensing.components.${key.replaceAll('.', '_')}`)
// 为 expiry 固定可复用的处理边界，调用时再执行函数体
const expiry = (value) => value === null ? t('licensing.permanent') : formatDateTime(new Date(value * 1000).toISOString())

// 文件编辑和授权版本刷新使旧预览失效，不能确认并导入另一份内容。
watch([document, () => props.installationVersion], () => { preview.value = null; confirmed.value = false })

// 定义异步函数 readFile，接收 event
async function readFile(event) {
  // 超过后端同一资源上限的文件不读入；严格 UTF-8 避免被浏览器静默修复。
  const file = event.target.files?.[0]
  // 根据 file 区分处理路径，只推进当前适用的逻辑
  if (!file) return
  // 选新文件立即撤销旧正文与预览，读取失败不能误导用户继续确认上一份授权。
  document.value = ''
  // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
  preview.value = null
  // 同步 confirmed.value 的阶段状态，使后续读取反映本次处理结果
  confirmed.value = false
  // 根据 file、size 区分处理路径，只推进当前适用的逻辑
  if (file.size > 64000) { event.target.value = ''; ElMessage.warning(t('licensing.fileTooLarge')); return }
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { document.value = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch { ElMessage.error(t('licensing.fileInvalid')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { event.target.value = '' }
}

// 定义异步函数 previewDocument，接收 无显式参数
async function previewDocument() {
  // 请求期间禁改正文，仍核对内容以防代码或账号状态变化造成迟到预览。
  const selected = document.value
  // 状态刷新也会使原版本失效，迟到响应不能重新显示此前撤销的确认。
  const selectedVersion = props.installationVersion
  // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
  preview.value = null
  // 同步 confirmed.value 的阶段状态，使后续读取反映本次处理结果
  confirmed.value = false
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 licensingApi.preview 准备 result，供后续状态判断或输出复用
    const result = await licensingApi.preview(selected)
    // 根据 document、value、selected、props、installationVersion 区分处理路径，只推进当前适用的逻辑
    if (document.value === selected && props.installationVersion === selectedVersion && props.initialized) preview.value = result
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { busy.value = false }
}

// 定义异步函数 importDocument，接收 无显式参数
async function importDocument() {
  // 明确确认差异才提交；服务端承担版本 CAS、实时人数与签名二次验证。
  if (!preview.value || !confirmed.value) return
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 licensingApi.import 完成 LicensingImport 此阶段的边界操作
    await licensingApi.import(document.value, preview.value)
    // 同步 document.value 的阶段状态，使后续读取反映本次处理结果
    document.value = ''
    // 同步 preview.value 的阶段状态，使后续读取反映本次处理结果
    preview.value = null
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('licensing.imported'))
    // 通过已声明的事件通知父组件，由父级协调后续状态变更
    emit('imported')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 被拒绝后必须重新预览，不允许重复提交已过时的确认。
    preview.value = null
    // 同步 confirmed.value 的阶段状态，使后续读取反映本次处理结果
    confirmed.value = false
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { busy.value = false }
}
</script>

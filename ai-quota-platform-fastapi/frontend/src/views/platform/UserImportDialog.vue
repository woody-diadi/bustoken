<template>
  <!-- 提交期间保留结果窗口，避免关闭后误认为请求取消而重复上传。 -->
  <el-dialog :model-value="modelValue" :title="t('users.import.title')" width="760px" :close-on-click-modal="!pending" :close-on-press-escape="!pending" :show-close="!pending" @update:model-value="emit('update:modelValue', $event)">
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('users.import.instructions') }}</p>
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 auth.isAdmin 时显示 --><el-form-item v-if="auth.isAdmin" :label="t('users.enterprise')">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 enterpriseId --><LazyRemoteSelect v-model="enterpriseId" :load-options="enterpriseLookup" :disabled="pending" :placeholder="t('users.selectEnterprise')" />
      </el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item v-else :label="t('users.enterprise')"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ auth.enterpriseName }}</span></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('users.import.file')">
        <!-- 用 el-upload 组织此区域的内容层级与展示边界；绑定 files --><el-upload ref="uploader" v-model:file-list="files" action="#" accept=".xlsx" :auto-upload="false" :limit="1" :disabled="pending" :on-change="chooseFile" :on-exceed="fileExceeded" :on-remove="clearResult">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button :disabled="pending">{{ t('users.import.selectFile') }}</el-button>
        </el-upload>
      </el-form-item>
    </el-form>
    <!-- 等待授权检查不弹警告，确认的拒绝仍明确可见。 -->
    <LicensingNotice :message="licenseGate.notice('user.create_enabled')" :manage="auth.isAdmin" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 message 时显示 --><el-alert v-if="message" :title="message" type="error" :closable="false" show-icon />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 errors.length 时显示 --><el-table v-if="errors.length" :data="errors" max-height="300" class="import-errors">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="row" :label="t('users.import.row')" width="80" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('users.import.field')" width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ fieldLabel(row.field) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="message" :label="t('users.import.reason')" />
    </el-table>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="downloading" :disabled="pending" @click="downloadTemplate">{{ t('users.import.downloadTemplate') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="pending" @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="pending" :disabled="!files.length || !licenseGate.allowed('user.create_enabled')" @click="submit">{{ t('users.import.submit') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
// 文件和结果仅在打开的对话框内存活，不写浏览器存储。
import { ref } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../composables/useLicensingCapabilities 的正式接口，避免在本模块复制其实现
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../api/userImport 的正式接口，避免在本模块复制其实现
import { userImportApi } from '../../api/userImport'
// 复用 ../../utils/download 的正式接口，避免在本模块复制其实现
import { saveBlob } from '../../utils/download'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/LicensingNotice.vue 的正式接口，避免在本模块复制其实现
import LicensingNotice from '../../components/LicensingNotice.vue'

// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ modelValue: Boolean, initialEnterpriseId: { type: Number, default: null } })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['update:modelValue', 'imported'])
// 经 useAuthStore 准备 auth，供后续状态判断或输出复用；经 useI18n 准备 { t }，供后续状态判断或输出复用；经 useLicensingCapabilities 准备 licenseGate，供后续状态…
const auth = useAuthStore(), { t } = useI18n(), licenseGate = useLicensingCapabilities()
// 将 enterpriseId 纳入响应式状态，使界面跟随其变化更新
const enterpriseId = ref(auth.isAdmin ? props.initialEnterpriseId : auth.enterpriseId)
// 将 files 纳入响应式状态，使界面跟随其变化更新；将 uploader 纳入响应式状态，使界面跟随其变化更新；将 errors 纳入响应式状态，使界面跟随其变化更新；将 message 纳入响应式状态，使界面跟随其变化更新
const files = ref([]), uploader = ref(null), errors = ref([]), message = ref('')
// 将 pending 纳入响应式状态，使界面跟随其变化更新；将 downloading 纳入响应式状态，使界面跟随其变化更新
const pending = ref(false), downloading = ref(false)
// 后端字段名转换为页面标签，未知字段也不拼接上传单元格内容。
const fields = { username: 'users.username', password: 'users.password', email: 'users.email', employee_no: 'users.employeeNo', role: 'users.role', department_code: 'users.import.departmentCode', position: 'users.position' }
// 为 fieldLabel 固定可复用的处理边界，调用时再执行函数体
const fieldLabel = field => fields[field] ? t(fields[field]) : '—'
// 定义函数 clearResult，接收 无显式参数
function clearResult() { errors.value = []; message.value = '' }
// 定义函数 chooseFile，接收 file
function chooseFile(file) {
  // 通过 clearResult 完成 UserImportDialog 此阶段的边界操作
  clearResult()
  // 客户端早拒绝仅改善体验，后端仍验证 ZIP 内容、大小和所有行。
  if (!file.name.toLowerCase().endsWith('.xlsx') || file.size > 2 * 1024 * 1024) {
    // 通过 uploader.value?.clearFiles 完成 UserImportDialog 此阶段的边界操作
    uploader.value?.clearFiles()
    // 同步 message.value 的阶段状态，使后续读取反映本次处理结果
    message.value = t('users.import.invalidFile')
  }
}
// 定义函数 fileExceeded，接收 无显式参数
function fileExceeded() { ElMessage.warning(t('users.import.oneFile')) }
// 定义异步函数 downloadTemplate，接收 无显式参数
async function downloadTemplate() {
  // 同步 downloading.value 的阶段状态，使后续读取反映本次处理结果
  downloading.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { saveBlob(await userImportApi.template(), 'users-import-template.xlsx') }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (error) { message.value = errorMessage(error, t('common.loadFailed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { downloading.value = false }
}
// 定义异步函数 submit，接收 无显式参数
async function submit() {
  // 根据 pending、value、files、raw 区分处理路径，只推进当前适用的逻辑
  if (pending.value || !files.value[0]?.raw) return
  // 通过 clearResult 完成 UserImportDialog 此阶段的边界操作
  clearResult()
  // 根据 auth、isAdmin、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin && !enterpriseId.value) { message.value = t('users.enterpriseRequired'); return }
  // 同步 pending.value 的阶段状态，使后续读取反映本次处理结果
  pending.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 提交前重新观察名额；角色、组织和整批名额仍由服务端事务独立核对。
    if (!await licenseGate.ensure('user.create_enabled')) { message.value = licenseGate.reason('user.create_enabled'); return }
    // 经 FormData 准备 body，供后续状态判断或输出复用
    const body = new FormData()
    // 通过 body.append 完成 UserImportDialog 此阶段的边界操作
    body.append('file', files.value[0].raw)
    // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
    if (auth.isAdmin) body.append('enterprise_id', String(enterpriseId.value))
    // 经 userImportApi.upload 准备 result，供后续状态判断或输出复用
    const result = await userImportApi.upload(body)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('users.import.success', { count: result.data.success_count }))
    // 通过 uploader.value?.clearFiles 完成 UserImportDialog 此阶段的边界操作
    uploader.value?.clearFiles()
    // 通过已声明的事件通知父组件，由父级协调后续状态变更
    emit('imported')
    // 通过已声明的事件通知父组件，由父级协调后续状态变更
    emit('update:modelValue', false)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errors.value 的阶段状态，使后续读取反映本次处理结果
    errors.value = error.response?.data?.data?.errors || []
    // 网络异常时服务器可能已提交，提示先检查列表，不能宣称已自动回滚。
    message.value = error.response ? errorMessage(error, t('users.import.failed')) : t('users.import.unknownResult')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { pending.value = false }
}
</script>

<style scoped>
/* 长错误列表在对话框内滚动，不挤出提交和模板入口。 */
.import-errors { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
</style>

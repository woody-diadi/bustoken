<template>
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="storage-settings">
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
      title="按企业维护日志的热、温、冷分层参数"
      description="V2 归档执行器会保留用量事实的稳定索引，把完整快照压缩到温存储，再写入带校验清单的冷存储；审计日志按热表、归档表和冷文件分层。"
      type="info"
      :closable="false"
      show-icon
    />

    <!-- 用 div 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示 --><div v-if="auth.isAdmin" class="enterprise-picker">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="picker-label">配置企业</div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="picker-help">存储策略按企业隔离，请先选择要维护的企业。</div>
      </div>
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 selectedEnterpriseId --><LazyRemoteSelect
        v-model="selectedEnterpriseId"
        :load-options="enterpriseLookup"
        placeholder="请选择企业"
        class="enterprise-select"
      />
    </div>

    <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 auth.isAdmin && !selectedEnterpriseId 时显示 --><el-empty
      v-if="auth.isAdmin && !selectedEnterpriseId"
      description="选择企业后查看和维护存储策略"
      :image-size="96"
    />

    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="tier-flow" aria-label="日志存储分层">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="tier-card hot">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="tier-name">热数据</span>
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>在线主表</strong>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>高频查询</span>
        </div>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="tier-arrow">→</span>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="tier-card warm">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="tier-name">温数据</span>
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>归档表</strong>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>历史查询</span>
        </div>
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="tier-arrow">→</span>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="tier-card cold">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="tier-name">冷数据</span>
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>文件存储</strong>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>长期留存</span>
        </div>
      </div>

      <!-- 用 el-card 组织此区域的内容层级与展示边界；在 form.archive_enabled 时显示 --><el-card v-if="form.archive_enabled" v-loading="statusLoading" shadow="never" class="status-card">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <div class="card-header">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="card-title">归档运行状态</div>
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="card-subtitle">数量为当前企业各存储层中的可查询索引记录。</div>
            </div>
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="header-actions">
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle title="刷新状态" aria-label="刷新状态" @click="loadStatus" />
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="running" @click="runNow">立即执行一批</el-button>
            </div>
          </div>
        </template>

        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="status-grid">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="status-group">
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="status-title">用量事实</span>
            <!-- 用 el-statistic 组织此区域的内容层级与展示边界 --><el-statistic title="热数据" :value="archiveStatus?.usage?.hot || 0" />
            <!-- 用 el-statistic 组织此区域的内容层级与展示边界 --><el-statistic title="温数据" :value="archiveStatus?.usage?.warm || 0" />
            <!-- 用 el-statistic 组织此区域的内容层级与展示边界 --><el-statistic title="冷数据" :value="archiveStatus?.usage?.cold || 0" />
          </div>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="status-group">
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="status-title">审计日志</span>
            <!-- 用 el-statistic 组织此区域的内容层级与展示边界 --><el-statistic title="热数据" :value="archiveStatus?.audit?.hot || 0" />
            <!-- 用 el-statistic 组织此区域的内容层级与展示边界 --><el-statistic title="温数据" :value="archiveStatus?.audit?.warm || 0" />
            <!-- 用 el-statistic 组织此区域的内容层级与展示边界 --><el-statistic title="冷数据" :value="archiveStatus?.audit?.cold || 0" />
          </div>
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 archiveStatus?.last_manifest 时显示 --><div v-if="archiveStatus?.last_manifest" class="last-manifest">
          最近冷归档：{{ archiveStatus.last_manifest.record_type }}，
          {{ archiveStatus.last_manifest.record_count }} 条，
          <!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="archiveStatus.last_manifest.completed_at" />
        </div>
      </el-card>

      <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card v-loading="loading" shadow="never" class="settings-card">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <div class="card-header">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="card-title">数据保留策略</div>
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="card-subtitle">这些天数是归档执行器迁移到下一层存储的判断边界。</div>
            </div>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle title="刷新" aria-label="刷新" @click="load" />
          </div>
        </template>

        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 errorMessage 时显示 --><el-alert
          v-if="errorMessage"
          :title="errorMessage"
          type="error"
          :closable="false"
          show-icon
          class="load-error"
        />

        <!-- 集中管理此组输入的校验与提交边界；处理 submit 事件 --><el-form :model="form" label-position="top" @submit.prevent>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="自动归档">
            <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.archive_enabled --><el-switch v-model="form.archive_enabled" />
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="field-help">关闭后自动任务和“立即执行”都不会迁移该企业的数据。</div>
          </el-form-item>

          <!-- 保留天数为必填，非法或清空值会在比较冷热期限前拦截。 -->
          <div class="form-grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="用量日志热数据保留天数" required>
              <!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 form.usage_log_retention_days --><NumericInput
                v-model="form.usage_log_retention_days"
                required
                :min="7"
                :max="1095"
                :precision="0"
              />
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="field-help">保留期满后，归档执行器将用量日志移入温存储。</div>
            </el-form-item>

            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="用量日志温数据保留天数" required>
              <!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.usage_log_warm_retention_days --><el-input-number
                v-model="form.usage_log_warm_retention_days"
                :min="8"
                :max="3650"
                :step="1"
                controls-position="right"
              />
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="field-help">必须大于热数据保留天数。到期后完整快照写入冷存储。</div>
            </el-form-item>

            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="审计日志热数据保留天数" required>
              <!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 form.audit_log_hot_retention_days --><NumericInput
                v-model="form.audit_log_hot_retention_days"
                required
                :min="7"
                :max="1095"
                :precision="0"
              />
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="field-help">默认 90 天；供归档执行器判断何时迁移到温数据表。</div>
            </el-form-item>

            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="审计日志温数据保留天数" required>
              <!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 form.audit_log_warm_retention_days --><NumericInput
                v-model="form.audit_log_warm_retention_days"
                required
                :min="8"
                :max="3650"
                :precision="0"
              />
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="field-help">必须大于热数据天数；默认 365 天，作为导出到冷存储的边界。</div>
            </el-form-item>

            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="冷数据导出目录">
              <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.cold_data_export_path --><el-input
                v-model="form.cold_data_export_path"
                placeholder="例如：tenant-archive"
                clearable
              />
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="field-help">填写全局 ARCHIVE_COLD_ROOT 下的相对子目录；留空时只迁移到温存储。</div>
            </el-form-item>
          </div>

          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-actions">
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="save">保存存储策略</el-button>
          </div>
        </el-form>
      </el-card>
    </template>
  </div>
</template>

<script setup>
/**
 * 存储与归档策略面板：读写 /management/storage-settings，并可手动触发归档。
 * 依赖 api/management；admin 通过 enterpriseId 作用域切换企业。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { onMounted, reactive, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../api/management 的正式接口，避免在本模块复制其实现
import { management } from '../../api/management'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/NumericInput.vue 的正式接口，避免在本模块复制其实现
import NumericInput from '../../components/common/NumericInput.vue'
// 在序列化或数值转换前检查当前原文，避免错误字段沿用旧值。
import { validateNumericFields } from '../../utils/numericInput.js'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 数值错误使用与共享控件相同的双语提示。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedEnterpriseId = ref(auth.enterpriseId ?? null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const running = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const statusLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const archiveStatus = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = reactive({
  archive_enabled: true,
  usage_log_retention_days: 30,
  usage_log_warm_retention_days: 180,
  audit_log_hot_retention_days: 90,
  audit_log_warm_retention_days: 365,
  cold_data_export_path: ''
})

/** 处理 applySettings 相关的页面状态与交互。 */
function applySettings(settings = {}) {
  // 同步 form.archive_enabled 的阶段状态，使后续读取反映本次处理结果
  form.archive_enabled = settings.archive_enabled ?? true
  // 同步 form.usage_log_retention_days 的阶段状态，使后续读取反映本次处理结果
  form.usage_log_retention_days = Number(settings.usage_log_retention_days ?? 30)
  // 同步 form.usage_log_warm_retention_days 的阶段状态，使后续读取反映本次处理结果
  form.usage_log_warm_retention_days = Number(settings.usage_log_warm_retention_days ?? 180)
  // 同步 form.audit_log_hot_retention_days 的阶段状态，使后续读取反映本次处理结果
  form.audit_log_hot_retention_days = Number(settings.audit_log_hot_retention_days ?? 90)
  // 同步 form.audit_log_warm_retention_days 的阶段状态，使后续读取反映本次处理结果
  form.audit_log_warm_retention_days = Number(settings.audit_log_warm_retention_days ?? 365)
  // 同步 form.cold_data_export_path 的阶段状态，使后续读取反映本次处理结果
  form.cold_data_export_path = settings.cold_data_export_path || ''
}

/** 处理 load 相关的页面状态与交互。 */
async function load() {
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin && !selectedEnterpriseId.value) return
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 applySettings 完成 StorageSettingsPanel 此阶段的边界操作
    applySettings(await management.getStorageSettings(selectedEnterpriseId.value))
    // 通过 loadStatus 完成 StorageSettingsPanel 此阶段的边界操作
    await loadStatus()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = getErrorMessage(error, '存储策略加载失败')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** 处理 loadStatus 相关的页面状态与交互。 */
async function loadStatus() {
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin && !selectedEnterpriseId.value) return
  // 同步 statusLoading.value 的阶段状态，使后续读取反映本次处理结果
  statusLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 同步 archiveStatus.value 的阶段状态，使后续读取反映本次处理结果
    archiveStatus.value = await management.getArchiveStatus(selectedEnterpriseId.value)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 statusLoading.value 的阶段状态，使后续读取反映本次处理结果
    statusLoading.value = false
  }
}

/** 处理 save 相关的页面状态与交互。 */
async function save() {
  // 在热/温关系比较前拒绝非法原文，避免字符串比较或清空值绕过数值约束。
  if (!validateNumericFields([
    { value: form.usage_log_retention_days, min: 7, max: 1095, required: true },
    { value: form.audit_log_hot_retention_days, min: 7, max: 1095, required: true },
    { value: form.audit_log_warm_retention_days, min: 8, max: 3650, required: true },
  ], t, ElMessage.warning)) return
  // 温数据必须长于热数据，否则归档水位无意义
  if (form.usage_log_warm_retention_days <= form.usage_log_retention_days) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning('用量日志温数据天数必须大于热数据天数')
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (form.audit_log_warm_retention_days <= form.audit_log_hot_retention_days) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning('审计日志温数据天数必须大于热数据天数')
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await management.updateStorageSettings(selectedEnterpriseId.value, { ...form })
    // 通过 applySettings 完成 StorageSettingsPanel 此阶段的边界操作
    applySettings(result)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success('存储策略已保存')
    // 通过 loadStatus 完成 StorageSettingsPanel 此阶段的边界操作
    await loadStatus()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
    saving.value = false
  }
}

/** 处理 runNow 相关的页面状态与交互。 */
async function runNow() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!form.archive_enabled) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning('请先启用并保存自动归档')
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 running.value 的阶段状态，使后续读取反映本次处理结果
  running.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await management.runArchiveNow(selectedEnterpriseId.value)
    // 根据当前状态选择对应的界面或交互分支。
    if (!result.enabled) {
      // 通过 ElMessage.warning 展示该操作的反馈信息
      ElMessage.warning('当前已保存的归档策略未启用，请先保存设置')
      // 结束当前分支并向调用方传递结果或错误。
      return
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const total = result.usage_warmed + result.usage_cooled + result.audit_warmed + result.audit_cooled
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(total ? `本批次已处理 ${total} 条记录` : '本批次没有到期记录')
    // 通过 loadStatus 完成 StorageSettingsPanel 此阶段的边界操作
    await loadStatus()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 running.value 的阶段状态，使后续读取反映本次处理结果
    running.value = false
  }
}

// 依赖选中企业：admin 切换后重新拉存储策略
watch(selectedEnterpriseId, () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (selectedEnterpriseId.value) load()
})

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(load)
// 通过 defineExpose 完成 StorageSettingsPanel 此阶段的边界操作
defineExpose({ refresh: load })
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.storage-settings {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-direction: column;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 18px;
}

/* 将下列呈现约束限定到 .enterprise-picker，避免影响其他区域 */

.enterprise-picker {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: space-between;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 24px;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 16px 18px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border: 1px solid var(--el-border-color-light);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: 8px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--el-fill-color-extra-light);
}

/* 将下列呈现约束限定到 .picker-label, .card-title，避免影响其他区域 */

.picker-label,
.card-title {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-text-color-primary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-weight: 600;
}

/* 将下列呈现约束限定到 .picker-help, .card-subtitle，避免影响其他区域 */

.picker-help,
.card-subtitle {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-text-color-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 12px;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  line-height: 1.5;
}

/* 将下列呈现约束限定到 .enterprise-select，避免影响其他区域 */

.enterprise-select {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: min(360px, 100%);
}

/* 将下列呈现约束限定到 .tier-flow，避免影响其他区域 */

.tier-flow {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: grid;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  grid-template-columns: minmax(140px, 1fr) auto minmax(140px, 1fr) auto minmax(140px, 1fr);
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 12px;
}

/* 将下列呈现约束限定到 .tier-card，避免影响其他区域 */

.tier-card {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-height: 92px;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-direction: column;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 3px;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 14px 18px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border: 1px solid var(--el-border-color-light);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: 8px;
}

/* 将下列呈现约束限定到 .tier-card.hot，避免影响其他区域 */

.tier-card.hot { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-color-danger-light-9); }
/* 将下列呈现约束限定到 .tier-card.warm，避免影响其他区域 */
.tier-card.warm { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-color-warning-light-9); }
/* 将下列呈现约束限定到 .tier-card.cold，避免影响其他区域 */
.tier-card.cold { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-color-primary-light-9); }
/* 将下列呈现约束限定到 .tier-card span:last-child，避免影响其他区域 */
.tier-card span:last-child { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .tier-name，避免影响其他区域 */
.tier-name { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-regular); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .tier-arrow，避免影响其他区域 */
.tier-arrow { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-placeholder); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 20px; }

/* 将下列呈现约束限定到 .settings-card，避免影响其他区域 */

.settings-card {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  max-width: 980px;
}

/* 将下列呈现约束限定到 .status-card，避免影响其他区域 */

.status-card {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  max-width: 980px;
}

/* 将下列呈现约束限定到 .card-header，避免影响其他区域 */

.card-header {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: space-between;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 16px;
}

/* 将下列呈现约束限定到 .header-actions，避免影响其他区域 */

.header-actions {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 10px;
}

/* 将下列呈现约束限定到 .status-grid，避免影响其他区域 */

.status-grid {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: grid;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  grid-template-columns: repeat(2, minmax(0, 1fr));
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 24px;
}

/* 将下列呈现约束限定到 .status-group，避免影响其他区域 */

.status-group {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: grid;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  grid-template-columns: minmax(90px, 1.2fr) repeat(3, minmax(72px, 1fr));
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 14px;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 14px 16px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border: 1px solid var(--el-border-color-lighter);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: 8px;
}

/* 将下列呈现约束限定到 .status-title，避免影响其他区域 */

.status-title {
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-weight: 600;
}

/* 将下列呈现约束限定到 .last-manifest，避免影响其他区域 */

.last-manifest {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 12px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-text-color-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 12px;
}

/* 将下列呈现约束限定到 .load-error，避免影响其他区域 */

.load-error {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 16px;
}

/* 将下列呈现约束限定到 .form-grid :deep(.number-input)，避免影响其他区域 */

.form-grid :deep(.number-input) {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
}

/* 将下列呈现约束限定到 .form-actions，避免影响其他区域 */

.form-actions {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: flex-end;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding-top: 4px;
}

/* 把下列样式限定在 @media 声明的作用范围内 */

@media (max-width: 760px) {
  /* 将下列呈现约束限定到 .enterprise-picker，避免影响其他区域 */
  .enterprise-picker {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    align-items: flex-start;
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    flex-direction: column;
  }

  /* 将下列呈现约束限定到 .tier-flow，避免影响其他区域 */

  .tier-flow {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    grid-template-columns: 1fr;
  }

  /* 将下列呈现约束限定到 .tier-arrow，避免影响其他区域 */

  .tier-arrow {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    justify-self: center;
    /* 固定此元素的定位或层叠关系，使其与所属容器协调 */
    transform: rotate(90deg);
  }

  /* 将下列呈现约束限定到 .status-grid, .status-group，避免影响其他区域 */

  .status-grid,
  .status-group {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    grid-template-columns: 1fr;
  }
}
</style>

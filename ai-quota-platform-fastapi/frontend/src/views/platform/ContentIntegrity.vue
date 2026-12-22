<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="content-integrity" shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>{{ t('contentSafety.integrity.title') }}</template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.integrity.help') }}</p>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="loading" :disabled="!enterpriseId" @click="verify">{{ t('contentSafety.integrity.verify') }}</el-button>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 errorMessage 时显示 --><el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" />
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界；在 result 时显示 --><el-descriptions v-if="result" :column="2" border>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.integrity.result')">{{ t(`contentSafety.integrity.statuses.${result.status}`) }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.integrity.checkpoint')">{{ t(`contentSafety.integrity.checkpoints.${result.checkpoint_status}`) }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.integrity.checked')">{{ result.checked }} / {{ result.head_sequence }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.integrity.through')">{{ result.checkpoint_through }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.integrity.legacy')">{{ result.legacy_unverified }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.integrity.error')">{{ result.first_error || '—' }}</el-descriptions-item>
    </el-descriptions>
  </el-card>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, watch } from 'vue'
// 复用 ../../api/contentSafety 的正式接口，避免在本模块复制其实现
import { contentSafety } from '../../api/contentSafety'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ enterpriseId: { type: [Number, String], default: null } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const result = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
let generation = 0
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.enterpriseId, () => { generation++; result.value = null; errorMessage.value = ''; loading.value = false })

/** Verify the selected enterprise without changing stored evidence. */
async function verify() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = ++generation
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 同步 result.value 的阶段状态，使后续读取反映本次处理结果
  result.value = null
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = await contentSafety.integrity({ enterprise_id: props.enterpriseId, max_events: 100000 })
    // 根据当前状态选择对应的界面或交互分支。
    if (current === generation) result.value = data
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (current === generation) errorMessage.value = error.message || t('contentSafety.integrity.unavailable')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据当前状态选择对应的界面或交互分支。
    if (current === generation) loading.value = false
  }
}
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.content-integrity { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 16px 0; }
/* 将下列呈现约束限定到 .content-integrity :deep(.el-descriptions), .content-integrity :deep(.el-alert)，避免影响其他区域 */
.content-integrity :deep(.el-descriptions), .content-integrity :deep(.el-alert) { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
</style>

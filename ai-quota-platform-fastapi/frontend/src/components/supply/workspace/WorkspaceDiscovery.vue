<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('workspace.discovery') }}</strong></template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('workspace.discoveryHelp') }}</p>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar">
      <!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 range --><el-radio-group v-model="range" :disabled="busy"><!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="source">{{ t('workspace.sourceOnly') }}</el-radio><!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="targets">{{ t('workspace.sourceAndTargets') }}</el-radio></el-radio-group>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled || !accountIds.length || !canDiscover" :loading="busy" @click="discover">{{ t('workspace.discoverModels') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 busy 时显示；处理 click 事件 --><el-button v-if="busy" @click="stop = true">{{ t('workspace.stopDiscovery') }}</el-button>
    </div>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !canDiscover 时显示 --><el-alert v-if="!canDiscover" type="info" :closable="false" :title="t('workspace.discoveryPermission')" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 results.length 时显示 --><el-table v-if="results.length" :data="results">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account" :label="t('workspace.account')" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.status')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.ok ? 'success' : row.pending ? 'info' : 'danger'">{{ row.ok ? t('workspace.discovered') : row.pending ? t('workspace.discoveryQueued') : t('workspace.outcomes.failed') }}</el-tag> {{ row.message }}</template></el-table-column>
    </el-table>
  </el-card>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onBeforeUnmount, ref } from 'vue'
// 复用 ../../../api/management 的正式接口，避免在本模块复制其实现
import { management } from '../../../api/management'
// 复用 ../../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../../api/supply'
// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 复用 ../../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../../stores/auth'
// 复用 ../../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../../utils/errors'
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ state: { type: Object, required: true }, form: { type: Object, required: true }, disabled: Boolean })
// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['discovered', 'busy'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n(), auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const busy = ref(false), stop = ref(false), range = ref('source'), results = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const local = computed(() => ['ollama', 'vllm_openai', 'localai_openai', 'openai_compatible_local'].includes(props.state.provider.provider_type))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canDiscover = computed(() => auth.hasCapability('supply:manage'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountIds = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const selected = range.value === 'source' ? [] : props.form.all_accounts ? props.state.accounts.map(row => row.id) : props.form.target_account_ids
  // 结束当前分支并向调用方传递结果或错误。
  return [...new Set([props.form.source_account_id, ...selected].filter(Boolean))]
})
/** Query each account using its own credentials; stop leaves completed discoveries available. */
async function discover() {
  // 根据 props、disabled、canDiscover、value 区分处理路径，只推进当前适用的逻辑
  if (props.disabled || !canDiscover.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const ids = [...accountIds.value], provider = props.state.provider
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true; emit('busy', true); stop.value = false; results.value = []
  // 统一处理异步操作失败和资源收尾。
  try {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const id of ids) {
      // 根据当前状态选择对应的界面或交互分支。
      if (stop.value) break
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const account = props.state.accounts.find(row => row.id === id)
      // 统一处理异步操作失败和资源收尾。
      try {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        let result = local.value
          ? await supply.syncLocalInferenceAccount(id, { enterprise_id: provider.enterprise_id }, globalThis.crypto.randomUUID())
          : await management.syncProviderModels({ enterprise_id: provider.enterprise_id, provider_id: provider.id, account_id: id })
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const deadline = Date.now() + 120000
        // 遍历当前集合，逐项更新页面状态或输出。
        while (local.value && ['queued', 'running'].includes(result.status) && !stop.value && Date.now() < deadline) {
          // 通过 Promise 完成 WorkspaceDiscovery 此阶段的边界操作
          await new Promise(resolve => setTimeout(resolve, 1500))
          // 根据当前状态选择对应的界面或交互分支。
          if (stop.value) break
          // 同步 result 的阶段状态，使后续读取反映本次处理结果
          result = await supply.localInferenceSync(result.id, { enterprise_id: provider.enterprise_id })
        }
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const pending = ['queued', 'running'].includes(result.status)
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const failed = local.value && result.status !== 'completed'
        // 经 results.value.push 累积本轮成员，让后续处理使用完整列表
        results.value.push({ account: account?.account_label || '', ok: !failed, pending, message: pending ? t('workspace.discoveryPending') : failed ? t('errors.' + result.error_code) : '' })
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch (error) { results.value.push({ account: account?.account_label || '', ok: false, message: errorMessage(error, t('workspace.requestFailed')) }) }
    }
    // 执行外部调用或状态同步，并保持失败反馈可见。
    emit('discovered')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { busy.value = false; emit('busy', false) }
}
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { stop.value = true })
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap}/* 将下列呈现约束限定到 p，避免影响其他区域 */p{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary)}
</style>

<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('workspace.readiness') }}</strong></template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('workspace.readinessHelp')" :description="t('workspace.readinessLimits')" :closable="false" type="info" />
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="context">
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 keyId --><LazyRemoteSelect v-model="keyId" :load-options="keyLookup" :placeholder="t('workspace.routeKey')" />
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 protocol --><el-select v-model="protocol"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="openai_chat" label="OpenAI Chat" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="openai_responses" label="OpenAI Responses" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="anthropic_messages" label="Anthropic Messages" /></el-select>
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 tier --><el-input v-model="tier" :placeholder="t('workspace.tier')" />
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 requestedModel --><el-input v-model="requestedModel" :placeholder="t('workspace.checkAlias')" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled || !form.source_account_id" :loading="busy" @click="check">{{ t('workspace.checkReadiness') }}</el-button>
    </div>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 result 时显示 --><el-table v-if="result" :data="result.checks">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="model_name" :label="t('workspace.remoteModel')" min-width="150" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('collections.identity')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ (row.collection_ids || []).join(', ') || '—' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('common.status')" min-width="260"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.configuration_ready ? 'success' : 'warning'">{{ t(row.configuration_ready ? 'workspace.ready' : 'workspace.notReady') }}</el-tag><!-- 用 div 组织此区域的内容层级与展示边界；按 reason in row.reasons 重复渲染 --><div v-for="reason in row.reasons" :key="reason">{{ reasonLabel(reason) }}</div></template></el-table-column>
    </el-table>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="links"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="router.push({ path: '/quota-eq-catalogs', query: { enterprise_id: state.provider.enterprise_id } })">{{ t('workspace.manageMetadata') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="router.push({ path: '/supply', query: { enterprise_id: state.provider.enterprise_id } })">{{ t('workspace.manageAccounts') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="router.push({ path: '/routing', query: { enterprise_id: state.provider.enterprise_id } })">{{ t('workspace.manageRouting') }}</el-button></div>
  </el-card>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 ../../../api/providerWorkspace 的正式接口，避免在本模块复制其实现
import { providerWorkspace } from '../../../api/providerWorkspace'
// 复用 ../../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../../api/lookups'
// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 复用 ../../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../../utils/errors'
// 复用 ../../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../LazyRemoteSelect.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ state: { type: Object, required: true }, form: { type: Object, required: true }, disabled: Boolean })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n(), router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyId = ref(null), protocol = ref('openai_chat'), tier = ref('default'), requestedModel = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const busy = ref(false), error = ref(''), result = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
let generation = 0
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyLookup = createLookupLoader('accessKeys', () => ({ enterprise_id: props.state.provider.enterprise_id }))
/** Translate operational reasons while retaining an actionable code if no locale exists. */
function reasonLabel(reason) { const key = 'workspace.reasons.' + reason; return t(key) !== key ? t(key) : t('errors.' + reason) }
/** Evaluate saved values only; form edits need preview and apply before they can be ready. */
async function check() {
  // 根据 props、disabled 区分处理路径，只推进当前适用的逻辑
  if (props.disabled) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = ++generation
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true; error.value = ''; result.value = null
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = await providerWorkspace.readiness(props.state.provider.id, {
      enterprise_id: props.state.provider.enterprise_id, account_id: props.form.source_account_id,
      access_key_id: keyId.value || null, protocol: protocol.value, service_tier: tier.value,
      model_names: props.form.models.filter(row => row.selected).map(row => row.model_name),
      requested_model: requestedModel.value || null
    })
    // 根据当前状态选择对应的界面或交互分支。
    if (current === generation) result.value = data
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (current === generation) error.value = errorMessage(failure, t('workspace.requestFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { if (current === generation) busy.value = false }
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.state.provider.id, props.state.provider.enterprise_id, props.form.source_account_id, props.state.state_digest, props.form.models.filter(row => row.selected).map(row => row.model_name).join('|'), keyId.value, protocol.value, tier.value, requestedModel.value], () => { generation++; result.value = null; busy.value = false })
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.context{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:18px 0}/* 将下列呈现约束限定到 .context>*，避免影响其他区域 */.context>*{/* 约束元素尺寸，使此区域遵守容器的空间分配 */max-width:240px;/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-width:170px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex:1}/* 将下列呈现约束限定到 .links，避免影响其他区域 */.links{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:14px}
</style>

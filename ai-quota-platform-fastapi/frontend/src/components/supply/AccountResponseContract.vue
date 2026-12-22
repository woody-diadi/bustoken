<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section v-loading="busy">
    <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ t('simplification.contract') }}</h4>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('simplification.contractHelp') }}</p>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 snapshot?.read_error 时显示 --><el-alert v-if="snapshot?.read_error" :title="t('simplification.contractReadError')" type="warning" :closable="false" />
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('simplification.effective') }}: {{ savedOverride || inherited }} · {{ t('simplification.inherit') }}: {{ inherited }}</p>
    <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 override --><el-select v-model="override" :disabled="busy || !snapshot || snapshot.read_error">
      <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="" :label="t('simplification.inherit')" />
      <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['openai', 'codex_oauth', 'opaque'] 重复渲染 --><el-option v-for="value in ['openai', 'codex_oauth', 'opaque']" :key="value" :value="value" />
    </el-select>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="busy" @click="load">{{ t('common.refresh') }}</el-button>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="busy || !snapshot || snapshot.read_error || override === savedOverride" @click="save">{{ t('common.save') }}</el-button>
  </section>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onBeforeUnmount, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../api/rates 的正式接口，避免在本模块复制其实现
import { rates } from '../../api/rates'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ enterpriseId: Number, accountId: Number, baseUrl: String })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；将 snapshot 纳入响应式状态，使界面跟随其变化更新；将 override 纳入响应式状态，使界面跟随其变化更新；将 busy 纳入响应式状态，使界面跟随其变化…
const { t } = useI18n(), snapshot = ref(null), override = ref(''), busy = ref(false), error = ref('')
// 从响应式依赖派生 savedOverride，避免维护另一份可漂移状态
const savedOverride = computed(() => snapshot.value?.response_contracts?.[String(props.accountId)] || '')
// 从响应式依赖派生 inherited，避免维护另一份可漂移状态
const inherited = computed(() => {
  // 根据 props、baseUrl 区分处理路径，只推进当前适用的逻辑
  if (!props.baseUrl) return t('simplification.inherit')
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const url = new URL(props.baseUrl); return url.protocol === 'https:' && url.hostname === 'api.openai.com' && (!url.port || url.port === '443') ? 'openai' : 'opaque' } catch { return 'opaque' }
})
// 保存 epoch 的阶段状态，供 AccountResponseContract 后续判断与输出使用
let epoch = 0
// 定义异步函数 run，接收 action
async function run(action) {
  // 根据 busy、value、props、enterpriseId、accountId 区分处理路径，只推进当前适用的逻辑
  if (busy.value || !props.enterpriseId || !props.accountId) return
  // 保存 current 的阶段状态，供 AccountResponseContract 后续判断与输出使用
  const current = epoch; busy.value = true; error.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { await action(current) } catch (failure) { if (current === epoch) error.value = errorMessage(failure, t('payg.failed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { if (current === epoch) busy.value = false }
}
// 定义函数 fill，接收 value
function fill(value) { snapshot.value = value; override.value = savedOverride.value }
// 定义异步函数 load，接收 无显式参数
async function load() { await run(async current => { const value = await rates.serviceTierPolicy(props.enterpriseId); if (current === epoch) fill(value) }) }
// 定义异步函数 save，接收 无显式参数
async function save() {
  // 通过 run 完成 AccountResponseContract 此阶段的边界操作
  await run(async current => {
    // 根据 snapshot、value、read_error 区分处理路径，只推进当前适用的逻辑
    if (!snapshot.value || snapshot.value.read_error) return
    // 固定 contracts 的成员与顺序，使后续处理有明确输入范围
    const contracts = { ...snapshot.value.response_contracts }
    // 根据 override、value 区分处理路径，只推进当前适用的逻辑
    if (override.value) contracts[String(props.accountId)] = override.value
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else delete contracts[String(props.accountId)]
    // The enterprise revision is a compare-and-swap boundary. Keep every rule
    // and other account byte-for-byte; a concurrent policy edit must conflict.
    const value = await rates.saveServiceTierPolicy(props.enterpriseId, { expected_version: snapshot.value.version, rules: snapshot.value.rules, response_contracts: contracts })
    // 根据 current、epoch 区分处理路径，只推进当前适用的逻辑
    if (current !== epoch) return
    // 通过 fill 完成 AccountResponseContract 此阶段的边界操作
    fill(value); ElMessage.success(t('simplification.contractSaved'))
  })
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.enterpriseId, props.accountId], () => { epoch++; busy.value = false; snapshot.value = null; override.value = ''; load() }, { immediate: true })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { epoch++ })
</script>
<style scoped>
/* 将下列呈现约束限定到 .el-select，避免影响其他区域 */.el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:280px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-right:12px}/* 将下列呈现约束限定到 section，避免影响其他区域 */section{/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:0 4px 16px}
</style>

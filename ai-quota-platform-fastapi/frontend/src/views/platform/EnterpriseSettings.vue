<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界 --><PageContainer :title="t('enterpriseSettings.title')" :subtitle="t('overdraft.description')" :busy="loading">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 auth.isAdmin 时显示；绑定 enterpriseId --><LazyRemoteSelect v-if="auth.isAdmin" v-model="enterpriseId" :load-options="enterpriseLookup" :clearable="false" :placeholder="t('common.selectEnterpriseFirst')" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="loading || saving || !enterpriseId" @click="load">{{ t('common.refresh') }}</el-button>
    </template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !enterpriseId 时显示 --><el-alert v-if="!enterpriseId" type="info" :title="t('common.selectEnterpriseFirst')" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" type="error" :title="error" :closable="false" show-icon />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 snapshot 时显示 --><template v-if="snapshot">
      <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>{{ t('overdraft.title') }} · v{{ snapshot.version }}</template>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('overdraft.formula')" type="info" :closable="false" />
        <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="loading || saving" class="settings-form">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('overdraft.enabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.enabled --><el-switch v-model="form.enabled" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('overdraft.ratio')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.percent --><el-input-number v-model="form.percent" :min="0" :precision="6" /> %</el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('overdraft.max')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.max_quota_eq --><el-input v-model="form.max_quota_eq"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #append>QUOTA-EQ</template></el-input></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('overdraft.warningRatio')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.warningPercent --><el-input-number v-model="form.warningPercent" :min="0.000001" :max="100" :precision="6" /> %</el-form-item>
        </el-form>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('overdraft.saveHelp') }}</p>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" :disabled="loading" @click="save">{{ t('common.save') }}</el-button>
      </el-card>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accounts.some(row => row.warning) 时显示 --><el-alert v-if="accounts.some(row => row.warning)" :title="t('overdraft.warning')" type="warning" show-icon :closable="false" />
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('overdraft.accounts') }}</h3>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('overdraft.balanceHelp') }}</p>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="accounts" row-key="id" stripe>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('overdraft.account')" min-width="180" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；按 field in balanceFields 重复渲染 --><el-table-column v-for="field in balanceFields" :key="field" :label="t(`overdraft.fields.${field}`)" min-width="150">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ field === 'limit_quota_eq' ? row.overdraft.limit_quota_eq : row[field] }}</template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('overdraft.state')" min-width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.warning ? 'warning' : 'success'">{{ t(row.warning ? 'overdraft.warningState' : 'overdraft.normalState') }}</el-tag></template></el-table-column>
      </el-table>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 nextAfterId 时显示；处理 click 事件 --><el-button v-if="nextAfterId" :disabled="loading" @click="more">{{ t('overdraft.more') }}</el-button>
    </template>
  </PageContainer>
</template>

<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { onBeforeUnmount, ref, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup } from '../../api/lookups'
// 复用 ../../api/overdraft 的正式接口，避免在本模块复制其实现
import { overdraft } from '../../api/overdraft'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'

// 经 useAuthStore 准备 auth，供后续状态判断或输出复用；经 useI18n 准备 { t }，供后续状态判断或输出复用；经 useRoute 准备 route，供后续状态判断或输出复用
const auth = useAuthStore(), { t } = useI18n(), route = useRoute()
// 经 useEnterpriseScope 准备 { enterpriseId, enterpriseQuery }，供后续状态判断或输出复用
const { enterpriseId, enterpriseQuery } = useEnterpriseScope(auth, t, { initialEnterpriseId: auth.isAdmin ? Number(route.query.enterprise_id) || null : auth.enterpriseId })
// 将 snapshot 纳入响应式状态，使界面跟随其变化更新；将 form 纳入响应式状态，使界面跟随其变化更新；将 accounts 纳入响应式状态，使界面跟随其变化更新；将 nextAfterId 纳入响应式状态，使界面跟随其变…
const snapshot = ref(null), form = ref({}), accounts = ref([]), nextAfterId = ref(null)
// 将 loading 纳入响应式状态，使界面跟随其变化更新；将 saving 纳入响应式状态，使界面跟随其变化更新；将 error 纳入响应式状态，使界面跟随其变化更新
const loading = ref(false), saving = ref(false), error = ref('')
// 固定 balanceFields 的成员与顺序，使后续处理有明确输入范围
const balanceFields = ['balance_quota_eq', 'reserved_quota_eq', 'pending_settlement_quota_eq', 'actual_overdraft_quota_eq', 'limit_quota_eq', 'effective_available_quota_eq']
// 保存 generation 的阶段状态，供 EnterpriseSettings 后续判断与输出使用
let generation = 0
// 定义函数 fill，接收 value
function fill(value) {
  // 同步 snapshot.value 的阶段状态，使后续读取反映本次处理结果
  snapshot.value = value
  // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
  form.value = { ...value.settings, percent: Number(value.settings.ratio) * 100, warningPercent: Number(value.settings.warning_ratio) * 100 }
}
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 根据 enterpriseId、value、saving 区分处理路径，只推进当前适用的逻辑
  if (!enterpriseId.value || saving.value) return
  // 保存 current 的阶段状态，供 EnterpriseSettings 后续判断与输出使用
  const current = ++generation
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true; error.value = ''; snapshot.value = null; accounts.value = []; nextAfterId.value = null
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 Promise.all 准备 [policy, balances]，供后续状态判断或输出复用
    const [policy, balances] = await Promise.all([overdraft.get(enterpriseQuery.value), overdraft.accounts(enterpriseQuery.value)])
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current !== generation) return
    // 通过 fill 完成 EnterpriseSettings 此阶段的边界操作
    fill(policy); accounts.value = balances.items; nextAfterId.value = balances.next_after_id
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (current === generation) error.value = errorMessage(failure, t('overdraft.loadFailed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { if (current === generation) loading.value = false }
}
// 定义异步函数 more，接收 无显式参数
async function more() {
  // 保存 current 的阶段状态，供 EnterpriseSettings 后续判断与输出使用
  const current = generation
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 overdraft.accounts 准备 balances，供后续状态判断或输出复用
    const balances = await overdraft.accounts({ ...enterpriseQuery.value, after_id: nextAfterId.value })
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current !== generation) return
    // 经 accounts.value.push 累积本轮成员，让后续处理使用完整列表
    accounts.value.push(...balances.items); nextAfterId.value = balances.next_after_id
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (current === generation) error.value = errorMessage(failure, t('overdraft.loadFailed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { if (current === generation) loading.value = false }
}
// 定义异步函数 save，接收 无显式参数
async function save() {
  // 根据 snapshot、value、saving、loading 区分处理路径，只推进当前适用的逻辑
  if (!snapshot.value || saving.value || loading.value) return
  // 保存 value 的阶段状态，供 EnterpriseSettings 后续判断与输出使用
  const value = form.value
  // 根据 Number、isFinite、value、percent、enabled 区分处理路径，只推进当前适用的逻辑
  if (!Number.isFinite(value.percent) || value.percent < 0 || (value.enabled && value.percent === 0) || !Number.isFinite(value.warningPercent) || value.warningPercent <= 0 || value.warningPercent > 100 || !/^\d+(\.\d{1,8})?$/.test(value.max_quota_eq) || Number(value.max_quota_eq) <= 0) { error.value = t('overdraft.invalid'); return }
  // 保存 current 的阶段状态，供 EnterpriseSettings 后续判断与输出使用
  const current = generation
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true; error.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 overdraft.save 准备 policy，供后续状态判断或输出复用
    const policy = await overdraft.save({ expected_version: snapshot.value.version, settings: { enabled: value.enabled, ratio: (value.percent / 100).toFixed(8), max_quota_eq: value.max_quota_eq, warning_ratio: (value.warningPercent / 100).toFixed(8) } }, enterpriseQuery.value)
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current !== generation) return
    // 通过 fill 完成 EnterpriseSettings 此阶段的边界操作
    fill(policy); ElMessage.success(t('overdraft.saved'))
    // 经 overdraft.accounts 准备 balances，供后续状态判断或输出复用
    const balances = await overdraft.accounts(enterpriseQuery.value)
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current === generation) { accounts.value = balances.items; nextAfterId.value = balances.next_after_id }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) { if (current === generation) error.value = failure?.response?.status === 409 ? t('overdraft.conflict') : errorMessage(failure, t('overdraft.saveFailed')) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { if (current === generation) saving.value = false }
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(enterpriseId, () => { generation++; loading.value = false; saving.value = false; snapshot.value = null; accounts.value = []; error.value = ''; load() }, { immediate: true })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { generation++ })
</script>

<style scoped>
/* 将下列呈现约束限定到 .settings-form，避免影响其他区域 */
.settings-form { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
/* 将下列呈现约束限定到 .el-alert，避免影响其他区域 */
.el-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 16px 0; }
/* 将下列呈现约束限定到 p，避免影响其他区域 */
p { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 700px) { /* 将下列呈现约束限定到 .settings-form，避免影响其他区域 */ .settings-form { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } }
</style>

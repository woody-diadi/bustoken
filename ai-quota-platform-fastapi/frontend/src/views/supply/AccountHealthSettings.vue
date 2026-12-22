<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界 --><PageContainer :title="t('accountHealth.title')" :subtitle="t('accountHealth.description')" :busy="loading">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #before>
      <!-- 用 BreadcrumbBar 组织此区域的内容层级与展示边界 --><BreadcrumbBar :items="[{ label: t('menu.groups.supply') }, { label: t('supply.tabs.accounts'), to: backTarget }, { label: t('accountHealth.title') }]" />
    </template>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="router.push(backTarget)">{{ t('accountHealth.back') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="loading || saving" @click="load">{{ t('common.refresh') }}</el-button>
    </template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !enterpriseId 时显示 --><el-alert v-if="!enterpriseId" type="info" :title="t('common.selectEnterpriseFirst')" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" type="error" :title="error" :closable="false" show-icon />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 snapshot && form 时显示 --><template v-if="snapshot && form">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !canEdit 时显示 --><el-alert v-if="!canEdit" type="info" :title="t('supply.fe03.readOnlyTitle')" :closable="false" show-icon />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !snapshot.configured 时显示 --><el-alert v-else-if="!snapshot.configured" type="info" :title="t('accountHealth.notConfigured')" :closable="false" show-icon />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="!canEdit || loading || saving" class="health-form">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('accountHealth.enabled')">
            <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.enabled --><el-switch v-model="form.enabled" :aria-label="t('accountHealth.enabled')" />
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="health-hint">{{ t('accountHealth.enabledHelp') }}</span>
          </el-form-item>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="health-grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 field in basicFields 重复渲染 --><el-form-item v-for="field in basicFields" :key="field.key" :label="t(`accountHealth.fields.${field.key}`)">
              <!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form[field.key] --><el-input-number v-model="form[field.key]" :min="field.min" :max="field.max" :precision="0" controls-position="right" :aria-label="t(`accountHealth.fields.${field.key}`)" :data-field="field.key" />
              <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="health-hint">{{ t(`accountHealth.help.${field.key}`) }}</p>
            </el-form-item>
          </div>
        </el-card>
        <!-- 用 el-collapse 组织此区域的内容层级与展示边界 --><el-collapse>
          <!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="t('accountHealth.advanced')" name="advanced">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="health-grid">
              <!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 field in advancedFields 重复渲染 --><el-form-item v-for="field in advancedFields" :key="field.key" :label="t(`accountHealth.fields.${field.key}`)">
                <!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form[field.key] --><el-input-number v-model="form[field.key]" :min="field.min" :max="field.max" :precision="0" controls-position="right" :aria-label="t(`accountHealth.fields.${field.key}`)" :data-field="field.key" />
                <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="health-hint">{{ t(`accountHealth.help.${field.key}`) }}</p>
              </el-form-item>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-form>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="health-hint">{{ t('accountHealth.saveHelp') }}</p>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canEdit 时显示；处理 click 事件 --><el-button v-if="canEdit" type="primary" :loading="saving" :disabled="loading || !dirty" @click="save">{{ t('common.save') }}</el-button>
    </template>
  </PageContainer>
</template>

<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, onBeforeUnmount, ref, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/BreadcrumbBar.vue 的正式接口，避免在本模块复制其实现
import BreadcrumbBar from '../../components/common/BreadcrumbBar.vue'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'

// 经 useI18n 准备 { t }，供后续状态判断或输出复用；经 useAuthStore 准备 auth，供后续状态判断或输出复用；经 useRoute 准备 route，供后续状态判断或输出复用；经 useRouter 准备…
const { t } = useI18n(), auth = useAuthStore(), route = useRoute(), router = useRouter()
// 从响应式依赖派生 enterpriseId，避免维护另一份可漂移状态
const enterpriseId = computed(() => auth.isAdmin ? Number(route.query.enterprise_id) || null : auth.enterpriseId)
// 从响应式依赖派生 params，避免维护另一份可漂移状态
const params = computed(() => auth.isAdmin ? { enterprise_id: enterpriseId.value } : {})
// 从响应式依赖派生 backTarget，避免维护另一份可漂移状态
const backTarget = computed(() => ({ name: 'SupplyManagement', query: auth.isAdmin && enterpriseId.value ? { enterprise_id: enterpriseId.value } : {} }))
// 从响应式依赖派生 canEdit，避免维护另一份可漂移状态
const canEdit = computed(() => auth.hasCapability('supply:manage'))
// 将 snapshot 纳入响应式状态，使界面跟随其变化更新；将 form 纳入响应式状态，使界面跟随其变化更新；将 loading 纳入响应式状态，使界面跟随其变化更新；将 saving 纳入响应式状态，使界面跟随其变化更新；将 …
const snapshot = ref(null), form = ref(null), loading = ref(false), saving = ref(false), error = ref('')
// 从响应式依赖派生 dirty，避免维护另一份可漂移状态
const dirty = computed(() => snapshot.value && (!snapshot.value.configured || JSON.stringify(form.value) !== JSON.stringify(snapshot.value.settings)))
// 固定 basicFields 的成员与顺序，使后续处理有明确输入范围
const basicFields = [
  { key: 'failure_threshold', min: 1, max: 100 },
  { key: 'failure_window_seconds', min: 1, max: 86400 },
  { key: 'cooldown_seconds', min: 1, max: 86400 },
  { key: 'rate_limit_seconds', min: 1, max: 86400 },
  { key: 'auth_cooldown_seconds', min: 1, max: 86400 },
  { key: 'max_cooldown_seconds', min: 1, max: 604800 },
]
// 固定 advancedFields 的成员与顺序，使后续处理有明确输入范围
const advancedFields = [
  { key: 'probe_lease_seconds', min: 1, max: 3600 },
  { key: 'redis_timeout_ms', min: 10, max: 5000 },
  { key: 'state_retention_seconds', min: 1, max: 2592000 },
]
// 保存 generation 的阶段状态，供 AccountHealthSettings 后续判断与输出使用
let generation = 0
// 定义函数 fill，接收 value
function fill(value) { snapshot.value = value; form.value = { ...value.settings } }
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 根据 enterpriseId、value、saving 区分处理路径，只推进当前适用的逻辑
  if (!enterpriseId.value || saving.value) return
  // 保存 current 的阶段状态，供 AccountHealthSettings 后续判断与输出使用
  const current = ++generation
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true; error.value = ''; snapshot.value = null; form.value = null
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 supply.accountHealthPolicy 准备 value，供后续状态判断或输出复用
    const value = await supply.accountHealthPolicy(params.value)
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current === generation) fill(value)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) {
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current === generation) error.value = errorMessage(failure, t('accountHealth.loadFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { if (current === generation) loading.value = false }
}
// 定义异步函数 save，接收 无显式参数
async function save() {
  // 根据 canEdit、value、snapshot、loading、saving 区分处理路径，只推进当前适用的逻辑
  if (!canEdit.value || !snapshot.value || loading.value || saving.value) return
  // 保存 values 的阶段状态，供 AccountHealthSettings 后续判断与输出使用
  const values = form.value
  // 根据 basicFields、advancedFields、some、field、Number 区分处理路径，只推进当前适用的逻辑
  if ([...basicFields, ...advancedFields].some(field => !Number.isInteger(values[field.key]) || values[field.key] < field.min || values[field.key] > field.max)) {
    // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
    error.value = t('accountHealth.invalidNumbers'); return
  }
  // 根据 Math、max、values、cooldown_seconds、rate_limit_seconds 区分处理路径，只推进当前适用的逻辑
  if (Math.max(values.cooldown_seconds, values.rate_limit_seconds, values.auth_cooldown_seconds) > values.max_cooldown_seconds || values.state_retention_seconds < Math.max(values.max_cooldown_seconds, values.failure_window_seconds, values.probe_lease_seconds) || values.redis_timeout_ms >= values.probe_lease_seconds * 1000 / 3) {
    // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
    error.value = t('accountHealth.invalidDurations'); return
  }
  // 保存 current 的阶段状态，供 AccountHealthSettings 后续判断与输出使用
  const current = generation
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true; error.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 supply.saveAccountHealthPolicy 准备 value，供后续状态判断或输出复用
    const value = await supply.saveAccountHealthPolicy({ expected_version: snapshot.value.version, settings: { ...values } }, params.value)
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current !== generation) return
    // 通过 fill 完成 AccountHealthSettings 此阶段的边界操作
    fill(value); ElMessage.success(t('accountHealth.saved'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (failure) {
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current === generation) error.value = failure?.response?.status === 409 ? t('accountHealth.conflict') : errorMessage(failure, t('accountHealth.saveFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { if (current === generation) saving.value = false }
}
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(enterpriseId, () => { generation++; snapshot.value = null; form.value = null; loading.value = false; saving.value = false; error.value = ''; load() }, { immediate: true })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => { generation++ })
</script>

<style scoped>
/* 将下列呈现约束限定到 .health-form，避免影响其他区域 */
.health-form { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 20px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
/* 将下列呈现约束限定到 .health-grid，避免影响其他区域 */
.health-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px 32px; }
/* 将下列呈现约束限定到 .health-grid .el-input-number，避免影响其他区域 */
.health-grid .el-input-number { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 260px; }
/* 将下列呈现约束限定到 .health-hint，避免影响其他区域 */
.health-hint { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; }
/* 将下列呈现约束限定到 span.health-hint，避免影响其他区域 */
span.health-hint { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 12px; }
/* 将下列呈现约束限定到 p.health-hint，避免影响其他区域 */
p.health-hint { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 0; }
/* 将下列呈现约束限定到 .el-alert + .el-alert，避免影响其他区域 */
.el-alert + .el-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 12px; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 700px) { /* 将下列呈现约束限定到 .health-grid，避免影响其他区域 */ .health-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } }
</style>

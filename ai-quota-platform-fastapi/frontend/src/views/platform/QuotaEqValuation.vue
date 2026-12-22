<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    :title="v('title')"
    :subtitle="v('subtitle')"
    :initial-loading="initialLoading"
    :busy="loading"
    :error-message="errorMessage"
    @retry="loadSettings"
  >
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :aria-label="t('common.refresh')" @click="loadSettings" /></template>

    <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="policy-band">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
        <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2>{{ v('policy') }}</h2>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ settings.policy ? `${settings.policy.quota_eq_currency} · QUOTA-EQ` : v('policyUnset') }}</p>
        <!-- 用 p 组织此区域的内容层级与展示边界；在 settings.policy?.locked_at 时显示 --><p v-if="settings.policy?.locked_at" class="muted">{{ v('policyLocked') }} · {{ settings.policy.locked_reason || '-' }}</p>
      </div>
      <!-- 集中管理此组输入的校验与提交边界；处理 submit 事件 --><el-form inline class="policy-form" @submit.prevent>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="v('policy')"><!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 policyCurrency --><el-segmented v-model="policyCurrency" :options="currencyOptions" :disabled="Boolean(settings.policy?.locked_at)" /></el-form-item>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" :disabled="Boolean(settings.policy?.locked_at)" @click="savePolicy">{{ v('savePolicy') }}</el-button>
      </el-form>
    </section>

    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" show-icon :title="v('sameCurrency')" class="scope-alert" />
    <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
      <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ v('rates') }}</span>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="Plus" :disabled="!settings.policy" @click="openRateDialog">{{ v('newRate') }}</el-button>
    </TableToolbar>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="settings.rates" row-key="id" stripe>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="v('version')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">v{{ row.version_no }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="source_currency" :label="v('sourceCurrency')" width="130" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quota_eq_currency" :label="v('targetCurrency')" width="140" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="rate" :label="v('rate')" min-width="140" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="v('effectiveFrom')" min-width="190"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.effective_from" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="v('effectiveTo')" min-width="190"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界；在 row.effective_to 时显示 --><DateTimeText v-if="row.effective_to" :value="row.effective_to" /><!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>-</span></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="source_reference" :label="v('sourceReference')" min-width="200"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.source_reference || '-' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="v('status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.status === 'published' ? 'success' : 'info'">{{ row.status }}</el-tag></template></el-table-column>
    </el-table>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 rateDialog --><el-dialog v-model="rateDialog" :title="v('newRate')" width="560px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="v('sourceCurrency')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 rateForm.source_currency --><el-select v-model="rateForm.source_currency"><!-- 向所属选择控件声明一个可选值及其展示内容；按 currency in sourceCurrencies 重复渲染 --><el-option v-for="currency in sourceCurrencies" :key="currency" :value="currency" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="v('rate')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 rateForm.rate --><el-input v-model="rateForm.rate" inputmode="decimal" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="v('effectiveFrom')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 rateForm.effective_from --><el-date-picker v-model="rateForm.effective_from" type="datetime" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="v('sourceReference')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 rateForm.source_reference --><el-input v-model="rateForm.source_reference" maxlength="512" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="rateDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="publishRate">{{ v('newRate') }}</el-button></template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Plus, Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { normalizeDecimalInput, toUtcIsoString } from '../../api/client'
// 复用 ../../api/rates 的正式接口，避免在本模块复制其实现
import { rates } from '../../api/rates'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
/** 处理 v 相关的页面状态与交互。 */
const v = key => t(`valuationSettings.${key}`)
// 初始化或更新当前状态，供后续渲染和交互使用。
const initialLoading = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const settings = reactive({ policy: null, rates: [] })
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyCurrency = ref('CNY')
// 初始化或更新当前状态，供后续渲染和交互使用。
const currencyOptions = [{ label: 'CNY', value: 'CNY' }, { label: 'USD', value: 'USD' }]
// 初始化或更新当前状态，供后续渲染和交互使用。
const sourceCurrencies = computed(() => ['CNY', 'USD'].filter(value => value !== settings.policy?.quota_eq_currency))

/** 处理 loadSettings 相关的页面状态与交互。 */
async function loadSettings() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true; errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await rates.quotaEqValuation()
    // 同步 settings.policy 的阶段状态，使后续读取反映本次处理结果
    settings.policy = result.policy || null; settings.rates = result.rates || []
    // 同步 policyCurrency.value 的阶段状态，使后续读取反映本次处理结果
    policyCurrency.value = settings.policy?.quota_eq_currency || 'CNY'
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { errorMessage.value = getErrorMessage(error, v('loadFailed')) }
  // 统一处理异步操作失败和资源收尾。
  finally { loading.value = false; initialLoading.value = false }
}
/** 处理 savePolicy 相关的页面状态与交互。 */
async function savePolicy() {
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try { await rates.updateQuotaEqValuationPolicy({ quota_eq_currency: policyCurrency.value }); await loadSettings(); ElMessage.success(v('saved')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, v('saveFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { saving.value = false }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const rateDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const rateForm = reactive({ source_currency: 'USD', rate: '', effective_from: null, source_reference: '' })
/** 处理 openRateDialog 相关的页面状态与交互。 */
function openRateDialog() {
  // 通过 Object.assign 完成 QuotaEqValuation 此阶段的边界操作
  Object.assign(rateForm, { source_currency: sourceCurrencies.value[0], rate: '', effective_from: new Date(), source_reference: '' })
  // 同步 rateDialog.value 的阶段状态，使后续读取反映本次处理结果
  rateDialog.value = true
}
/** 处理 publishRate 相关的页面状态与交互。 */
async function publishRate() {
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 rates.publishQuotaEqConversionRate 完成 QuotaEqValuation 此阶段的边界操作
    await rates.publishQuotaEqConversionRate({
      source_currency: rateForm.source_currency,
      rate: normalizeDecimalInput(rateForm.rate, 'rate'),
      effective_from: toUtcIsoString(rateForm.effective_from),
      source_reference: rateForm.source_reference || null
    })
    // 同步 rateDialog.value 的阶段状态，使后续读取反映本次处理结果
    rateDialog.value = false; await loadSettings(); ElMessage.success(v('published'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, v('saveFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { saving.value = false }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadSettings)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.policy-band{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:space-between;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:24px;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:18px 0;/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border-bottom:1px solid var(--app-border-color);/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .policy-band h2，避免影响其他区域 */.policy-band h2{/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:16px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0 0 6px}/* 将下列呈现约束限定到 .policy-band p，避免影响其他区域 */.policy-band p{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0}/* 将下列呈现约束限定到 .muted，避免影响其他区域 */.muted{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--app-text-secondary);/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:13px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:6px!important}/* 将下列呈现约束限定到 .policy-form，避免影响其他区域 */.policy-form{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:flex-end}/* 将下列呈现约束限定到 .scope-alert，避免影响其他区域 */.scope-alert{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 把下列样式限定在 @media 声明的作用范围内 */@media(max-width:760px){/* 将下列呈现约束限定到 .policy-band，避免影响其他区域 */.policy-band{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:flex-start;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column}/* 将下列呈现约束限定到 .policy-form，避免影响其他区域 */.policy-form{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:stretch;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column;/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}}
</style>

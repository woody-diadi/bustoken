<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section v-loading="loading" class="review-usage">
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.reviewUsage.note') }}</p>
    <!-- 集中管理此组输入的校验与提交边界；处理 submit 事件 --><el-form inline @submit.prevent="search">
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.reviewUsage.purpose')">
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.purpose --><el-select v-model="filters.purpose" clearable class="review-usage__purpose">
          <!-- 向所属选择控件声明一个可选值及其展示内容；按 purpose in purposes 重复渲染 --><el-option v-for="purpose in purposes" :key="purpose" :value="purpose" :label="t(`contentSafety.reviewUsage.${purpose}`)" />
        </el-select>
      </el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.reviewUsage.account')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 filters.provider_account_id --><NumericInput v-model="filters.provider_account_id" :min="1" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.reviewUsage.model')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 filters.provider_model_id --><NumericInput v-model="filters.provider_model_id" :min="1" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.reviewUsage.time')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 range --><el-date-picker v-model="range" type="datetimerange" /></el-form-item>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button native-type="submit">{{ t('common.search') }}</el-button></el-form-item>
    </el-form>
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions border :column="3">
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界；按 key in summaryKeys 重复渲染 --><el-descriptions-item v-for="key in summaryKeys" :key="key" :label="t(`contentSafety.reviewUsage.${key}`)">
        {{ result.summary?.[key] ?? t('contentSafety.reviewUsage.unknown') }}
      </el-descriptions-item>
    </el-descriptions>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="result.items" class="review-usage__table">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="id" :label="t('contentSafety.reviewUsage.call')" min-width="170" show-overflow-tooltip />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.reviewUsage.purpose')" min-width="100"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ translatedValue(t, 'contentSafety.reviewUsage', row.purpose) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="context_id" :label="t('contentSafety.reviewUsage.context')" min-width="160" show-overflow-tooltip />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="provider_account_id" :label="t('contentSafety.reviewUsage.account')" width="100" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="remote_model" :label="t('contentSafety.reviewUsage.model')" min-width="130" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.reviewUsage.status')" min-width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ translatedValue(t, 'contentSafety.reviewUsage', row.status) }} / {{ row.decision || '—' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.reviewUsage.tokens')" min-width="100"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.input_tokens ?? '?' }} / {{ row.output_tokens ?? '?' }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.reviewUsage.quality')" min-width="100"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ translatedValue(t, 'contentSafety.reviewUsage', row.usage_quality) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="error_type" :label="t('contentSafety.reviewUsage.errorType')" min-width="140" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('contentSafety.reviewUsage.startedAt')" min-width="180" />
    </el-table>
    <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 page；绑定 perPage；处理 change 事件 --><AppPagination v-model:page="page" v-model:page-size="perPage" :total="result.total || 0" @change="load" />
  </section>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { createRequestLifecycle } from '../../utils/requestLifecycle.js'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../../utils/display'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 ../../api/contentSafety 的正式接口，避免在本模块复制其实现
import { contentSafety } from '../../api/contentSafety'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/NumericInput.vue 的正式接口，避免在本模块复制其实现
import NumericInput from '../../components/common/NumericInput.vue'
// 在序列化或数值转换前检查当前原文，避免错误字段沿用旧值。
import { validateNumericFields } from '../../utils/numericInput.js'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ enterpriseId: { type: [Number, String], default: null } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const purposes = ['runtime', 'preview', 'evaluation']
// 初始化或更新当前状态，供后续渲染和交互使用。
const summaryKeys = ['calls', 'known_input_tokens', 'known_output_tokens', 'incomplete_usage_calls', 'unfinished_calls', 'failed_calls']
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ purpose: '', provider_account_id: undefined, provider_model_id: undefined })
// 初始化或更新当前状态，供后续渲染和交互使用。
const range = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = ref(1)
// 初始化或更新当前状态，供后续渲染和交互使用。
const perPage = ref(20)
// 初始化或更新当前状态，供后续渲染和交互使用。
const result = ref({ items: [], summary: {} })
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const lifecycle = createRequestLifecycle()

/** Discard stale responses after tenant changes or component unmount. */
async function load() {
  // 同步 result.value 的阶段状态，使后续读取反映本次处理结果
  result.value = { items: [], summary: {} }
  // 根据当前状态选择对应的界面或交互分支。
  if (!props.enterpriseId) { lifecycle.reset(); loading.value = false; return }
  // 非法筛选停止请求并作废旧查询，企业切换期间也不能回显旧企业结果。
  if (!validateNumericFields([
    { value: filters.provider_account_id, min: 1 },
    { value: filters.provider_model_id, min: 1 },
  ], t, ElMessage.warning)) {
    // 通过 lifecycle.reset 完成 ContentSafetyReviewUsage 此阶段的边界操作
    lifecycle.reset()
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
    // 在此路径提前结束，避免继续执行后续不适用步骤
    return
  }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 通过 lifecycle.load 完成 ContentSafetyReviewUsage 此阶段的边界操作
  await lifecycle.load('list', () => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const params = { enterprise_id: Number(props.enterpriseId), page: page.value, per_page: perPage.value }
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const [key, value] of Object.entries(filters)) if (value) params[key] = value
    // 根据当前状态选择对应的界面或交互分支。
    if (range.value?.length === 2) {
      // 同步 params.start_at 的阶段状态，使后续读取反映本次处理结果
      params.start_at = range.value[0].toISOString()
      // 同步 params.end_at 的阶段状态，使后续读取反映本次处理结果
      params.end_at = range.value[1].toISOString()
    }
    // 结束当前分支并向调用方传递结果或错误。
    return contentSafety.reviewUsage(params)
  }, {
    onSuccess: response => { result.value = response },
    onFinally: () => { loading.value = false },
    rethrow: true
  })
}

/** Reset pagination when filters change. */
function search() { page.value = 1; load() }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.enterpriseId, search, { immediate: true })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => lifecycle.reset())
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.review-usage__purpose { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 150px; }
/* 将下列呈现约束限定到 .review-usage__table，避免影响其他区域 */
.review-usage__table { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
</style>

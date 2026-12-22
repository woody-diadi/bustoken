<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <div class="operation-reason-select">
    <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；处理 update:model-value 事件 --><el-select
      :model-value="modelValue"
      :loading="loading"
      :disabled="selectDisabled"
      :clearable="clearable && !required"
      :placeholder="placeholder"
      :no-data-text="t('operationReasons.emptyOptions')"
      filterable
      @update:model-value="selectValue"
    >
      <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in options 重复渲染 --><el-option v-for="item in options" :key="item.id" :label="item.name" :value="item.code">
        <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ item.name }}</span>
        <!-- 用 small 组织此区域的内容层级与展示边界 --><small class="reason-code">{{ item.code }}</small>
      </el-option>
    </el-select>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 blockedByScope 时显示 --><el-alert
      v-if="blockedByScope"
      :title="t('common.selectEnterpriseFirst')"
      type="warning"
      :closable="false"
      show-icon
    />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 errorMessage 时显示 --><el-alert v-else-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !loading && options.length === 0 时显示 --><el-alert
      v-else-if="!loading && options.length === 0"
      :title="t('operationReasons.emptyOptionsHelp')"
      type="warning"
      :closable="false"
      show-icon
    />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 selected?.description 时显示 --><el-alert v-else-if="selected?.description" :title="selected.description" type="info" :closable="false" />
  </div>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref, watch } from 'vue'
// 复用 ../../api/operationReasons 的正式接口，避免在本模块复制其实现
import { operationReasons } from '../../api/operationReasons'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  modelValue: { type: String, default: '' },
  scene: { type: String, required: true },
  enterpriseId: { type: [Number, String], default: null },
  disabled: { type: Boolean, default: false },
  clearable: { type: Boolean, default: false },
  required: { type: Boolean, default: true }
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['update:modelValue', 'change', 'loaded'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const options = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
let loadSequence = 0

// 初始化或更新当前状态，供后续渲染和交互使用。
const blockedByScope = computed(() => auth.isAdmin && !Number(props.enterpriseId))
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectDisabled = computed(() => props.disabled || blockedByScope.value)
// 初始化或更新当前状态，供后续渲染和交互使用。
const placeholder = computed(() => (
  blockedByScope.value ? t('common.selectEnterpriseFirst') : t('operationReasons.selectPlaceholder')
))
// 初始化或更新当前状态，供后续渲染和交互使用。
const selected = computed(() => options.value.find(item => item.code === props.modelValue) || null)

/** 处理 selectValue 相关的页面状态与交互。 */
function selectValue(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const option = options.value.find(item => item.code === value) || null
  // 执行外部调用或状态同步，并保持失败反馈可见。
  emit('update:modelValue', value || '')
  // 执行外部调用或状态同步，并保持失败反馈可见。
  emit('change', option)
}

/** 处理 applyOptions 相关的页面状态与交互。 */
function applyOptions(items) {
  // 同步 options.value 的阶段状态，使后续读取反映本次处理结果
  options.value = Array.isArray(items) ? items : []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = options.value.find(item => item.code === props.modelValue) || null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const defaultOption = options.value.find(item => item.is_default) || options.value[0] || null
  // 根据当前状态选择对应的界面或交互分支。
  if (current) {
    // 执行外部调用或状态同步，并保持失败反馈可见。
    emit('change', current)
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else if (defaultOption) {
    // 通过 selectValue 完成 OperationReasonSelect 此阶段的边界操作
    selectValue(defaultOption.code)
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 根据当前状态选择对应的界面或交互分支。
    if (props.modelValue) emit('update:modelValue', '')
    // 执行外部调用或状态同步，并保持失败反馈可见。
    emit('change', null)
  }
  // 执行外部调用或状态同步，并保持失败反馈可见。
  emit('loaded', options.value, defaultOption)
}

/** 处理 load 相关的页面状态与交互。 */
async function load() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const sequence = ++loadSequence
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 根据当前状态选择对应的界面或交互分支。
  if (blockedByScope.value || !props.scene) {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
    // 通过 applyOptions 完成 OperationReasonSelect 此阶段的边界操作
    applyOptions([])
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await operationReasons.options({
      scene: props.scene,
      ...(props.enterpriseId ? { enterprise_id: Number(props.enterpriseId) } : {})
    })
    // 根据当前状态选择对应的界面或交互分支。
    if (sequence === loadSequence) applyOptions(result)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 根据当前状态选择对应的界面或交互分支。
    if (sequence === loadSequence) {
      // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
      errorMessage.value = t('operationReasons.loadFailed')
      // 通过 applyOptions 完成 OperationReasonSelect 此阶段的边界操作
      applyOptions([])
    }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据当前状态选择对应的界面或交互分支。
    if (sequence === loadSequence) loading.value = false
  }
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.scene, props.enterpriseId], load, { immediate: true })
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.operation-reason-select { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .operation-reason-select :deep(.el-select)，避免影响其他区域 */
.operation-reason-select :deep(.el-select) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .reason-code，避免影响其他区域 */
.reason-code { /* 固定此区域的 float 呈现规则，保持组件样式契约一致 */ float: right; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); }
</style>

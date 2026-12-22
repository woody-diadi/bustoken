<template>
  <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；处理 update:model-value 事件；处理 change 事件；处理 visible-change 事件；处理 popup-scroll 事件 --><el-select
    :model-value="modelValue"
    :placeholder="resolvedPlaceholder"
    :clearable="clearable"
    :disabled="disabled"
    :multiple="multiple"
    :collapse-tags="multiple"
    :filterable="filterable"
    :remote="filterable"
    :reserve-keyword="filterable"
    :remote-method="handleRemoteMethod"
    :loading="loading"
    :class="$attrs.class"
    @update:model-value="emit('update:modelValue', $event)"
    @change="emit('change', $event)"
    @visible-change="handleVisibleChange"
    @popup-scroll="handlePopupScroll"
  >
    <!-- 向所属选择控件声明一个可选值及其展示内容；按 option in options 重复渲染 --><el-option
      v-for="option in options"
      :key="String(getValue(option))"
      :label="getLabel(option)"
      :value="getValue(option)"
      :disabled="option.disabled"
    />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <span class="lookup-empty">{{ loading ? resolvedLoadingText : resolvedEmptyText }}</span>
    </template>
  </el-select>
</template>

<script setup>
/**
 * 远程分页下拉：关键词防抖 220ms，滚动到底加载下一页。
 * requestId 丢弃过期响应，实现搜索单飞；selectedOptions 用于回填已选项。
 * 父组件传入 loadOptions（通常来自 api/lookups）。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  modelValue: { type: [String, Number, Array, Object], default: null },
  loadOptions: { type: Function, required: true },
  selectedOptions: { type: Array, default: () => [] },
  labelKey: { type: String, default: 'label' },
  valueKey: { type: String, default: 'value' },
  placeholder: { type: String, default: '' },
  clearable: { type: Boolean, default: true },
  disabled: { type: Boolean, default: false },
  multiple: { type: Boolean, default: false },
  filterable: { type: Boolean, default: true },
  pageSize: { type: Number, default: 20 },
  loadingText: { type: String, default: '' },
  emptyText: { type: String, default: '' },
  getLabel: { type: Function, default: null },
  getValue: { type: Function, default: null }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['update:modelValue', 'change'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const resolvedPlaceholder = computed(() => props.placeholder || t('common.selectPlaceholder'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const resolvedLoadingText = computed(() => props.loadingText || t('common.loading'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const resolvedEmptyText = computed(() => props.emptyText || t('common.noMatchingData'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const options = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = ref(1)
// 初始化或更新当前状态，供后续渲染和交互使用。
const hasMore = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadedCount = ref(0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyword = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
let searchTimer = null
// 初始化或更新当前状态，供后续渲染和交互使用。
let requestId = 0

/** 处理 optionValue 相关的页面状态与交互。 */
function optionValue(option) {
  // 结束当前分支并向调用方传递结果或错误。
  return props.getValue ? props.getValue(option) : option?.[props.valueKey]
}

/** 处理 optionLabel 相关的页面状态与交互。 */
function optionLabel(option) {
  // 结束当前分支并向调用方传递结果或错误。
  return props.getLabel ? props.getLabel(option) : option?.[props.labelKey]
}

/** 处理 getValue 相关的页面状态与交互。 */
function getValue(option) {
  // 结束当前分支并向调用方传递结果或错误。
  return optionValue(option)
}

/** 处理 getLabel 相关的页面状态与交互。 */
function getLabel(option) {
  // 结束当前分支并向调用方传递结果或错误。
  return optionLabel(option)
}

/** 处理 mergeOptions 相关的页面状态与交互。 */
function mergeOptions(items, replace = false) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const merged = replace ? [] : [...options.value]
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const indexes = new Map(merged.map((item, index) => [String(optionValue(item)), index]))
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const item of items || []) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const key = String(optionValue(item))
    // 根据当前状态选择对应的界面或交互分支。
    if (indexes.has(key)) merged[indexes.get(key)] = item
    // 根据当前状态选择对应的界面或交互分支。
    else {
      // 通过 indexes.set 完成 LazyRemoteSelect 此阶段的边界操作
      indexes.set(key, merged.length)
      // 经 merged.push 累积本轮成员，让后续处理使用完整列表
      merged.push(item)
    }
  }
  // 同步 options.value 的阶段状态，使后续读取反映本次处理结果
  options.value = merged
}

// 单飞分页加载：新请求递增 requestId，过期响应直接丢弃
async function loadPage(reset = false) {
  // 根据当前状态选择对应的界面或交互分支。
  if ((!reset && loading.value) || (!reset && !hasMore.value)) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const currentRequestId = ++requestId
  // 根据当前状态选择对应的界面或交互分支。
  if (reset) {
    // 同步 page.value 的阶段状态，使后续读取反映本次处理结果
    page.value = 1
    // 同步 hasMore.value 的阶段状态，使后续读取反映本次处理结果
    hasMore.value = true
    // 同步 loadedCount.value 的阶段状态，使后续读取反映本次处理结果
    loadedCount.value = 0
    // 同步 options.value 的阶段状态，使后续读取反映本次处理结果
    options.value = []
    // 通过 mergeOptions 完成 LazyRemoteSelect 此阶段的边界操作
    mergeOptions(props.selectedOptions)
  }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await props.loadOptions({ keyword: keyword.value, page: page.value, pageSize: props.pageSize })
    // 根据当前状态选择对应的界面或交互分支。
    if (currentRequestId !== requestId) return
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const items = result?.items || []
    // 通过 mergeOptions 完成 LazyRemoteSelect 此阶段的边界操作
    mergeOptions(items)
    // 同步 loadedCount.value 的阶段状态，使后续读取反映本次处理结果
    loadedCount.value += items.length
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const total = Number(result?.total)
    // 同步 hasMore.value 的阶段状态，使后续读取反映本次处理结果
    hasMore.value = Number.isFinite(total) ? loadedCount.value < total : items.length >= props.pageSize
    // 根据当前状态选择对应的界面或交互分支。
    if (items.length) page.value += 1
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据当前状态选择对应的界面或交互分支。
    if (currentRequestId === requestId) loading.value = false
  }
}

/** 处理 handleVisibleChange 相关的页面状态与交互。 */
function handleVisibleChange(visible) {
  // 根据当前状态选择对应的界面或交互分支。
  if (visible && !options.value.length) loadPage(true)
}

// 远程搜索防抖，避免每个按键都打接口
function handleRemoteMethod(value) {
  // 同步 keyword.value 的阶段状态，使后续读取反映本次处理结果
  keyword.value = String(value || '').trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (searchTimer) clearTimeout(searchTimer)
  // 同步 searchTimer 的阶段状态，使后续读取反映本次处理结果
  searchTimer = setTimeout(() => loadPage(true), 220)
}

/** 在下拉列表接近底部时触发下一页选项加载。 */
function handlePopupScroll(event) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!event || event.scrollTop + event.clientHeight >= event.scrollHeight - 24) loadPage()
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.selectedOptions, (items) => mergeOptions(items), { immediate: true, deep: true })

// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.lookup-empty { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 8px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ text-align: center; }
</style>

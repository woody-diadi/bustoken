<template>
  <!-- 原文与错误一起保留；原生编辑、粘贴及清空均走同一输入校验。 -->
  <div class="number-input">
    <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 textValue；处理 focus 事件；处理 input 事件；处理 blur 事件 --><el-input
      ref="inputRef"
      v-bind="$attrs"
      v-model="textValue"
      type="text"
      :inputmode="precisionValue > 0 ? 'decimal' : 'numeric'"
      :disabled="disabled"
      :readonly="readonly"
      :placeholder="placeholder"
      :aria-invalid="Boolean(errorMessage)"
      @focus="handleFocus"
      @input="handleInput"
      @blur="handleBlur"
    />
    <!-- 用 span 组织此区域的内容层级与展示边界；在 errorMessage 时显示 --><span v-if="errorMessage" class="number-input__error" role="alert">{{ errorMessage }}</span>
  </div>
</template>

<script setup>
/** 普通十进制输入：合法值输出 Number，空值输出 null，非法值保留原文供提交校验。 */
// 组件提示和各调用页面的提交门禁复用同一语法、精度与范围规则。
import { computed, ref, watch } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
// 复用 ../../utils/numericInput.js 的正式接口，避免在本模块复制其实现
import { numericInputError, numericPrecision } from '../../utils/numericInput.js'

// 将原有 clearable、表单事件及可访问属性继续传给实际输入控件。
defineOptions({ inheritAttrs: false })
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({
  modelValue: { type: [Number, String], default: null },
  min: { type: [Number, String], default: undefined },
  max: { type: [Number, String], default: undefined },
  precision: { type: [Number, String], default: 0 },
  required: Boolean,
  disabled: Boolean,
  readonly: Boolean,
  placeholder: { type: String, default: undefined },
})
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['update:modelValue', 'change', 'focus', 'blur'])

// 文本独立保存，父级回显数值时仍能继续输入 1.、负号等中间态。
const { t } = useI18n()
// 将 inputRef 纳入响应式状态，使界面跟随其变化更新
const inputRef = ref(null)
// 将 textValue 纳入响应式状态，使界面跟随其变化更新
const textValue = ref('')
// 将 focused 纳入响应式状态，使界面跟随其变化更新
const focused = ref(false)
// 预留 lastEmitted 的阶段状态，由实际命中的处理路径决定其内容
let lastEmitted
// 从响应式依赖派生 precisionValue，避免维护另一份可漂移状态
const precisionValue = computed(() => numericPrecision(props.precision))
// 从响应式依赖派生 errorMessage，避免维护另一份可漂移状态
const errorMessage = computed(() => {
  // 语言、约束或原文改变后立即重新生成提示，错误不依赖 blur 才出现。
  const error = numericInputError(textValue.value, props)
  // 将 error、t、key、params 交还调用方，结束本次处理路径
  return error ? t(error.key, error.params) : ''
})

/** Preserve invalid input in the model so hidden fields and direct save calls cannot reuse an old value. */
function modelForText(value) {
  // 空串保持既有 null 约定；必填性由字段规则单独判断，不能把非法字符当空值。
  if (!value.trim()) return null
  // 将 numericInputError、value、props、Number 交还调用方，结束本次处理路径
  return numericInputError(value, props) ? value : Number(value)
}

/** Format only valid values; this operation never clamps, truncates or changes a numeric value. */
function formatValue(value) {
  // 外部重置和回填同样保留错误原文；合法精度已经由共享规则验证。
  if (value === null || value === undefined || String(value).trim() === '') return ''
  // 根据 numericInputError、value、props 区分处理路径，只推进当前适用的逻辑
  if (numericInputError(value, props)) return String(value)
  // 只按 Number 的最短十进制表示补零，避免 toFixed 在高精度字段引入二进制尾数。
  const number = Number(value)
  // 经 String(number).split 准备 [mantissa, exponent]，供后续状态判断或输出复用
  const [mantissa, exponent] = String(number).split('e')
  // 安全数值范围内只有极小小数使用负指数；展开后仍保持同一十进制值。
  const plain = exponent
    ? (number < 0 ? '-' : '') + '0.' + '0'.repeat(-Number(exponent) - 1) + mantissa.replace(/[-.]/g, '')
    : mantissa
  // 经 plain.split 准备 [integer, fraction = '']，供后续状态判断或输出复用
  const [integer, fraction = ''] = plain.split('.')
  // 将 precisionValue、value、integer、fraction、padEnd 交还调用方，结束本次处理路径
  return precisionValue.value > 0 ? integer + '.' + fraction.padEnd(precisionValue.value, '0') : integer
}

/** Publish the current visible content, retaining invalid strings instead of a previous valid number. */
function updateModel() {
  // 记录自身发出的值，防止父级 v-model 回显打断当前光标处的编辑。
  lastEmitted = modelForText(textValue.value)
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('update:modelValue', lastEmitted)
  // 将 lastEmitted 交还调用方，结束本次处理路径
  return lastEmitted
}

/** Keep partially typed text while focused. */
function handleFocus(event) {
  // 焦点仅控制合法值回显；不改变校验和提交边界。
  focused.value = true
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('focus', event)
}

/** Use identical rules for typing, paste, replacement, clear and composition input events. */
function handleInput(value) {
  // 不删除字符；保存当前原文并将其合法数值或非法原文同步到表单。
  textValue.value = String(value ?? '')
  // 通过 updateModel 完成 NumericInput 此阶段的边界操作
  updateModel()
}

/** On blur, pad valid decimals and leave any error available for correction. */
function handleBlur(event) {
  // 先检查完整原文；非法输入失焦后仍保留原文和错误。
  focused.value = false
  // 根据 numericInputError、textValue、value、props 区分处理路径，只推进当前适用的逻辑
  if (!numericInputError(textValue.value, props)) textValue.value = formatValue(modelForText(textValue.value))
  // 经 updateModel 准备 value，供后续状态判断或输出复用
  const value = updateModel()
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('change', value)
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('blur', event)
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(
  [() => props.modelValue, precisionValue],
  ([value]) => {
    // 自身回显保持正在输入的文本；外部重置、换行和切换记录及时更新控件。
    if (focused.value && Object.is(value, lastEmitted)) return
    // 同步 textValue.value 的阶段状态，使后续读取反映本次处理结果
    textValue.value = formatValue(value)
  },
  { immediate: true },
)
</script>

<style scoped>
/* 错误紧邻控件，长字段提示在表格和窄屏内自动换行。 */
.number-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .number-input__error，避免影响其他区域 */
.number-input__error { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-color-danger); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.5; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
</style>

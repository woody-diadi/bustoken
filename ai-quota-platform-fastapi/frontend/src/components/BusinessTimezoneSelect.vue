<template>
  <!-- 可搜索但不能手写任意值；已有企业的账期时区继续锁定。 -->
  <el-select :model-value="modelValue" filterable :disabled="disabled" :loading="loading" :placeholder="t('common.businessTimezoneDefault')" @update:model-value="emit('update:modelValue', $event)" @visible-change="opened => opened && load()">
    <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="" :label="`${t('common.businessTimezoneDefault')}${defaultZone ? ` (${defaultZone})` : ''}`" />
    <!-- 向所属选择控件声明一个可选值及其展示内容；按 zone in choices 重复渲染 --><el-option v-for="zone in choices" :key="zone" :value="zone" :label="zone" />
  </el-select>
</template>

<script setup>
// 候选列表由后端校验源提供；失败后再次展开可重试，不回退到浏览器时区。
import { computed, onMounted, ref } from 'vue'
// 复用 ../api/businessTime 的正式接口，避免在本模块复制其实现
import { getBusinessTimezones } from '../api/businessTime'
// 复用 ../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n'

// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ modelValue: { type: String, default: '' }, disabled: Boolean })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['update:modelValue'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 zones 纳入响应式状态，使界面跟随其变化更新；将 defaultZone 纳入响应式状态，使界面跟随其变化更新；将 loading 纳入响应式状态，使界面跟随其变化更新
const zones = ref([]), defaultZone = ref(''), loading = ref(false)
// 老数据的别名即使不在新目录里也必须能原样回显，不能悄悄改写。
const choices = computed(() => [...new Set([props.modelValue, ...zones.value].filter(Boolean))])
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 根据 loading、value、zones、length、props 区分处理路径，只推进当前适用的逻辑
  if (loading.value || zones.value.length || props.disabled) return
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 getBusinessTimezones 准备 result，供后续状态判断或输出复用
    const result = await getBusinessTimezones()
    // 同步 zones.value 的阶段状态，使后续读取反映本次处理结果
    zones.value = result.items
    // 同步 defaultZone.value 的阶段状态，使后续读取反映本次处理结果
    defaultZone.value = result.default
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 统一请求层已提示故障；保持空候选，下一次展开重新请求。
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { loading.value = false }
}
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(load)
</script>

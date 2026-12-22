<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-select v-bind="$attrs" v-model="model" :placeholder="placeholder" :clearable="clearable">
    <!-- 向所属选择控件声明一个可选值及其展示内容；按 option in options 重复渲染 --><el-option v-for="option in options" :key="option.value" :label="t(option.labelKey)" :value="option.value" />
    <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot />
  </el-select>
</template>

<script setup>
/**
 * 角色下拉：基于 ROLE_OPTIONS，支持 include/exclude 过滤。
 * 使用 defineModel 双向绑定选中角色。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/roles 的正式接口，避免在本模块复制其实现
import { ROLE_OPTIONS } from '../../utils/roles'

// 通过 defineOptions 完成 RoleSelect 此阶段的边界操作
defineOptions({ inheritAttrs: false })

// 选中角色双向绑定
const model = defineModel({ type: [String, Number], default: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  placeholder: { type: String, default: '' },
  clearable: { type: Boolean, default: true },
  include: { type: Array, default: () => [] },
  exclude: { type: Array, default: () => [] }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const options = computed(() => ROLE_OPTIONS.filter((option) => (
  (!props.include.length || props.include.includes(option.value))
  && !props.exclude.includes(option.value)
)))
</script>

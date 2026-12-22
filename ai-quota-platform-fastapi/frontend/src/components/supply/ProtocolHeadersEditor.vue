<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="protocol-headers" data-testid="protocol-headers-editor">
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('protocolHeaders.help') }}</p>
    <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('protocolHeaders.openaiBeta')">
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 openaiBeta --><el-select v-model="openaiBeta" multiple filterable allow-create default-first-option :multiple-limit="16" :disabled="disabled" :placeholder="t('protocolHeaders.tokensPlaceholder')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 token in openaiBeta 重复渲染 --><el-option v-for="token in openaiBeta" :key="token" :label="token" :value="token" /></el-select>
    </el-form-item>
    <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('protocolHeaders.anthropicBeta')">
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 anthropicBeta --><el-select v-model="anthropicBeta" multiple filterable allow-create default-first-option :multiple-limit="16" :disabled="disabled" :placeholder="t('protocolHeaders.tokensPlaceholder')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 token in anthropicBeta 重复渲染 --><el-option v-for="token in anthropicBeta" :key="token" :label="token" :value="token" /></el-select>
    </el-form-item>
    <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('protocolHeaders.session')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；处理 update:model-value 事件 --><el-switch :model-value="modelValue?.session === true" :disabled="disabled" @update:model-value="update('session', $event)" /></el-form-item>
    <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('protocolHeaders.conversation')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；处理 update:model-value 事件 --><el-switch :model-value="modelValue?.conversation === true" :disabled="disabled" @update:model-value="update('conversation', $event)" /></el-form-item>
    <!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ t('protocolHeaders.identityHelp') }}</small>
  </section>
</template>

<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ modelValue: { type: Object, default: () => ({}) }, disabled: Boolean })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['update:modelValue'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 定义函数 update，接收 key, value
function update(key, value) {
  // 根据 props、disabled 区分处理路径，只推进当前适用的逻辑
  if (!props.disabled) emit('update:modelValue', { ...(props.modelValue || {}), [key]: value })
}
// 为 tokenField 固定可复用的处理边界，调用时再执行函数体
const tokenField = key => computed({
  get: () => props.modelValue?.[key] || [],
  set: value => update(key, [...new Set(value)])
})
// 经 tokenField 准备 openaiBeta，供后续状态判断或输出复用
const openaiBeta = tokenField('openai_beta')
// 经 tokenField 准备 anthropicBeta，供后续状态判断或输出复用
const anthropicBeta = tokenField('anthropic_beta')
</script>

<style scoped>
/* 将下列呈现约束限定到 .protocol-headers，避免影响其他区域 */
.protocol-headers { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 p, small，避免影响其他区域 */
p, small { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
</style>

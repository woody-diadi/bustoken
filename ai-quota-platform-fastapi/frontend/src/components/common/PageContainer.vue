<template>
  <!-- 用 PageSkeleton 组织此区域的内容层级与展示边界；在 initialLoading 时显示 --><PageSkeleton v-if="initialLoading" :cards="skeletonCards" />
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div v-else v-bind="$attrs" :class="layout" v-loading="busy">
    <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot name="before" />
    <!-- 用 PageHeader 组织此区域的内容层级与展示边界 --><PageHeader :title="title" :subtitle="subtitle">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 $slots.subtitle 时显示 --><template v-if="$slots.subtitle" #subtitle><!-- 用 slot 组织此区域的内容层级与展示边界 --><slot name="subtitle" /></template>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 $slots.actions 时显示 --><template v-if="$slots.actions" #actions><!-- 用 slot 组织此区域的内容层级与展示边界 --><slot name="actions" /></template>
    </PageHeader>
    <!-- 用 InlineError 组织此区域的内容层级与展示边界；在 errorMessage 时显示；处理 retry 事件 --><InlineError v-if="errorMessage" :message="errorMessage" :retry="retry" @retry="$emit('retry')" />
    <!-- 用 slot 组织此区域的内容层级与展示边界 --><slot />
  </div>
</template>

<script setup>
/**
 * 标准页容器：页头 + 骨架/错误/内容区。
 * initialLoading 显示骨架，errorMessage 显示 InlineError，busy 给内容加 loading。
 */
defineOptions({ inheritAttrs: false })

// 引入当前页面所需依赖，保持模块边界清晰。
import PageHeader from './PageHeader.vue'
// 复用 ./PageSkeleton.vue 的正式接口，避免在本模块复制其实现
import PageSkeleton from './PageSkeleton.vue'
// 复用 ./InlineError.vue 的正式接口，避免在本模块复制其实现
import InlineError from './InlineError.vue'

// 通过 defineProps 完成 PageContainer 此阶段的边界操作
defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  layout: { type: String, default: 'module-page' },
  initialLoading: { type: Boolean, default: false },
  skeletonCards: { type: Number, default: 4 },
  busy: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
  retry: { type: Boolean, default: true }
})

// 通过 defineEmits 完成 PageContainer 此阶段的边界操作
defineEmits(['retry'])
</script>

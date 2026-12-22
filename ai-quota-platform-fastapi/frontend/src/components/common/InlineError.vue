<template>
  <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert class="inline-error" type="error" :closable="false" show-icon>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #title>{{ title || t('common.loadFailed') }}</template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ message || t('common.loadFailedDescription') }}</p>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 retry 时显示；处理 click 事件 --><el-button v-if="retry" type="danger" plain size="small" :icon="Refresh" @click="$emit('retry')">
      {{ t('common.retry') }}
    </el-button>
  </el-alert>
</template>

<script setup>
/**
 * 行内错误：展示失败标题/详情，可选发出 retry。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { Refresh } from '@element-plus/icons-vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'

// 通过 defineProps 完成 InlineError 此阶段的边界操作
defineProps({
  title: { type: String, default: '' },
  message: { type: String, default: '' },
  retry: { type: Boolean, default: true }
})
// 通过 defineEmits 完成 InlineError 此阶段的边界操作
defineEmits(['retry'])

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.inline-error { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: flex-start; }
/* 将下列呈现约束限定到 .inline-error p，避免影响其他区域 */
.inline-error p { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 4px 0 10px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
</style>

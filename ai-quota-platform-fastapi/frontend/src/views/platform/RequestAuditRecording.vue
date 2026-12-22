<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="request-audit-recording" data-testid="audit-recording-panel">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="request-audit-recording__heading">
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('contentSafety.requestAudit.recording.title') }}</h3>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="loading" @click="$emit('refresh')">{{ t('common.refresh') }}</el-button>
    </div>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 failed 时显示 --><el-alert v-if="failed" :closable="false" type="warning" show-icon :title="t('contentSafety.requestAudit.recording.fetchFailed')" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 value 时显示 --><template v-else-if="value">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :closable="false" :type="summary.type" show-icon :title="t('contentSafety.requestAudit.recording.snapshotNote')" />
      <!-- 用 dl 组织此区域的内容层级与展示边界 --><dl class="request-audit-recording__metrics">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('contentSafety.requestAudit.recording.unavailable') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ summary.unavailable }}</dd></div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('contentSafety.requestAudit.recording.degraded') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ summary.degraded }}</dd></div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('contentSafety.requestAudit.recording.gaps') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ summary.gaps }}</dd></div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('contentSafety.requestAudit.recording.pending') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ summary.pending ?? t('contentSafety.requestAudit.recording.unknown') }}</dd></div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('contentSafety.requestAudit.recording.oldest') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ summary.oldest == null ? t('contentSafety.requestAudit.recording.unknown') : t('contentSafety.requestAudit.recording.seconds', { count: Math.ceil(summary.oldest) }) }}</dd></div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 dt 组织此区域的内容层级与展示边界 --><dt>{{ t('contentSafety.requestAudit.recording.spool') }}</dt><!-- 用 dd 组织此区域的内容层级与展示边界 --><dd>{{ summary.files ?? t('contentSafety.requestAudit.recording.unknown') }}</dd></div>
      </dl>
      <!-- 用 p 组织此区域的内容层级与展示边界；在 !summary.producers.length 时显示 --><p v-if="!summary.producers.length">{{ t('contentSafety.requestAudit.recording.noProducer') }}</p>
      <!-- 用 ul 组织此区域的内容层级与展示边界 --><ul v-else>
        <!-- 用 li 组织此区域的内容层级与展示边界；按 item in summary.producers.slice(0, 5) 重复渲染 --><li v-for="item in summary.producers.slice(0, 5)" :key="item.instance_id">
          {{ item.instance_id }} · {{ t(`contentSafety.requestAudit.recording.states.${item.recording}`) }} · {{ item.observed_at }}
        </li>
      </ul>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.requestAudit.recording.retentionNote') }}</p>
    </template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.requestAudit.recording.headerNote') }}</p>
  </section>
</template>

<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/requestAuditRecording.js 的正式接口，避免在本模块复制其实现
import { recordingSummary } from '../../utils/requestAuditRecording.js'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ value: { type: Object, default: null }, loading: Boolean, failed: Boolean })
// 通过 defineEmits 完成 RequestAuditRecording 此阶段的边界操作
defineEmits(['refresh'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 从响应式依赖派生 summary，避免维护另一份可漂移状态
const summary = computed(() => recordingSummary(props.value))
</script>

<style scoped>
/* 将下列呈现约束限定到 .request-audit-recording，避免影响其他区域 */
.request-audit-recording { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 24px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--el-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 8px; }
/* 将下列呈现约束限定到 .request-audit-recording__heading，避免影响其他区域 */
.request-audit-recording__heading { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; }
/* 将下列呈现约束限定到 .request-audit-recording__heading h3，避免影响其他区域 */
.request-audit-recording__heading h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 12px; }
/* 将下列呈现约束限定到 .request-audit-recording__metrics，避免影响其他区域 */
.request-audit-recording__metrics { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px 32px; }
/* 将下列呈现约束限定到 .request-audit-recording__metrics dt, .request-audit-recording p, .request-audit-r…，避免影响其他区域 */
.request-audit-recording__metrics dt, .request-audit-recording p, .request-audit-recording li { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; }
/* 将下列呈现约束限定到 .request-audit-recording__metrics dd，避免影响其他区域 */
.request-audit-recording__metrics dd { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 0 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 20px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .request-audit-recording li，避免影响其他区域 */
.request-audit-recording li { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
</style>

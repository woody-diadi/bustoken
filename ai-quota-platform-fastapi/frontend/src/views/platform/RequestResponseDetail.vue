<template>
  <!-- 默认显示实际发送的错误正文；正常内容不留存，映射前内容通过对照标签查看。 -->
  <section class="response-detail">
    <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('errorMapping.responseTitle') }}</h3>
    <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !value.client && !value.upstream 时显示 --><el-empty v-if="!value.client && !value.upstream" :description="t('errorMapping.noSnapshot')" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t(value.mapped_rule_ids?.length ? 'errorMapping.recordMapped' : 'errorMapping.recordUnmapped')" type="info" :closable="false" />
      <!-- 用 p 组织此区域的内容层级与展示边界；在 value.mapped_rule_ids?.length 时显示 --><p v-if="value.mapped_rule_ids?.length">{{ t('errorMapping.ruleIds') }}: {{ value.mapped_rule_ids.join(', ') }}</p>
      <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 active --><el-tabs v-model="active">
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('errorMapping.clientResponse')" name="client" />
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('errorMapping.upstreamResponse')" name="upstream" />
      </el-tabs>
      <!-- 截断或中断是独立事实，不能把完整上游响应当成客户端已收到的尾部。 -->
      <el-alert v-if="snapshot?.truncated" :title="t('errorMapping.truncated', { bytes: snapshot.total_bytes })" type="warning" :closable="false" />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 snapshot && !snapshot.complete 时显示 --><el-alert v-if="snapshot && !snapshot.complete" :title="t('errorMapping.incomplete')" type="warning" :closable="false" />
      <!-- 流式快照只包含错误帧，不能让查看者误以为保留了完整聊天输出。 -->
      <el-alert v-if="snapshot?.scope === 'error_events'" :title="t('errorMapping.errorEventsOnly')" type="info" :closable="false" />
      <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !snapshot 时显示 --><el-empty v-if="!snapshot" :description="t('errorMapping.noSideSnapshot')" />
      <!-- 用 pre 组织此区域的内容层级与展示边界 --><pre v-else class="response-detail__body">{{ displayBody }}</pre>
    </template>
  </section>
</template>

<script setup>
// 后端提供当时的持久快照，页面不根据当前映射配置重算历史结果。
import { computed, ref, watch } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ value: { type: Object, required: true } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 active 纳入响应式状态，使界面跟随其变化更新
const active = ref('client')

// 切换请求详情后恢复客户端响应标签，避免将上次查看上游的状态带入新请求。
watch(() => props.value, () => { active.value = 'client' })
// 从响应式依赖派生 snapshot，避免维护另一份可漂移状态
const snapshot = computed(() => props.value[active.value])
// 从响应式依赖派生 displayBody，避免维护另一份可漂移状态
const displayBody = computed(() => {
  // 只格式化 JSON 以便阅读，SSE 与文本原样显示；不使用 v-html 执行上游内容。
  const body = snapshot.value?.body || ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { return JSON.stringify(JSON.parse(body), null, 2) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch { return body }
})
</script>

<style scoped>
/* 长错误或 SSE 以有限滚动区域展示，保留换行并阻止文本撑开页面。 */
.response-detail { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 24px 0; }
/* 将下列呈现约束限定到 .response-detail__body，避免影响其他区域 */
.response-detail__body { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: pre-wrap; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-height: 520px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow: auto; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-fill-color-light); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 6px; }
</style>

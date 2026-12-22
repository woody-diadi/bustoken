<template>
  <!-- 提醒属于管理员公共布局，不遮挡恢复、历史查询或停用账号操作。 -->
  <el-alert v-if="notice" class="licensing-lifecycle-notice" :type="notice.type" :closable="false" show-icon>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #title>{{ title }}</template>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><LicensingContact />
    <!-- 用 router-link 组织此区域的内容层级与展示边界 --><router-link to="/licensing">{{ t('licensing.openManagement') }}</router-link>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 unavailable 时显示；处理 click 事件 --><el-button v-if="unavailable" text @click="$emit('refresh')">{{ t('common.retry') }}</el-button>
  </el-alert>
</template>

<script setup>
// 提示使用统一的双语文案和服务端稳定错误码，不显示未经验证的授权期限。
import { computed } from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { useI18n } from 'vue-i18n'
import LicensingContact from './LicensingContact.vue'
// 复用 ../utils/licensingLifecycle.js 的正式接口，避免在本模块复制其实现
import { licensingLifecycleNotice } from '../utils/licensingLifecycle.js'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ status: { type: Object, default: null }, unavailable: Boolean, now: Number })
// 通过 defineEmits 完成 LicensingLifecycleNotice 此阶段的边界操作
defineEmits(['refresh'])
// 经 useI18n 准备 { t, te }，供后续状态判断或输出复用
const { t, te } = useI18n()
// 从响应式依赖派生 notice，避免维护另一份可漂移状态
const notice = computed(() => props.unavailable
  ? { type: 'error', messageKey: 'licensing.lifecycle.unavailable' }
  : licensingLifecycleNotice(props.status, props.now))
// 从响应式依赖派生 title，避免维护另一份可漂移状态
const title = computed(() => {
  // 未知错误仍显示可理解的恢复提示，避免把原始代码直接作为产品文案。
  if (notice.value?.messageKey) return t(notice.value.messageKey, { days: notice.value.days })
  // 保存 key 的阶段状态，供 LicensingLifecycleNotice 后续判断与输出使用
  const key = `licensing.reasons.${notice.value?.reasonCode}`
  // 将 t、te、key 交还调用方，结束本次处理路径
  return t(te(key) ? key : 'licensing.reasons.LICENSE_CHECK_UNAVAILABLE')
})
</script>

<style scoped>
/* 公共提示和页面正文保持间距，长文案允许自然换行。 */
.licensing-lifecycle-notice { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 18px; }
/* 将下列呈现约束限定到 .licensing-lifecycle-notice p，避免影响其他区域 */
.licensing-lifecycle-notice p { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 4px 0 8px; }
</style>

<template>
  <!-- Optional enrollment remains available to every role without blocking navigation or sign-in. -->
  <el-alert v-if="visible" class="two-factor-recommendation" :title="t('auth.twoFactor.title')" type="info" show-icon>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="two-factor-recommendation__message">{{ t('auth.twoFactor.recommendation') }}</p>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" link @click="emit('setup')">{{ t('auth.twoFactor.bind') }}</el-button>
  </el-alert>
</template>

<script setup>
// Read the authenticated account rather than treating an administrator role as mandatory enrollment.
import { computed } from 'vue'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'

// The shared layout owns the existing enrollment dialog; this notice only requests opening it.
const emit = defineEmits(['setup'])
// 经 useAuthStore 准备 authStore，供后续状态判断或输出复用
const authStore = useAuthStore()
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()

// Hide the recommendation once a fresh authenticated profile reports a completed binding.
const visible = computed(() => Boolean(authStore.user) && !authStore.user.two_factor_enabled)
</script>

<style scoped>
/* Separate advice from the current page while preserving the layout's existing content spacing. */
.two-factor-recommendation { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* Leave the enrollment action readable at narrow viewport widths. */
.two-factor-recommendation__message { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 4px 0 8px; }
</style>

<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-form class="two-factor-login" @submit.prevent="verify">
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('auth.twoFactor.loginHint') }}</p>
    <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('auth.twoFactor.code')">
      <!-- 保留输入组件引用，进入验证码步骤后主动接收键盘输入。 -->
      <el-input ref="codeInput" v-model="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" />
    </el-form-item>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button type="primary" native-type="submit" :loading="loading" :disabled="!validCode">
      {{ t('auth.twoFactor.verify') }}
    </el-button>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="loading" @click="emit('cancel')">{{ t('auth.twoFactor.back') }}</el-button>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="two-factor-login__help">{{ t('auth.twoFactor.lostHelp') }}</p>
  </el-form>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, nextTick, onMounted, ref } from 'vue'
// 复用 ../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../api/auth 的正式接口，避免在本模块复制其实现
import { verifyTwoFactor } from '../api/auth'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ challengeToken: { type: String, required: true } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['complete', 'cancel'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const code = ref('')
// 登录表单动态切换后，通过组件实例设置验证码输入焦点。
const codeInput = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const validCode = computed(() => /^[0-9]{6}$/.test(code.value))

// 等待本轮 DOM 更新完成，让密码登录和 SSO 登录进入此步骤时都能直接输入。
onMounted(async () => {
  // 通过 nextTick 完成 TwoFactorLogin 此阶段的边界操作
  await nextTick()
  // 等待期间用户可能已返回登录页，此时输入引用为空，无须再移动焦点。
  codeInput.value?.focus()
})

/** Complete authentication only when the server returns the final token pair. */
async function verify() {
  // 根据当前状态选择对应的界面或交互分支。
  if (loading.value || !validCode.value) return
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await verifyTwoFactor({ challenge_token: props.challengeToken, code: code.value })
    // 通过 authStore.completeLogin 完成 TwoFactorLogin 此阶段的边界操作
    await authStore.completeLogin(res.data)
    // 执行外部调用或状态同步，并保持失败反馈可见。
    emit('complete')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 code.value 的阶段状态，使后续读取反映本次处理结果
    code.value = ''
    // 根据当前状态选择对应的界面或交互分支。
    if (error.response?.status === 401) emit('cancel')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { loading.value = false }
}
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.two-factor-login__help { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
</style>

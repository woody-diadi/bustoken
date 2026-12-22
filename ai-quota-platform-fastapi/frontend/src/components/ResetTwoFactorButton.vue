<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-button v-if="canReset" type="warning" link :loading="loading" @click.stop="reset">
    {{ t('auth.twoFactor.reset') }}
  </el-button>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n'
// 复用 ../api/auth 的正式接口，避免在本模块复制其实现
import { resetUserTwoFactor } from '../api/auth'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ user: { type: Object, required: true } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['reset'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const canReset = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const actor = authStore.user
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const target = props.user
  // 根据当前状态选择对应的界面或交互分支。
  if (!actor) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const permissions = actor.custom_permissions || []
  // 根据当前状态选择对应的界面或交互分支。
  if (actor.role !== 'admin' && permissions.some(key => /^(menu|function)\./.test(key))
    && !permissions.includes('function.reset_user_two_factor')) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (actor.role === 'admin') return true
  // 根据当前状态选择对应的界面或交互分支。
  if (actor.id === target.id || !actor.enterprise_id || actor.enterprise_id !== target.enterprise_id) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (['admin', 'enterprise_owner'].includes(target.role)) return false
  // 结束当前分支并向调用方传递结果或错误。
  return actor.role === 'enterprise_owner' || (actor.role === 'department_admin' && target.role === 'employee'
    && actor.department_id && actor.department_id === target.department_id)
})

/** Confirm the exact target and reauthenticate the manager before resetting. */
async function reset() {
  // 根据当前状态选择对应的界面或交互分支。
  if (loading.value) return
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const { value } = await ElMessageBox.prompt(t('auth.twoFactor.resetConfirm', { username: props.user.username }),
      t('auth.twoFactor.reset'), { inputType: 'password', inputValidator: value => !!value || t('auth.twoFactor.password'), type: 'warning' })
    // 通过 resetUserTwoFactor 完成 ResetTwoFactorButton 此阶段的边界操作
    await resetUserTwoFactor(props.user.id, value)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('auth.twoFactor.resetSuccess'))
    // 根据当前状态选择对应的界面或交互分支。
    if (props.user.id === authStore.user?.id) {
      // 通过 authStore.clearAuthState 完成 ResetTwoFactorButton 此阶段的边界操作
      authStore.clearAuthState()
      // 执行外部调用或状态同步，并保持失败反馈可见。
      await router.replace('/login')
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else { emit('reset') }
  } catch (_) { /* The shared request handler displays server errors. */ }
  // 统一处理异步操作失败和资源收尾。
  finally { loading.value = false }
}
</script>

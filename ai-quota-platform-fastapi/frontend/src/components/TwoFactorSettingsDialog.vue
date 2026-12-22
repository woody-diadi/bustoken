<template>
  <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 visible；处理 closed 事件 --><el-dialog v-model="visible" :title="t('auth.twoFactor.title')" width="480px" destroy-on-close @closed="clearSecrets">
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div v-loading="loading" class="two-factor-settings">
      <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="enabled ? 'success' : 'info'">{{ t(enabled ? 'auth.twoFactor.enabled' : 'auth.twoFactor.disabled') }}</el-tag>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('auth.twoFactor.setupHint') }}</p>
      <!-- 集中管理此组输入的校验与提交边界；在 ready 时显示；处理 submit 事件 --><el-form v-if="ready" label-position="top" @submit.prevent="submit">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 !enrollment 时显示 --><template v-if="!enrollment">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-form-item :label="t('auth.twoFactor.password')">
            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 password --><el-input v-model="password" type="password" autocomplete="current-password" show-password />
          </el-form-item>
        </template>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <img class="two-factor-settings__qr" :src="enrollment.qr_code" :alt="t('auth.twoFactor.qrAlt')" />
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('auth.twoFactor.manualKey') }}</p>
          <!-- 用 code 组织此区域的内容层级与展示边界 --><code class="two-factor-settings__secret">{{ enrollment.secret }}</code>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('auth.twoFactor.expiryHint') }}</p>
        </template>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 enabled || enrollment 时显示 --><el-form-item v-if="enabled || enrollment" :label="t('auth.twoFactor.code')">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 code --><el-input v-model="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" />
        </el-form-item>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button native-type="submit" :type="enabled ? 'danger' : 'primary'" :loading="loading" :disabled="!canSubmit">
          {{ t(enabled ? 'auth.twoFactor.disable' : enrollment ? 'auth.twoFactor.confirm' : 'auth.twoFactor.bind') }}
        </el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 enrollment 时显示；处理 click 事件 --><el-button v-if="enrollment" :disabled="loading" @click="restartEnrollment">{{ t('auth.twoFactor.restart') }}</el-button>
      </el-form>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="two-factor-settings__help">{{ t('auth.twoFactor.lostHelp') }}</p>
    </div>
  </el-dialog>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../api/auth 的正式接口，避免在本模块复制其实现
import { getTwoFactorStatus, setupTwoFactor, enableTwoFactor, disableTwoFactor } from '../api/auth'

// 初始化或更新当前状态，供后续渲染和交互使用。
const visible = defineModel({ type: Boolean, default: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const ready = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const enabled = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const password = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const code = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const enrollment = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
let generation = 0
// 初始化或更新当前状态，供后续渲染和交互使用。
const canSubmit = computed(() => enrollment.value ? /^[0-9]{6}$/.test(code.value)
  : password.value.length > 0 && (!enabled.value || /^[0-9]{6}$/.test(code.value)))

/** Drop QR codes, passwords and OTPs whenever the dialog closes. */
function clearSecrets() {
  // 同步 password.value 的阶段状态，使后续读取反映本次处理结果
  password.value = ''
  // 同步 code.value 的阶段状态，使后续读取反映本次处理结果
  code.value = ''
  // 同步 enrollment.value 的阶段状态，使后续读取反映本次处理结果
  enrollment.value = null
  // 同步 ready.value 的阶段状态，使后续读取反映本次处理结果
  ready.value = false
}

/** Let an expired setup return to password verification and receive a fresh secret. */
function restartEnrollment() {
  // 同步 password.value 的阶段状态，使后续读取反映本次处理结果
  password.value = ''
  // 同步 code.value 的阶段状态，使后续读取反映本次处理结果
  code.value = ''
  // 同步 enrollment.value 的阶段状态，使后续读取反映本次处理结果
  enrollment.value = null
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(visible, async (open) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const requestGeneration = ++generation
  // 根据当前状态选择对应的界面或交互分支。
  if (!open) { clearSecrets(); return }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await getTwoFactorStatus()
    // 根据当前状态选择对应的界面或交互分支。
    if (visible.value && requestGeneration === generation) { enabled.value = res.data.enabled; ready.value = true }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (_) { if (requestGeneration === generation) visible.value = false }
  // 统一处理异步操作失败和资源收尾。
  finally { if (requestGeneration === generation) loading.value = false }
})

/** Start enrollment or confirm a factor change, then require a fresh login. */
async function submit() {
  // 根据当前状态选择对应的界面或交互分支。
  if (loading.value || !canSubmit.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const requestGeneration = generation
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (!enabled.value && !enrollment.value) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const res = await setupTwoFactor(password.value)
      // 根据当前状态选择对应的界面或交互分支。
      if (visible.value && requestGeneration === generation) {
        // 同步 enrollment.value 的阶段状态，使后续读取反映本次处理结果
        enrollment.value = res.data
        // 同步 password.value 的阶段状态，使后续读取反映本次处理结果
        password.value = ''
      }
      // 结束当前分支并向调用方传递结果或错误。
      return
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (enabled.value) {
      // 通过 ElMessageBox.confirm 展示该操作的反馈信息
      await ElMessageBox.confirm(t('auth.twoFactor.disableConfirm'), t('common.hint'), { type: 'warning' })
      // 根据当前状态选择对应的界面或交互分支。
      if (requestGeneration !== generation) return
      // 通过 disableTwoFactor 完成 TwoFactorSettingsDialog 此阶段的边界操作
      await disableTwoFactor({ password: password.value, code: code.value })
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else { await enableTwoFactor(code.value) }
    // 通过 authStore.clearAuthState 完成 TwoFactorSettingsDialog 此阶段的边界操作
    authStore.clearAuthState()
    // 同步 visible.value 的阶段状态，使后续读取反映本次处理结果
    visible.value = false
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('auth.twoFactor.changed'))
    // 执行外部调用或状态同步，并保持失败反馈可见。
    await router.replace('/login')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (_) { if (requestGeneration === generation) code.value = '' }
  // 统一处理异步操作失败和资源收尾。
  finally { if (requestGeneration === generation) loading.value = false }
}
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.two-factor-settings__qr { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 240px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 240px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 12px auto; }
/* 将下列呈现约束限定到 .two-factor-settings__secret，避免影响其他区域 */
.two-factor-settings__secret { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 约束此区域的指针与选择行为，使交互范围符合用途 */ user-select: all; }
/* 将下列呈现约束限定到 .two-factor-settings__help，避免影响其他区域 */
.two-factor-settings__help { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; }
</style>

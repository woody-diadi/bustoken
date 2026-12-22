<template>
  <!--
    ============================================
    修改密码对话框组件
    ============================================
    功能：
       1. 输入旧密码、新密码、确认新密码
       2. 密码强度实时检测和指示
       3. 成功后自动登出并跳转登录页
    使用者：AdminLayout 用户下拉菜单
  -->
  <el-dialog
    :model-value="modelValue"
    @update:model-value="$emit('update:modelValue', $event)"
    :title="t('security.changePassword')"
    width="450px"
    :close-on-click-modal="false"
    @closed="resetForm"
  >
    <!-- 集中管理此组输入的校验与提交边界；处理 submit 事件 --><el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-width="100px"
      @submit.prevent="handleSubmit"
    >
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('security.currentPassword')" prop="old_password">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.old_password --><el-input
          v-model="form.old_password"
          type="password"
          show-password
          :placeholder="t('security.currentPasswordPlaceholder')"
        />
      </el-form-item>

      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('security.newPassword')" prop="new_password">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.new_password；处理 input 事件 --><el-input
          v-model="form.new_password"
          type="password"
          show-password
          :placeholder="t('security.newPasswordPlaceholder')"
          @input="checkStrength"
        />
        <!-- 密码强度指示器 -->
        <div class="strength-bar" v-if="form.new_password">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="strength-bar-inner">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div
              class="strength-fill"
              :class="strengthClass"
              :style="{ width: strengthPercent + '%' }"
            ></div>
          </div>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="strength-text" :class="strengthClass">{{ strengthLabel }}</span>
        </div>
      </el-form-item>

      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('security.confirmPassword')" prop="confirm_password">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.confirm_password --><el-input
          v-model="form.confirm_password"
          type="password"
          show-password
          :placeholder="t('security.confirmPasswordPlaceholder')"
        />
      </el-form-item>
    </el-form>

    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <el-button @click="$emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="loading" @click="handleSubmit">
        {{ t('security.confirmChange') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
/**
 * 修改密码对话框逻辑。
 *
 * 密码强度规则：
 * - 弱：仅满足长度要求
 * - 中：包含大小写字母或字母+数字
 * - 强：包含大小写字母和数字，且长度>=10
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 ../api/auth 的正式接口，避免在本模块复制其实现
import { changePassword } from '../api/auth'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'
// 复用 ../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// 通过 defineProps 完成 ChangePasswordDialog 此阶段的边界操作
defineProps({
  modelValue: {
    type: Boolean,
    default: false,
  },
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const emit = defineEmits(['update:modelValue'])

// 初始化或更新当前状态，供后续渲染和交互使用。
const router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const formRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)

// 初始化或更新当前状态，供后续渲染和交互使用。
const form = ref({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

// 密码强度
const strength = ref(0) // 0-3: 无/弱/中/强

// 初始化或更新当前状态，供后续渲染和交互使用。
const strengthClass = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const classes = ['', 'strength-weak', 'strength-medium', 'strength-strong']
  // 结束当前分支并向调用方传递结果或错误。
  return classes[strength.value] || ''
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const strengthLabel = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const labels = ['', t('security.strength.weak'), t('security.strength.medium'), t('security.strength.strong')]
  // 结束当前分支并向调用方传递结果或错误。
  return labels[strength.value] || ''
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const strengthPercent = computed(() => {
  // 结束当前分支并向调用方传递结果或错误。
  return [0, 33, 66, 100][strength.value] || 0
})

/** 实时检测密码强度 */
const checkStrength = () => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const pwd = form.value.new_password
  // 根据当前状态选择对应的界面或交互分支。
  if (!pwd) {
    // 同步 strength.value 的阶段状态，使后续读取反映本次处理结果
    strength.value = 0
    // 结束当前分支并向调用方传递结果或错误。
    return
  }

  // 初始化或更新当前状态，供后续渲染和交互使用。
  let score = 0
  // 根据当前状态选择对应的界面或交互分支。
  if (pwd.length >= 8) score++
  // 根据当前状态选择对应的界面或交互分支。
  if (/[A-Z]/.test(pwd) && /[a-z]/.test(pwd)) score++
  // 根据当前状态选择对应的界面或交互分支。
  if (/\d/.test(pwd)) score++

  // 如果长度>=10且满足所有条件，提升为强
  if (pwd.length >= 10 && score === 3) {
    // 同步 strength.value 的阶段状态，使后续读取反映本次处理结果
    strength.value = 3
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 同步 strength.value 的阶段状态，使后续读取反映本次处理结果
    strength.value = Math.max(1, score)
  }
}

/** 自定义确认密码校验 */
const validateConfirm = (rule, value, callback) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (value !== form.value.new_password) {
    // 通过 callback 完成 ChangePasswordDialog 此阶段的边界操作
    callback(new Error(t('security.passwordMismatch')))
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 通过 callback 完成 ChangePasswordDialog 此阶段的边界操作
    callback()
  }
}

/** 自定义密码强度校验 */
const validateStrength = (rule, value, callback) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!value || value.length < 8) return callback()
  // 根据当前状态选择对应的界面或交互分支。
  if (!/[A-Z]/.test(value)) return callback(new Error(t('security.uppercaseRequired')))
  // 根据当前状态选择对应的界面或交互分支。
  if (!/[a-z]/.test(value)) return callback(new Error(t('security.lowercaseRequired')))
  // 根据当前状态选择对应的界面或交互分支。
  if (!/\d/.test(value)) return callback(new Error(t('security.numberRequired')))
  // 通过 callback 完成 ChangePasswordDialog 此阶段的边界操作
  callback()
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const rules = {
  old_password: [
    { required: true, message: () => t('security.currentRequired'), trigger: 'blur' },
  ],
  new_password: [
    { required: true, message: () => t('security.newRequired'), trigger: 'blur' },
    { min: 8, max: 128, message: () => t('security.length'), trigger: 'blur' },
    { validator: validateStrength, trigger: 'blur' },
  ],
  confirm_password: [
    { required: true, message: () => t('security.confirmRequired'), trigger: 'blur' },
    { validator: validateConfirm, trigger: 'blur' },
  ],
}

/** 重置表单 */
const resetForm = () => {
  // 同步 form.value 的阶段状态，使后续读取反映本次处理结果
  form.value = { old_password: '', new_password: '', confirm_password: '' }
  // 同步 strength.value 的阶段状态，使后续读取反映本次处理结果
  strength.value = 0
  // 根据当前状态选择对应的界面或交互分支。
  if (formRef.value) {
    // 通过 formRef.value.resetFields 完成 ChangePasswordDialog 此阶段的边界操作
    formRef.value.resetFields()
  }
}

/** 提交修改 */
const handleSubmit = async () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!formRef.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const valid = await formRef.value.validate().catch(() => false)
  // 根据当前状态选择对应的界面或交互分支。
  if (!valid) return

  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await changePassword({
      old_password: form.value.old_password,
      new_password: form.value.new_password,
    })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('security.changed'))
      // 执行外部调用或状态同步，并保持失败反馈可见。
      emit('update:modelValue', false)
      // 登出并跳转登录页
      await authStore.logout()
      // 执行外部调用或状态同步，并保持失败反馈可见。
      await router.push('/login')
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(res.message || t('security.changeFailed'))
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(getErrorMessage(error, t('security.changeFailed')))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.strength-bar {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 8px;
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 4px;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
}

/* 将下列呈现约束限定到 .strength-bar-inner，避免影响其他区域 */

.strength-bar-inner {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex: 1;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  height: 4px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--el-border-color-lighter);
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: 2px;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow: hidden;
}

/* 将下列呈现约束限定到 .strength-fill，避免影响其他区域 */

.strength-fill {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  height: 100%;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: 2px;
  /* 限定状态变化的视觉时序，保持交互反馈连贯 */
  transition: width 0.3s ease;
}

/* 将下列呈现约束限定到 .strength-weak .strength-fill, .strength-weak，避免影响其他区域 */

.strength-weak .strength-fill,
.strength-weak {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-color-danger);
}

/* 将下列呈现约束限定到 .strength-weak .strength-fill，避免影响其他区域 */

.strength-weak .strength-fill {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--el-color-danger);
}

/* 将下列呈现约束限定到 .strength-medium .strength-fill, .strength-medium，避免影响其他区域 */

.strength-medium .strength-fill,
.strength-medium {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-color-warning);
}

/* 将下列呈现约束限定到 .strength-medium .strength-fill，避免影响其他区域 */

.strength-medium .strength-fill {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--el-color-warning);
}

/* 将下列呈现约束限定到 .strength-strong .strength-fill, .strength-strong，避免影响其他区域 */

.strength-strong .strength-fill,
.strength-strong {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-color-success);
}

/* 将下列呈现约束限定到 .strength-strong .strength-fill，避免影响其他区域 */

.strength-strong .strength-fill {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--el-color-success);
}

/* 将下列呈现约束限定到 .strength-text，避免影响其他区域 */

.strength-text {
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 12px;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  white-space: nowrap;
}
</style>

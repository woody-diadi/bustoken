<template>
  <!--
    ============================================
    用户添加/编辑对话框组件
    ============================================
    功能：
       1. 支持添加用户和编辑用户两种模式
       2. 根据当前用户角色动态显示表单字段：
          - 系统管理员：可以看到"所属企业"选择
          - 企业主账号：自动继承企业，不显示企业选择
          - 部门主账号：不显示企业/部门选择
       3. 支持选择自定义角色（在系统角色下方显示）
       4. 用户名在编辑模式下禁用（不可更改）
    使用者：UserManagement.vue（用户管理页面）
  -->
  <el-dialog
    v-model="visible"
    :title="isEdit ? t('users.editTitle') : t('users.addTitle')"
    width="560px"
    :close-on-press-escape="true"
  >
    <!-- 按新增/编辑模式应用校验，禁用的用户名不阻止存量账号修改资料。 -->
    <el-form ref="userFormRef" :model="localForm" :rules="formRules" label-position="top" scroll-to-error @keydown.enter="handleFormEnter">
      <!-- 用户名：编辑模式下禁用（不允许修改用户名） -->
      <el-form-item :label="t('users.username')" prop="username">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 localForm.username --><el-input v-model="localForm.username" :disabled="isEdit" :placeholder="t('auth.usernamePlaceholder')" />
      </el-form-item>
      <!-- 员工工号 -->
      <el-form-item :label="t('users.employeeNo')">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 localForm.employee_no --><el-input v-model="localForm.employee_no" :placeholder="t('users.employeeNoPlaceholder')" />
      </el-form-item>
      <!-- 邮箱 -->
      <el-form-item :label="t('users.email')" prop="email">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 localForm.email --><el-input v-model="localForm.email" :placeholder="t('users.emailPlaceholder')" />
      </el-form-item>
      <!-- 密码：仅在添加模式显示（编辑模式不显示密码字段） -->
      <el-form-item :label="t('users.password')" prop="password" v-if="!isEdit">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 localForm.password --><el-input v-model="localForm.password" type="password" :placeholder="t('auth.passwordPlaceholder')" show-password />
      </el-form-item>
      <!-- 角色选择：包含系统角色和自定义角色 -->
      <el-form-item :label="t('users.role')" prop="role">
        <!-- 用 RoleSelect 组织此区域的内容层级与展示边界；绑定 localForm.role；处理 change 事件 --><RoleSelect v-model="localForm.role" :include="systemRoleValues" :placeholder="t('users.selectRole')" :clearable="false" @change="onRoleChange">
          <!-- 自定义角色分隔线 -->
          <el-option v-if="customRoleOptions.length" disabled :label="t('users.customRoles')" value="" />
          <!-- 自定义角色选项 -->
          <el-option v-for="r in customRoleOptions" :key="r.id" :label="r.name" :value="`__custom__${r.id}`" />
        </RoleSelect>
      </el-form-item>
      <!-- 所属企业：仅管理员在添加模式可见 -->
      <el-form-item :label="t('users.enterprise')" prop="enterprise_id" v-if="authStore.isAdmin && !isEdit">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 localForm.enterprise_id；处理 change 事件 --><LazyRemoteSelect
          key="user-create-enterprise"
          v-model="localForm.enterprise_id"
          :load-options="enterpriseOptionsLoader"
          :selected-options="enterpriseList"
          label-key="name"
          value-key="id"
          :placeholder="t('users.selectEnterprise')"
          class="full-width"
          @change="onEnterpriseChange"
        />
      </el-form-item>
      <!-- 所属企业（只读）：企业主账号添加用户时自动继承 -->
      <el-form-item :label="t('users.enterprise')" v-if="authStore.isEnterpriseOwner && !isEdit">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑 --><el-input :model-value="authStore.user?.enterprise_name || t('users.inheritedEnterprise')" disabled />
      </el-form-item>
      <!-- 所属部门：根据不同条件显示 -->
      <el-form-item :label="t('users.department')" prop="department_id" v-if="showDepartmentSelect && !isEdit">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 localForm.department_id --><LazyRemoteSelect
          :key="`user-create-department-${localForm.enterprise_id || 'none'}`"
          v-model="localForm.department_id"
          :load-options="departmentOptionsLoader"
          :selected-options="departmentList"
          label-key="name"
          value-key="id"
          :placeholder="t('users.selectDepartment')"
          class="full-width"
          :disabled="authStore.isAdmin && !localForm.enterprise_id && !isEdit"
        />
      </el-form-item>
      <!-- 编辑模式下的企业/部门选择 -->
      <template v-if="isEdit">
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-form-item :label="t('users.enterprise')" v-if="authStore.isAdmin">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 localForm.enterprise_id；处理 change 事件 --><LazyRemoteSelect
            key="user-edit-enterprise"
            v-model="localForm.enterprise_id"
            :load-options="enterpriseOptionsLoader"
            :selected-options="enterpriseList"
            label-key="name"
            value-key="id"
            :placeholder="t('users.selectEnterprise')"
            class="full-width"
            @change="onEnterpriseChange"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 authStore.isAdmin 时显示 --><el-form-item :label="t('users.department')" v-if="authStore.isAdmin">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 localForm.department_id --><LazyRemoteSelect
            :key="`user-edit-admin-department-${localForm.enterprise_id || 'none'}`"
            v-model="localForm.department_id"
            :load-options="departmentOptionsLoader"
            :selected-options="departmentList"
            label-key="name"
            value-key="id"
            :placeholder="t('users.selectDepartment')"
            class="full-width"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 authStore.isEnterpriseOwner 时显示 --><el-form-item :label="t('users.department')" v-if="authStore.isEnterpriseOwner">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 localForm.department_id --><LazyRemoteSelect
            :key="`user-edit-owner-department-${localForm.enterprise_id || 'none'}`"
            v-model="localForm.department_id"
            :load-options="departmentOptionsLoader"
            :selected-options="departmentList"
            label-key="name"
            value-key="id"
            :placeholder="t('users.selectDepartment')"
            class="full-width"
          />
        </el-form-item>
      </template>
      <!-- 岗位：选填 -->
      <el-form-item :label="t('users.position')">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 localForm.position --><el-input v-model="localForm.position" :placeholder="t('users.positionPlaceholder')" />
      </el-form-item>
      <!-- 用 div 组织此区域的内容层级与展示边界；在 canEditLimits 时显示 --><div v-if="canEditLimits" class="limit-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('users.requestsPerMinute')" prop="requests_per_minute">
          <!-- 与专用限流页一样保留原始输入，禁止把清空或非法值自动修正成合法限额。 -->
          <el-input
            v-model="localForm.requests_per_minute"
            inputmode="numeric"
            class="full-width"
          />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('users.maxConcurrency')" prop="max_concurrency">
          <!-- 并发上限交由共用规则校验；只有用户显式输入 0 才表示不限。 -->
          <el-input
            v-model="localForm.max_concurrency"
            inputmode="numeric"
            class="full-width"
          />
        </el-form-item>
      </div>
      <!-- 状态开关 -->
      <el-form-item :label="t('common.status')">
        <!-- 停用操作保留，启用状态增加仍由后端检查实时名额。 -->
        <el-switch :disabled="!localForm.is_active && !canEnable" v-model="localForm.is_active" :active-text="t('common.enable')" :inactive-text="t('common.disable')" />
      </el-form-item>
    </el-form>
    <!-- 对话框底部操作按钮 -->
    <template #footer>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <span class="dialog-footer">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="visible = false">{{ t('common.cancel') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="handleSave" :loading="submitting">{{ t('common.confirm') }}</el-button>
      </span>
    </template>
  </el-dialog>
</template>

<script setup>
/**
 * 用户添加/编辑对话框组件逻辑。
 *
 * 为什么自定义角色使用 "__custom__{id}" 这种格式？
 * 因为 el-select 的 value 类型需要统一为字符串，
 * 用特殊前缀可以区分系统角色和自定义角色，同时携带角色ID。
 * 提交时由父组件（UserManagement）解析。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed, watch } from 'vue'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/RoleSelect.vue 的正式接口，避免在本模块复制其实现
import RoleSelect from '../../components/common/RoleSelect.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/formEvents 的正式接口，避免在本模块复制其实现
import { createEnterSubmitHandler } from '../../utils/formEvents'
// 复用 ../../utils/roles 的正式接口，避免在本模块复制其实现
import { assignableRoleValues } from '../../utils/roles'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// ============================================================
// Props 定义
// ============================================================
const props = defineProps({
  modelValue: Boolean,                     // 对话框显示/隐藏状态
  userForm: { type: Object, required: true },  // 用户表单数据
  // 父页面提供动作可用性，不改变弹窗已有角色与资料字段权限。
  canEnable: { type: Boolean, default: true },
  isEdit: Boolean,                         // 是否为编辑模式
  authStore: { type: Object, required: true }, // 认证状态（用于角色判断）
  enterpriseList: { type: Array, default: () => [] },  // 企业列表
  departmentList: { type: Array, default: () => [] }, // 部门列表
  enterpriseLoader: { type: Function, default: null },
  departmentLoader: { type: Function, default: null },
  customRoleOptions: { type: Array, default: () => [] }, // 自定义角色列表
  showDepartmentSelect: Boolean,           // 是否显示部门选择
  canEditLimits: Boolean,                  // 员工账号不允许修改请求限制
  userRules: { type: Object, default: () => ({}) },  // 表单校验规则
  submitting: Boolean                      // 提交中 loading 状态
})

// ============================================================
// Emits 定义
// ============================================================
const emit = defineEmits(['update:modelValue', 'update:userForm', 'saved'])

// ============================================================
// 本地表单副本（避免直接修改props）
// ============================================================
// 编辑接口不修改用户名；只排除其创建规则，其余字段继续校验且不改写父组件规则。
const formRules = computed(() => props.isEdit ? { ...props.userRules, username: [] } : props.userRules)
// 将 localForm 纳入响应式状态，使界面跟随其变化更新
const localForm = ref({ ...props.userForm })
// 初始化或更新当前状态，供后续渲染和交互使用。
const systemRoleValues = computed(() => assignableRoleValues(props.authStore))

// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseOptionsLoader = async (params) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (props.enterpriseLoader) return props.enterpriseLoader(params)
  // 结束当前分支并向调用方传递结果或错误。
  return { items: props.enterpriseList, total: props.enterpriseList.length }
}

/** 处理 departmentOptionsLoader 相关的页面状态与交互。 */
const departmentOptionsLoader = async (params) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (props.departmentLoader) return props.departmentLoader(params)
  // 结束当前分支并向调用方传递结果或错误。
  return { items: props.departmentList, total: props.departmentList.length }
}

// 只从父组件同步表单快照。
//
// 这里不能再同时 deep-watch localForm 并在每次变化时回写 props：
// 父组件收到 update:userForm 后会替换对象，进而触发本监听器再次替换
// localForm，最终形成递归更新，表现为点击“编辑”后弹窗不显示或无法操作。
watch(() => props.userForm, (newVal) => {
  // 同步 localForm.value 的阶段状态，使后续读取反映本次处理结果
  localForm.value = { ...newVal }
}, { deep: true })

// 初始化或更新当前状态，供后续渲染和交互使用。
const emitFormUpdate = () => emit('update:userForm', { ...localForm.value })

// ============================================================
// 计算属性
// ============================================================
// 对话框可见性的双向绑定
const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

// ============================================================
// 响应式状态
// ============================================================
// 表单实例引用
const userFormRef = ref(null)

// ============================================================
// 工具方法
// ============================================================

/**
 * 判断角色是否需要部门选择。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const needsDepartment = (role) => role === 'department_admin' || role === 'employee'

// ============================================================
// 事件处理
// ============================================================

/**
 * 角色变更处理。
 * 选择自定义角色时：将 role 设为 employee，同时记录 custom_role_id。
 * 选择系统角色时：清除 custom_role_id，根据角色类型决定是否清空部门。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const onRoleChange = (role) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (role && role.startsWith('__custom__')) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const id = parseInt(role.replace('__custom__', ''))
    // 同步 localForm.value.custom_role_id 的阶段状态，使后续读取反映本次处理结果
    localForm.value.custom_role_id = id
    // 同步 localForm.value.role 的阶段状态，使后续读取反映本次处理结果
    localForm.value.role = 'employee'
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 同步 localForm.value.custom_role_id 的阶段状态，使后续读取反映本次处理结果
    localForm.value.custom_role_id = null
    // 根据当前状态选择对应的界面或交互分支。
    if (props.authStore.isAdmin && !props.isEdit && needsDepartment(role)) return
    // 根据当前状态选择对应的界面或交互分支。
    if (!needsDepartment(role)) localForm.value.department_id = null
  }
  // 通过 emitFormUpdate 完成 UserDialog 此阶段的边界操作
  emitFormUpdate()
}

/**
 * 企业变更处理：清空部门选择；部门选项由懒加载组件按需获取。
 * 因为不同的企业有不同的部门结构。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const onEnterpriseChange = (enterpriseId) => {
  // 同步 localForm.value.department_id 的阶段状态，使后续读取反映本次处理结果
  localForm.value.department_id = null
  // 根据当前状态选择对应的界面或交互分支。
  if (props.departmentList.length) {
    // 通过 props.departmentList.splice 完成 UserDialog 此阶段的边界操作
    props.departmentList.splice(0, props.departmentList.length)
  }
  // 通过 emitFormUpdate 完成 UserDialog 此阶段的边界操作
  emitFormUpdate()
}

/**
 * 保存操作：先执行表单校验，通过后 emit 'saved' 事件。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const handleSave = async () => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 userFormRef.value.validate 完成 UserDialog 此阶段的边界操作
    await userFormRef.value.validate()
    // 通过 emitFormUpdate 完成 UserDialog 此阶段的边界操作
    emitFormUpdate()
    // 执行外部调用或状态同步，并保持失败反馈可见。
    emit('saved')
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {}
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const handleFormEnter = createEnterSubmitHandler(handleSave)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.limit-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: var(--space-md); }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 640px) { /* 将下列呈现约束限定到 .limit-grid，避免影响其他区域 */ .limit-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 0; } }
</style>

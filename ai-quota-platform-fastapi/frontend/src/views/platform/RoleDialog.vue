<template>
  <!--
    ============================================
    角色添加/编辑对话框组件
    ============================================
    功能：
       1. 创建和编辑自定义角色（系统默认角色不可编辑）
       2. 权限配置采用自动生成的菜单/功能分组复选框
       3. 创建者只能分配自身拥有的权限（受 creatorMaxPermissions 限制）
       4. 系统管理员可以设置角色所属企业
    使用者：Roles.vue（角色管理页面）
  -->
  <el-dialog
    v-model="visible"
    :title="isEdit ? t('roleManagement.editTitle') : t('roleManagement.createTitle')"
    width="750px"
    :close-on-press-escape="true"
  >
    <!-- 角色表单 -->
    <el-form ref="roleFormRef" :model="roleForm" :rules="roleRules" label-position="top" scroll-to-error @keydown.enter="handleFormEnter">
      <!-- 角色名称：必填，不超过64字符 -->
      <el-form-item :label="t('roleManagement.name')" prop="name">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 roleForm.name --><el-input v-model="roleForm.name" />
      </el-form-item>
      <!-- 角色代码：编辑模式下禁用（代码不可变更），不填则后端自动生成 -->
      <el-form-item :label="t('roleManagement.code')" prop="code">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 roleForm.code --><el-input v-model="roleForm.code" :placeholder="t('roleManagement.codePlaceholder')" :disabled="isEdit" />
      </el-form-item>
      <!-- 描述：选填 -->
      <el-form-item :label="t('roleManagement.description')">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 roleForm.description --><el-input v-model="roleForm.description" type="textarea" :placeholder="t('roleManagement.descriptionPlaceholder')" />
      </el-form-item>
      <!-- 所属企业：仅系统管理员可见，不选则创建全局角色 -->
      <el-form-item :label="t('roleManagement.enterprise')" v-if="isAdmin">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 roleForm.enterprise_id --><LazyRemoteSelect v-model="roleForm.enterprise_id" :load-options="enterpriseOptionsLoader" :selected-options="enterpriseOptions" label-key="name" value-key="id" :placeholder="t('roleManagement.enterprisePlaceholder')" class="full-width" />
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="helper-text">{{ t('roleManagement.enterpriseHelper') }}</div>
      </el-form-item>
      <!-- 权限配置区域：展示导航菜单和后端已注册功能自动生成的权限 -->
      <el-form-item :label="t('roleManagement.permissionConfig')">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="perm-scroll">
          <!-- 复选框组：所有权限按模块分组布局 -->
          <el-checkbox-group v-model="roleForm.permissions">
            <!-- 使用接口资源和动作的业务名称，原权限编码不变，语言切换实时生效。 -->
            <div v-for="group in displayPermissionGroups" :key="group.module" class="perm-group">
              <!-- 模块标题：带图标显示 -->
              <div class="perm-group-title">
                <!-- 提供与此操作或状态对应的图形提示 --><el-icon class="mr-4"><!-- 用 component 组织此区域的内容层级与展示边界 --><component :is="iconMap[group.icon] || Key" /></el-icon>
                {{ group.label }}
              </div>
              <!-- 模块内权限复选框：创建者没有的权限会被禁用 -->
              <el-checkbox
                v-for="perm in group.children"
                :key="perm.key"
                :value="perm.key"
                :disabled="!creatorMaxPermissions.includes(perm.key)"
                class="checkbox-item"
              >
                <!-- 编码及真实方法/路径区分同名操作，说明不使用冗长英文实现文档。 -->
                <span class="permission-copy" :title="perm.description || perm.label">
                  <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ perm.label }}</span>
                  <!-- 用 small 组织此区域的内容层级与展示边界；在 perm.description 时显示 --><small v-if="perm.description">{{ perm.description }}</small>
                  <!-- 用 code 组织此区域的内容层级与展示边界 --><code>{{ perm.key }}</code>
                  <!-- 用 small 组织此区域的内容层级与展示边界；在 perm.path 时显示 --><small v-if="perm.path">{{ perm.method }} {{ perm.path }}</small>
                </span>
              </el-checkbox>
            </div>
          </el-checkbox-group>
        </div>
      </el-form-item>
      <!-- 状态开关 -->
      <el-form-item :label="t('common.status')">
        <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 roleForm.is_active --><el-switch v-model="roleForm.is_active" :active-text="t('common.enable')" :inactive-text="t('common.disable')" />
      </el-form-item>
    </el-form>
    <!-- 对话框底部操作按钮 -->
    <template #footer>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <span class="dialog-footer">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="visible = false">{{ t('common.cancel') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="submitRole" :loading="submitting">{{ t('common.confirm') }}</el-button>
      </span>
    </template>
  </el-dialog>
</template>

<script setup>
/**
 * 角色添加/编辑对话框组件逻辑。
 *
 * 为什么权限用复选框组而不是树形控件？
 * 因为权限结构简单（只有两级：模块→操作），复选框分组更直观易用。
 *
 * 为什么创建者权限需要限制（creatorMaxPermissions）？
 * 这是权限安全的关键设计——用户不能授予他人自己没有的权限，
 * 防止低权限用户创建比自己权限更高的角色（权限提升攻击）。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Connection, User, Coin, Document, List, SetUp, OfficeBuilding, Tickets, Bell, Tools, Key } from '@element-plus/icons-vue'
// 复用 ../../utils/request 的正式接口，避免在本模块复制其实现
import request from '../../utils/request'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/formEvents 的正式接口，避免在本模块复制其实现
import { createEnterSubmitHandler } from '../../utils/formEvents'
// 权限仅改变展示，不改选择值或可授予权限集合。
import { permissionDisplay, permissionGroupLabel } from '../../utils/permissionDisplay.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t, locale } = useI18n()

// ============================================================
// 图标映射表：将字符串图标名映射到 Element Plus 图标组件
// ============================================================
const iconMap = { Connection, User, Coin, Document, List, SetUp, OfficeBuilding, Tickets, Bell, Tools, Key }

// ============================================================
// Props 定义
// ============================================================
const props = defineProps({
  modelValue: Boolean,                 // 对话框显示/隐藏状态
  roleForm: Object,                    // 角色表单数据
  isEdit: Boolean,                     // 是否为编辑模式
  permissionOptions: Array,            // 权限列表（分组结构）
  creatorMaxPermissions: Array,        // 当前用户拥有的最大权限集合
  enterpriseOptions: { type: Array, default: () => [] },                // 当前已选企业选项
  enterpriseLoader: { type: Function, default: null },
  isAdmin: Boolean                     // 当前用户是否为系统管理员
})

// 从响应式语言与目录生成展示对象，避免修改父组件缓存的权限原始数据。
const displayPermissionGroups = computed(() => (props.permissionOptions || []).map(group => ({
  ...group,
  // 模块标签也遵循当前语言，避免中文条目仍挂在英文 docstring 分组下。
  label: permissionGroupLabel(group.label, locale.value),
  children: group.children.map(permission => permissionDisplay(permission, group.label, locale.value))
})))

/** 处理 enterpriseOptionsLoader 相关的页面状态与交互。 */
const enterpriseOptionsLoader = async (params) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (props.enterpriseLoader) return props.enterpriseLoader(params)
  // 结束当前分支并向调用方传递结果或错误。
  return { items: props.enterpriseOptions, total: props.enterpriseOptions.length }
}

// ============================================================
// Emits 定义
// ============================================================
const emit = defineEmits(['update:modelValue', 'saved'])

// ============================================================
// 计算属性
// ============================================================
// 对话框可见性的双向绑定
const visible = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

// ============================================================
// 响应式状态
// ============================================================
const submitting = ref(false)   // 提交中 loading 状态
// 初始化或更新当前状态，供后续渲染和交互使用。
const roleFormRef = ref(null)   // 表单实例引用

// ============================================================
// 表单校验规则
// ============================================================
const roleRules = {
  name: [
    { required: true, message: () => t('roleManagement.roleNameRequired'), trigger: 'blur' },
    { max: 64, message: () => t('roleManagement.roleNameLength'), trigger: 'blur' }
  ]
}

// ============================================================
// 方法
// ============================================================

/**
 * 提交角色数据。
 * 流程：
 *   1. 表单校验
 *   2. 构造请求数据（根据角色类型选择是否包含企业ID）
 *   3. 根据 isEdit 决定 PUT 或 POST
 *   4. 成功后通知父组件刷新列表
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const submitRole = async () => {
  // 表单校验
  const valid = await roleFormRef.value?.validate().catch(() => false)
  // 根据当前状态选择对应的界面或交互分支。
  if (!valid) return

  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 构造提交数据
    const data = {
      name: props.roleForm.name,
      description: props.roleForm.description !== null ? props.roleForm.description : '',
      permissions: props.roleForm.permissions,
      is_active: props.roleForm.is_active
    }
    // 只有管理员可以设置企业归属
    if (props.isAdmin) {
      // 同步 data.enterprise_id 的阶段状态，使后续读取反映本次处理结果
      data.enterprise_id = props.roleForm.enterprise_id || null
    }
    // 新增模式且填了代码才传（不填则后端自动生成）
    if (!props.isEdit && props.roleForm.code) {
      // 同步 data.code 的阶段状态，使后续读取反映本次处理结果
      data.code = props.roleForm.code
    }

    // 初始化或更新当前状态，供后续渲染和交互使用。
    let res
    // 根据当前状态选择对应的界面或交互分支。
    if (props.isEdit) {
      // 同步 res 的阶段状态，使后续读取反映本次处理结果
      res = await request.put(`/roles/${props.roleForm.id}`, data)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 同步 res 的阶段状态，使后续读取反映本次处理结果
      res = await request.post('/roles', data)
    }

    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(props.isEdit ? t('roleManagement.updated') : t('roleManagement.created'))
      // 同步 visible.value 的阶段状态，使后续读取反映本次处理结果
      visible.value = false
      // 执行外部调用或状态同步，并保持失败反馈可见。
      emit('saved')
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(res.message || t('common.requestFailed'))
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(t('common.requestFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
    submitting.value = false
  }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const handleFormEnter = createEnterSubmitHandler(submitRole)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.helper-text { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 4px; }
/* 将下列呈现约束限定到 .perm-scroll，避免影响其他区域 */
.perm-scroll { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-height: 400px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-y: auto; }
/* 将下列呈现约束限定到 .perm-group，避免影响其他区域 */
.perm-group { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 10px 14px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-light); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 6px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg-soft); }
/* 将下列呈现约束限定到 .perm-group-title，避免影响其他区域 */
.perm-group-title { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: bold; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 8px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 14px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-primary); }
/* 将下列呈现约束限定到 .mr-4，避免影响其他区域 */
.mr-4 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-right: 4px; }
/* 将下列呈现约束限定到 .checkbox-item，避免影响其他区域 */
.checkbox-item { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-right: 18px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 2px; }
/* 多行业务说明与可复制编码保持在同一复选框内，不裁掉长路径。 */
.checkbox-item { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: auto; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: flex-start; }
/* 将下列呈现约束限定到 .checkbox-item :deep(.el-checkbox__label)，避免影响其他区域 */
.checkbox-item :deep(.el-checkbox__label) { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: normal; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 将下列呈现约束限定到 .permission-copy，避免影响其他区域 */
.permission-copy { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 3px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 .permission-copy small, .permission-copy code，避免影响其他区域 */
.permission-copy small, .permission-copy code { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
</style>

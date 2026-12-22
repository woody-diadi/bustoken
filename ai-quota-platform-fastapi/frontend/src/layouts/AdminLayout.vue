<template>
  <!--
    ============================================
    后台管理主布局组件 — 登录后的主界面框架
    ============================================
    功能：
       1. 左右布局：左侧侧边栏 + 右侧内容区
       2. 顶部栏：折叠按钮、面包屑、角色标签、用户信息下拉菜单
       3. 个人信息弹窗：查看当前用户的详细信息
       4. 退出登录功能
    使用者：所有登录用户，通过 router/index.js 的路由配置自动加载
  -->
  <!-- 主导航容器：侧边栏 + 右侧主体 -->
  <el-container class="layout-container">
    <!-- 左侧侧边栏：导航菜单 -->
    <Sidebar
      :is-collapse="isCollapse"
      @select="handleMenuSelect"
      @toggle-collapse="isCollapse = !isCollapse"
    />

    <!-- 右侧容器：顶栏 + 内容区 -->
    <el-container>
      <!-- 顶部栏区域 -->
      <el-header class="header">
        <!-- 左侧：折叠按钮 + 面包屑导航 -->
        <div class="header-left">
          <!-- 折叠按钮 -->
          <el-icon
            class="collapse-btn"
            @click="isCollapse = !isCollapse"
            :size="20"
          >
            <!-- 用 Fold 组织此区域的内容层级与展示边界；在 !isCollapse 时显示 --><Fold v-if="!isCollapse" />
            <!-- 用 Expand 组织此区域的内容层级与展示边界 --><Expand v-else />
          </el-icon>

          <!-- 面包屑导航：显示当前位置 -->
          <el-breadcrumb separator="/">
            <!-- 用 el-breadcrumb-item 组织此区域的内容层级与展示边界 --><el-breadcrumb-item :to="{ path: '/dashboard' }">{{ t('common.home') }}</el-breadcrumb-item>
            <!-- 用 el-breadcrumb-item 组织此区域的内容层级与展示边界 --><el-breadcrumb-item>{{ currentPageTitle }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <!-- 右侧：语言切换 + 主题切换 + 角色标签 + 企业名称 + 用户下拉菜单 -->
        <div class="header-right">
          <!-- 用 el-popover 组织此区域的内容层级与展示边界；处理 show 事件 --><el-popover placement="bottom-end" :width="380" trigger="click" @show="loadAlertInbox">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #reference>
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-badge :value="alertUnread" :hidden="!alertUnread" :max="99" class="alert-badge">
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button :icon="Bell" circle text :aria-label="t('enterpriseAlerting.inbox.title')" />
              </el-badge>
            </template>
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="alert-inbox-heading">
              <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('enterpriseAlerting.inbox.title') }}</strong>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text size="small" :loading="alertInboxLoading" @click="loadAlertInbox">{{ t('enterpriseAlerting.actions.refresh') }}</el-button>
            </div>
            <!-- 用 el-scrollbar 组织此区域的内容层级与展示边界 --><el-scrollbar max-height="360px">
              <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !alertInbox.length && !alertInboxLoading 时显示 --><el-empty v-if="!alertInbox.length && !alertInboxLoading" :description="t('enterpriseAlerting.inbox.empty')" :image-size="64" />
              <!-- 提供原生操作入口，事件与可用状态由此处声明；按 item in alertInbox 重复渲染；处理 click 事件 --><button
                v-for="item in alertInbox"
                :key="item.id"
                type="button"
                :class="['alert-inbox-item', { unread: !item.is_read }]"
                @click="readAlertInboxItem(item)"
              >
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="alert-inbox-title">{{ item.title }}</span>
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="alert-inbox-message">{{ item.message }}</span>
                <!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="item.created_at" />
              </button>
            </el-scrollbar>
          </el-popover>

          <!-- 语言切换 -->
          <LanguageSwitcher />

          <!-- 主题切换按钮：深色/浅色模式切换 -->
          <el-icon class="theme-toggle" @click="themeStore.toggleTheme()" :size="18">
            <!-- 用 Moon 组织此区域的内容层级与展示边界；在 !themeStore.isDark 时显示 --><Moon v-if="!themeStore.isDark" />
            <!-- 用 Sunny 组织此区域的内容层级与展示边界 --><Sunny v-else />
          </el-icon>

          <!-- 角色标签：根据角色显示不同颜色 -->
          <RoleTag :role="authStore.role" size="small" class="mr-12" />

          <!-- 企业名称标签（如有） -->
          <el-tag v-if="authStore.enterpriseName" type="info" size="small" class="mr-12">
            {{ authStore.enterpriseName }}
          </el-tag>

          <!-- 用户信息下拉菜单 -->
          <el-dropdown trigger="click" @command="handleCommand">
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="user-info">
              <!-- 提供与此操作或状态对应的图形提示 --><el-icon :size="18"><!-- 用 UserFilled 组织此区域的内容层级与展示边界 --><UserFilled /></el-icon>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="username">{{ authStore.username }}</span>
              <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 ArrowDown 组织此区域的内容层级与展示边界 --><ArrowDown /></el-icon>
            </span>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #dropdown>
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-dropdown-menu>
                <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界 --><el-dropdown-item command="profile">
                  <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 User 组织此区域的内容层级与展示边界 --><User /></el-icon>{{ t('common.profile') }}
                </el-dropdown-item>
                <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界 --><el-dropdown-item command="changePassword">
                  <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 Lock 组织此区域的内容层级与展示边界 --><Lock /></el-icon>{{ t('common.changePassword') }}
                </el-dropdown-item>
                <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界 --><el-dropdown-item command="twoFactor">{{ t('auth.twoFactor.title') }}</el-dropdown-item>
                <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界 --><el-dropdown-item divided command="logout">
                  <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 SwitchButton 组织此区域的内容层级与展示边界 --><SwitchButton /></el-icon>{{ t('common.logout') }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <!-- 主内容区域：渲染子路由组件 -->
      <el-main class="main-content">
      <!-- 仅管理员观察全局部署状态，所有后台子页面保留授权恢复入口。 -->
      <LicensingLifecycleNotice v-if="authStore.isAdmin" :status="licensingStatus"
        :unavailable="licensingUnavailable" :now="licensingNow" @refresh="refreshLicensingLifecycle" />
        <!-- 用 ContextNavigation 组织此区域的内容层级与展示边界 --><ContextNavigation />
        <!-- Recommend voluntary enrollment for unbound accounts of every role. -->
        <TwoFactorRecommendation @setup="twoFactorDialogVisible = true" />
        <!-- 在当前路由出口挂载对应页面，由路由统一管理切换 --><router-view />
      </el-main>
    </el-container>
  </el-container>

  <!-- 个人信息弹窗：查看当前用户详细信息 -->
  <el-dialog
    v-model="profileDialogVisible"
    :title="t('common.profile')"
    width="500px"
  >
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="1" border>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="用户ID">{{ userProfile.id }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="用户名">{{ userProfile.username }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="邮箱">{{ userProfile.email || '未设置' }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="角色">
        <!-- 用 RoleTag 组织此区域的内容层级与展示边界 --><RoleTag :role="userProfile.role" />
      </el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="所属企业">
        {{ userProfile.enterprise_name || '系统级' }}
      </el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="注册时间"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="userProfile.created_at" /></el-descriptions-item>
    </el-descriptions>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <span class="dialog-footer">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="profileDialogVisible = false">{{ t('common.close') }}</el-button>
      </span>
    </template>
  </el-dialog>

  <!-- 修改密码弹窗 -->
  <ChangePasswordDialog v-model="changePasswordDialogVisible" />
  <!-- 用 TwoFactorSettingsDialog 组织此区域的内容层级与展示边界；绑定 twoFactorDialogVisible --><TwoFactorSettingsDialog v-model="twoFactorDialogVisible" />
</template>

<script setup>
// 复用 ../components/common/ContextNavigation.vue 的正式接口，避免在本模块复制其实现
import ContextNavigation from '../components/common/ContextNavigation.vue'
/**
 * 后台管理主布局组件逻辑。
 *
 * 为什么在布局组件中处理退出登录和个人信息？
 * 因为这些功能属于全局性操作，放在布局组件中所有子页面都可以共享，
 * 无需在每个页面组件中重复实现。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref, computed, onMounted, provide, watch } from 'vue'
// 复用 ../components/TwoFactorSettingsDialog.vue 的正式接口，避免在本模块复制其实现
import TwoFactorSettingsDialog from '../components/TwoFactorSettingsDialog.vue'
// The enrollment advice reuses the existing dialog and introduces no route or permission gate.
import TwoFactorRecommendation from '../components/TwoFactorRecommendation.vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Bell } from '@element-plus/icons-vue'
// 复用 ../api/alerts 的正式接口，避免在本模块复制其实现
import { enterpriseAlerts } from '../api/alerts'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../stores/theme 的正式接口，避免在本模块复制其实现
import { useThemeStore } from '../stores/theme'
// 复用 ../utils/request 的正式接口，避免在本模块复制其实现
import request from '../utils/request'
// 复用 ./Sidebar.vue 的正式接口，避免在本模块复制其实现
import Sidebar from './Sidebar.vue'
// 复用 ../components/ChangePasswordDialog.vue 的正式接口，避免在本模块复制其实现
import ChangePasswordDialog from '../components/ChangePasswordDialog.vue'
// 复用 ../components/LanguageSwitcher.vue 的正式接口，避免在本模块复制其实现
import LanguageSwitcher from '../components/LanguageSwitcher.vue'
// 复用 ../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../components/common/DateTimeText.vue'
// 复用 ../components/common/RoleTag.vue 的正式接口，避免在本模块复制其实现
import RoleTag from '../components/common/RoleTag.vue'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'
// 授权提醒在公共布局观察，成功导入新授权后无需等待下一次轮询。
import LicensingLifecycleNotice from '../components/LicensingLifecycleNotice.vue'
// 复用 ../composables/useLicensingLifecycle.js 的正式接口，避免在本模块复制其实现
import { useLicensingLifecycle } from '../composables/useLicensingLifecycle.js'

// ============================================================
// 路由和状态仓库实例
// ============================================================
const route = useRoute()
// 初始化或更新当前状态，供后续渲染和交互使用。
const router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const themeStore = useThemeStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()

// 仅提供本布局的刷新函数，账号切换由观察器同步撤销旧状态。
const { status: licensingStatus, unavailable: licensingUnavailable, now: licensingNow,
  refresh: refreshLicensingLifecycle } = useLicensingLifecycle()
// 通过 provide 完成 AdminLayout 此阶段的边界操作
provide('refreshLicensingLifecycle', refreshLicensingLifecycle)
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => route.fullPath, () => { void refreshLicensingLifecycle() })

// ============================================================
// 响应式状态
// ============================================================
// 侧边栏折叠状态：默认展开
const isCollapse = ref(Boolean(globalThis.matchMedia?.('(max-width: 768px)')?.matches))

// 个人信息弹窗相关
const profileDialogVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const userProfile = ref({ id: '', username: '', email: '', role: '', enterprise_id: null, enterprise_name: '', created_at: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const changePasswordDialogVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const twoFactorDialogVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const alertInbox = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const alertUnread = ref(0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const alertInboxLoading = ref(false)

// ============================================================
// 计算属性
// ============================================================

/**
 * 当前页面标题：从路由元信息中获取
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentPageTitle = computed(() => route.meta.titleKey ? t(route.meta.titleKey) : (route.meta.title || t('common.home')))

// ============================================================
// 方法
// ============================================================

/**
 * 菜单选择处理：跳转到对应路由。
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const handleMenuSelect = (index) => {
  // 执行外部调用或状态同步，并保持失败反馈可见。
  router.push(index)
}

/**
 * 处理下拉菜单命令。
 * - logout: 弹出确认框，确认后清除登录状态并跳转到登录页
 * - profile: 显示个人信息弹窗并获取用户信息
 */
// 定义 handleCommand 的前端行为与交互边界。
async function handleCommand(command) {
  // 根据当前状态选择对应的界面或交互分支。
  if (command === 'logout') {
    // 统一处理异步操作失败和资源收尾。
    try {
      // 通过 ElMessageBox.confirm 展示该操作的反馈信息
      await ElMessageBox.confirm(t('common.logoutConfirm'), t('common.hint'), { confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel'), type: 'warning' })
      // 通过 authStore.logout 完成 AdminLayout 此阶段的边界操作
      if (!await authStore.logout()) ElMessage.warning(t('common.logoutUnconfirmed'))
      // 执行外部调用或状态同步，并保持失败反馈可见。
      await router.push('/login')
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 用户取消确认，或登出/跳转失败时保持当前页面
    }
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else if (command === 'profile') { profileDialogVisible.value = true; fetchUserProfile() }
  // 根据当前状态选择对应的界面或交互分支。
  else if (command === 'changePassword') { changePasswordDialogVisible.value = true }
  // 根据当前状态选择对应的界面或交互分支。
  else if (command === 'twoFactor') { twoFactorDialogVisible.value = true }
}

/**
 * 获取当前用户的个人信息。
 * GET /api/v1/auth/profile
 */
// 初始化或更新当前状态，供后续渲染和交互使用。
const fetchUserProfile = async () => {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await request.get('/auth/profile')
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 userProfile.value 的阶段状态，使后续读取反映本次处理结果
      userProfile.value = res.data
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { console.error('获取个人信息失败:', error) }
}

/** 处理 loadAlertInbox 相关的页面状态与交互。 */
async function loadAlertInbox() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!authStore.enterpriseId) {
    // 同步 alertInbox.value 的阶段状态，使后续读取反映本次处理结果
    alertInbox.value = []
    // 同步 alertUnread.value 的阶段状态，使后续读取反映本次处理结果
    alertUnread.value = 0
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 alertInboxLoading.value 的阶段状态，使后续读取反映本次处理结果
  alertInboxLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const payload = await enterpriseAlerts.inbox({ per_page: 20 })
    // 同步 alertInbox.value 的阶段状态，使后续读取反映本次处理结果
    alertInbox.value = payload.items || []
    // 同步 alertUnread.value 的阶段状态，使后续读取反映本次处理结果
    alertUnread.value = Number(payload.unread || 0)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 同步 alertInbox.value 的阶段状态，使后续读取反映本次处理结果
    alertInbox.value = []
    // 同步 alertUnread.value 的阶段状态，使后续读取反映本次处理结果
    alertUnread.value = 0
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 alertInboxLoading.value 的阶段状态，使后续读取反映本次处理结果
    alertInboxLoading.value = false
  }
}

/** 处理 readAlertInboxItem 相关的页面状态与交互。 */
async function readAlertInboxItem(item) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!item.is_read) {
    // 通过 enterpriseAlerts.markInboxRead 完成 AdminLayout 此阶段的边界操作
    await enterpriseAlerts.markInboxRead(item.id)
    // 同步 item.is_read 的阶段状态，使后续读取反映本次处理结果
    item.is_read = true
    // 同步 alertUnread.value 的阶段状态，使后续读取反映本次处理结果
    alertUnread.value = Math.max(0, alertUnread.value - 1)
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (authStore.role !== 'employee') await router.push('/alert-settings')
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAlertInbox)

</script>

<style scoped>
/* 将下列呈现约束限定到 .layout-container，避免影响其他区域 */
.layout-container { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 100vh; }
/* 将下列呈现约束限定到 .header，避免影响其他区域 */
.header { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-header-bg); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-bottom: 1px solid var(--app-header-border); /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 0 20px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 60px; }
/* 将下列呈现约束限定到 .header-left，避免影响其他区域 */
.header-left { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; }
/* 将下列呈现约束限定到 .collapse-btn，避免影响其他区域 */
.collapse-btn { /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .collapse-btn:hover，避免影响其他区域 */
.collapse-btn:hover { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-sidebar-active); }
/* 将下列呈现约束限定到 .header-right，避免影响其他区域 */
.header-right { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .user-info，避免影响其他区域 */
.user-info { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 6px; /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .user-info:hover，避免影响其他区域 */
.user-info:hover { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-sidebar-active); }
/* 将下列呈现约束限定到 .username，避免影响其他区域 */
.username { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 14px; }
/* 将下列呈现约束限定到 .main-content，避免影响其他区域 */
.main-content { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-content-bg); /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 20px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-y: auto; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 固定此区域的 box-sizing 呈现规则，保持组件样式契约一致 */ box-sizing: border-box; }
/* 将下列呈现约束限定到 .mr-12，避免影响其他区域 */
.mr-12 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-right: 12px; }
/* 将下列呈现约束限定到 .theme-toggle，避免影响其他区域 */
.theme-toggle { /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-right: 12px; /* 限定状态变化的视觉时序，保持交互反馈连贯 */ transition: color 0.3s; }
/* 将下列呈现约束限定到 .theme-toggle:hover，避免影响其他区域 */
.theme-toggle:hover { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-sidebar-active); }
/* 将下列呈现约束限定到 .alert-badge，避免影响其他区域 */
.alert-badge { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-right: 12px; }
/* 将下列呈现约束限定到 .alert-inbox-heading，避免影响其他区域 */
.alert-inbox-heading { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 8px; }
/* 将下列呈现约束限定到 .alert-inbox-item，避免影响其他区域 */
.alert-inbox-item { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-direction: column; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 4px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 10px 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-bottom: 1px solid var(--app-header-border); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: transparent; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ text-align: left; /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; }
/* 将下列呈现约束限定到 .alert-inbox-item:hover，避免影响其他区域 */
.alert-inbox-item:hover { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-fill-color-light); }
/* 将下列呈现约束限定到 .alert-inbox-item.unread，避免影响其他区域 */
.alert-inbox-item.unread { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-color-primary-light-9); }
/* 将下列呈现约束限定到 .alert-inbox-title，避免影响其他区域 */
.alert-inbox-title { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-primary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .alert-inbox-message，避免影响其他区域 */
.alert-inbox-message { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow: hidden; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ text-overflow: ellipsis; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: nowrap; }

/* 响应式适配 */
@media (max-width: 768px) {
  /* 将下列呈现约束限定到 .header，避免影响其他区域 */
  .header {
    /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
    padding: 0 12px;
  }

  /* 将下列呈现约束限定到 .header-left .el-breadcrumb，避免影响其他区域 */

  .header-left .el-breadcrumb {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    display: none;
  }

  /* 将下列呈现约束限定到 .main-content，避免影响其他区域 */

  .main-content {
    /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
    padding: 12px;
  }

  /* 将下列呈现约束限定到 .mr-12，避免影响其他区域 */

  .mr-12 {
    /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
    margin-right: 6px;
  }
}

/* 把下列样式限定在 @media 声明的作用范围内 */

@media (max-width: 480px) {
  /* Keep all shell controls reachable above a narrow billing form without widening the document. */
  .header { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: auto; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 60px; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; }
  /* 窄屏头部操作区允许收缩与换行，计费表单不能使账户控件超出视口。 */
  .header-right {
    /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
    gap: 4px;
    /* 约束元素尺寸，使此区域遵守容器的空间分配 */
    min-width: 0;
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    flex-wrap: wrap;
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    justify-content: flex-end;
  }

  /* 将下列呈现约束限定到 .user-info .username，避免影响其他区域 */

  .user-info .username {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    display: none;
  }
}
</style>

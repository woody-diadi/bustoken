<template>
  <!--
    ============================================
    登录页面
    ============================================
    功能：
       1. 企业风格 AI 主题登录界面
       2. 用户名密码表单 + 表单校验
       3. 回车提交登录（@keyup.enter）
       4. 登录 loading 状态显示
       5. 底部展示测试账号信息，方便开发和演示
    使用者：所有未登录用户（路由守卫会自动将未认证用户重定向到此页）
  -->
  <!-- 整个登录页面的外层容器，用于控制全屏居中布局 -->
  <main class="login-page" :style="loginPageStyle">
    <!-- 渐变背景容器 -->
    <div class="login-container">
      <!-- 白色卡片区域，包含所有登录元素 -->
      <div class="login-card">
        <!-- 页面头部：Logo + 标题 + 副标题 -->
        <div class="login-header">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="logo">
            <!-- 用 img 组织此区域的内容层级与展示边界；在 brand.logo_url 时显示 --><img v-if="brand.logo_url" :src="brand.logo_url" :alt="brand.display_name" />
            <!-- 提供与此操作或状态对应的图形提示 --><el-icon v-else :size="40" color="var(--brand-primary)"><!-- 用 Cpu 组织此区域的内容层级与展示边界 --><Cpu /></el-icon>
          </div>
          <!-- 主标题 -->
          <h1>{{ brand.display_name || t('auth.platformTitle') }}</h1>
          <!-- 副标题，说明平台核心能力 -->
          <p class="subtitle">{{ brand.login_tagline || t('auth.platformSubtitle') }}</p>
        </div>

        <!-- 登录表单：包含用户名、密码输入和登录按钮 -->
        <el-form
          v-if="!challengeToken"
          ref="formRef"
          :model="loginForm"
          :rules="loginRules"
          class="login-form"
          @keyup.enter="handleLogin"
        >
          <!-- 用户名输入框：绑定 username 字段，失焦时触发校验 -->
          <el-form-item prop="username">
            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 loginForm.username --><el-input
              v-model="loginForm.username"
              :placeholder="t('auth.usernamePlaceholder')"
              :prefix-icon="User"
              size="large"
            />
          </el-form-item>

          <!-- 密码输入框：绑定 password 字段，支持密码显隐切换 -->
          <el-form-item prop="password">
            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 loginForm.password --><el-input
              v-model="loginForm.password"
              type="password"
              :placeholder="t('auth.passwordPlaceholder')"
              :prefix-icon="Lock"
              size="large"
              show-password
            />
          </el-form-item>

          <!-- 登录按钮：点击触发 handleLogin，loading 状态防止重复提交 -->
          <el-form-item>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button
              type="primary"
              size="large"
              class="login-button"
              :loading="loading"
              @click="handleLogin"
            >
              {{ loading ? t('auth.loggingIn') : t('auth.login') }}
            </el-button>
          </el-form-item>
        </el-form>

        <!-- 用 TwoFactorLogin 组织此区域的内容层级与展示边界；在 challengeToken 时显示；处理 complete 事件；处理 cancel 事件 --><TwoFactorLogin v-if="challengeToken" :challenge-token="challengeToken" @complete="finishLogin" @cancel="challengeToken = ''" />

        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 oauthProviders.length && !challengeToken 时显示 --><template v-if="oauthProviders.length && !challengeToken">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-divider>{{ t('auth.or') }}</el-divider>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；按 provider in oauthProviders 重复渲染；处理 click 事件 --><el-button
            v-for="provider in oauthProviders"
            :key="provider.id"
            size="large"
            class="oauth-login-button"
            :loading="oauthLoadingId === provider.id"
            @click="startOAuthLogin(provider)"
          >
            {{ t('auth.loginWithEnterpriseOAuth', { provider: provider.name }) }}
          </el-button>
        </template>

        <!-- 底部提示：显示所有角色类型的测试账号信息，方便开发人员快速登录测试 -->
        <div class="login-footer" v-if="isDev">
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('auth.testDepartmentAccount') }}</p>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('auth.testEmployeeAccount') }}</p>
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 brand.copyright_text || brand.support_url 时显示 --><div v-if="brand.copyright_text || brand.support_url" class="brand-footer">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ brand.copyright_text }}</span>
          <!-- 为此目标提供导航入口，访问方式遵守声明的链接属性；在 brand.support_url 时显示 --><a v-if="brand.support_url" :href="brand.support_url" target="_blank" rel="noopener noreferrer">{{ t('brand.support') }}</a>
        </div>
      </div>
    </div>
  </main>
</template>

<script setup>
/**
 * 登录页逻辑脚本。
 * 负责处理：表单验证、登录请求发送、登录成功后的页面跳转。
 *
 * 为什么使用 authStore.login() 而不是直接调用 request？
 * 因为 authStore 封装了 Token 存储和持久化逻辑（localStorage），
 * 所有组件统一走 store 可以确保登录状态管理的一致性。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, ref, reactive, watch } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { User, Lock, Cpu } from '@element-plus/icons-vue'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../stores/branding 的正式接口，避免在本模块复制其实现
import { useBrandingStore } from '../../stores/branding'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../router/navigation 的正式接口，避免在本模块复制其实现
import { firstAccessibleNavigation } from '../../router/navigation'
// 匿名 SSO 发现与真实认证操作共享 API 契约，不调用需要会话的能力接口。
import { discoverSsoProviders, startSsoLogin, exchangeSsoTicket } from '../../api/auth'
// 复用 ../../components/TwoFactorLogin.vue 的正式接口，避免在本模块复制其实现
import TwoFactorLogin from '../../components/TwoFactorLogin.vue'

// ============================================================
// 路由和状态仓库实例
// ============================================================
const router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const route = useRoute()
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const brandingStore = useBrandingStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const brand = computed(() => brandingStore.effectiveBrand)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loginPageStyle = computed(() => brand.value.login_background_url
  ? { backgroundImage: `linear-gradient(rgba(8,18,38,.58), rgba(8,18,38,.58)), url(${brand.value.login_background_url})` }
  : { backgroundImage: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)' })

// 开发环境判断：仅在开发模式下显示测试账号
const isDev = import.meta.env.DEV

// ============================================================
// 响应式状态
// ============================================================
// 表单实例引用：用于调用 Element Plus 表单的 validate() 方法进行校验
const formRef = ref(null)
// 登录按钮 loading 状态：防止重复提交，同时给用户友好反馈
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const oauthProviders = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const oauthLoadingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const challengeToken = ref('')

// 登录表单数据模型：通过 v-model 与模板双向绑定
const loginForm = reactive({
  username: '',
  password: ''
})

// 表单验证规则：用户名和密码均为必填项，失焦时触发校验
const loginRules = {
  username: [
    { required: true, message: () => t('common.pleaseInput', { field: t('auth.username') }), trigger: 'blur' }
  ],
  password: [
    { required: true, message: () => t('common.pleaseInput', { field: t('auth.password') }), trigger: 'blur' }
  ]
}

// ============================================================
// 方法
// ============================================================

/**
 * 处理登录请求。
 *
 * 执行流程：
 *   1. 调用 formRef.value.validate() 执行 Element Plus 的表单校验
 *      如果校验失败，catch 返回 false，函数提前 return
 *   2. 设置 loading = true，禁用按钮并显示"登录中..."
 *   3. 调用 authStore.login() 发送 POST /api/v1/auth/login 请求
 *   4. 根据 res.code 判断登录结果：
 *      - 200: 显示成功消息，跳转到 /dashboard
 *      - 其他: 显示后端返回的错误消息
 *   5. finally 块中重置 loading = false
 *
 * 为什么 try-catch 中不处理业务错误？
 * 因为 authStore.login() 内部已经 catch 了所有异常，
 * 并以标准格式 { code, message } 返回，不会 throw。
 */
// 定义 handleLogin 的前端行为与交互边界。
async function handleLogin() {
  // 根据当前状态选择对应的界面或交互分支。
  if (loading.value) return
  // 执行表单校验：如果校验失败，返回 false 并终止
  const valid = await formRef.value.validate().catch(() => false)
  // 根据当前状态选择对应的界面或交互分支。
  if (!valid) return

  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await authStore.login({
      username: loginForm.username.trim(),
      password: loginForm.password.trim()
    })
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) {
      // 同步 loginForm.password 的阶段状态，使后续读取反映本次处理结果
      loginForm.password = ''
      // 根据当前状态选择对应的界面或交互分支。
      if (res.data.two_factor_required) challengeToken.value = res.data.challenge_token
      // 根据当前状态选择对应的界面或交互分支。
      else await finishLogin()
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(res.message || t('common.loginFailed'))
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (err) {
    // 理论上不会执行到这里，因为 authStore.login 已处理异常
    ElMessage.error(t('common.loginFailed'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** Navigate only after both authentication steps have completed. */
async function finishLogin() {
  // 同步 challengeToken.value 的阶段状态，使后续读取反映本次处理结果
  challengeToken.value = ''
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('common.loginSuccess'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const fallback = firstAccessibleNavigation(authStore.user)
  // 执行外部调用或状态同步，并保持失败反馈可见。
  await router.replace(fallback?.path || '/login')
}

/** 读取可用 SSO 提供商并把加载失败转换为登录页可见错误。 */
async function loadOAuthProviders() {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await discoverSsoProviders()
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200) oauthProviders.value = res.data.providers || []
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 只在 API 层消化明确缺组件的拒绝；真实故障仍显示，密码表单继续可用。
    oauthProviders.value = []
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(error.response?.data?.message || error.message || t('common.requestFailed'))
  }
}

/** 处理 startOAuthLogin 相关的页面状态与交互。 */
async function startOAuthLogin(provider) {
  // 阻止重复点击；提交前重新匿名发现，防止页面停留期间授权或配置已被撤回。
  if (oauthLoadingId.value !== null) return
  // 同步 oauthLoadingId.value 的阶段状态，使后续读取反映本次处理结果
  oauthLoadingId.value = provider.id
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 loadOAuthProviders 完成 Login 此阶段的边界操作
    await loadOAuthProviders()
    // 根据 oauthProviders、value、some、item、id 区分处理路径，只推进当前适用的逻辑
    if (!oauthProviders.value.some(item => item.id === provider.id)) return
    // 通过 brandingStore.loadSsoBrand 完成 Login 此阶段的边界操作
    await brandingStore.loadSsoBrand(provider.code)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const res = await startSsoLogin(provider.id)
    // 根据当前状态选择对应的界面或交互分支。
    if (res.code === 200 && res.data.authorization_url) {
      // 通过 window.location.assign 完成 Login 此阶段的边界操作
      window.location.assign(res.data.authorization_url)
    }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 oauthLoadingId.value 的阶段状态，使后续读取反映本次处理结果
    oauthLoadingId.value = null
  }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
watch(() => route.params.brand_slug, (slug) => {
  if (route.path.startsWith('/login')) brandingStore.loadAnonymousBrand(typeof slug === 'string' ? slug : '')
})

onMounted(async () => {
  // 根据当前状态选择对应的界面或交互分支。
  if (typeof route.params.brand_slug === 'string' && route.params.brand_slug) {
    // 通过 brandingStore.loadAnonymousBrand 完成 Login 此阶段的边界操作
    await brandingStore.loadAnonymousBrand(route.params.brand_slug)
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const ticket = route.query.sso_ticket
  // 根据当前状态选择对应的界面或交互分支。
  if (typeof ticket === 'string' && ticket) {
    // 同步 oauthLoadingId.value 的阶段状态，使后续读取反映本次处理结果
    oauthLoadingId.value = 'callback'
    // 统一处理异步操作失败和资源收尾。
    try {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const res = await exchangeSsoTicket(ticket)
      // 执行外部调用或状态同步，并保持失败反馈可见。
      await router.replace({ path: route.path, query: {} })
      // 根据当前状态选择对应的界面或交互分支。
      if (res.code === 200) {
        // 根据当前状态选择对应的界面或交互分支。
        if (res.data.two_factor_required) {
          // 同步 challengeToken.value 的阶段状态，使后续读取反映本次处理结果
          challengeToken.value = res.data.challenge_token
          // 通过 loadOAuthProviders 完成 Login 此阶段的边界操作
          await loadOAuthProviders()
          // 结束当前分支并向调用方传递结果或错误。
          return
        }
        // 通过 authStore.completeLogin 完成 Login 此阶段的边界操作
        await authStore.completeLogin(res.data)
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const fallback = firstAccessibleNavigation(authStore.user)
        // 执行外部调用或状态同步，并保持失败反馈可见。
        await router.replace(fallback?.path || '/login')
        // 结束当前分支并向调用方传递结果或错误。
        return
      }
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { oauthLoadingId.value = null }
  }
  // 通过 loadOAuthProviders 完成 Login 此阶段的边界操作
  await loadOAuthProviders()
})
</script>

<style scoped>
/**
 * 登录页样式。
 * 使用渐变背景 + 居中卡片布局。
 */
.login-container {
  /*约束元素尺寸，使此区域遵守容器的空间分配
 */
  height: 100vh;
  /*规定此区域的布局与对齐方式，使子项按声明规则分配空间
 */
  display: flex;
  /*规定此区域的布局与对齐方式，使子项按声明规则分配空间
 */
  align-items: center;
  /*规定此区域的布局与对齐方式，使子项按声明规则分配空间
 */
  justify-content: center;
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}
/*将下列呈现约束限定到 .login-page，避免影响其他区域
 */
.login-page { /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */ background-position: center; /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */ background-size: cover; }
/*将下列呈现约束限定到 .login-page .login-container，避免影响其他区域
 */
.login-page .login-container { /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */ background: transparent; }

/*将下列呈现约束限定到 .login-card，避免影响其他区域
 */

.login-card {
  /*约束元素尺寸，使此区域遵守容器的空间分配
 */
  width: 420px;
  /*预留内容与边界之间的内部空间，保持阅读和交互间距
 */
  padding: 40px;
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  background: var(--app-card-bg, #fff);
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  border-radius: 16px;
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.15);
}

/*将下列呈现约束限定到 html.dark .login-card，避免影响其他区域
 */

html.dark .login-card {
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
}

/*将下列呈现约束限定到 .login-header，避免影响其他区域
 */

.login-header {
  /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
  text-align: center;
  /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */
  margin-bottom: 32px;
}

/*将下列呈现约束限定到 .logo，避免影响其他区域
 */

.logo {
  /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */
  margin-bottom: 16px;
}
/*将下列呈现约束限定到 .logo img，避免影响其他区域
 */
.logo img { /*约束元素尺寸，使此区域遵守容器的空间分配
 */ max-width: 180px; /*约束元素尺寸，使此区域遵守容器的空间分配
 */ max-height: 56px; /*固定此区域的 object-fit 呈现规则，保持组件样式契约一致
 */ object-fit: contain; }

/*将下列呈现约束限定到 .login-header h1，避免影响其他区域
 */

.login-header h1 {
  /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
  font-size: 24px;
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  color: var(--app-text-primary, #303133);
  /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */
  margin-bottom: 8px;
}

/*将下列呈现约束限定到 .subtitle，避免影响其他区域
 */

.subtitle {
  /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
  font-size: 14px;
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  color: var(--app-text-muted, #909399);
}

/*将下列呈现约束限定到 .login-form，避免影响其他区域
 */

.login-form {
  /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */
  margin-bottom: 24px;
}

/*将下列呈现约束限定到 .login-button，避免影响其他区域
 */

.login-button {
  /*约束元素尺寸，使此区域遵守容器的空间分配
 */
  width: 100%;
}

/*将下列呈现约束限定到 .oauth-login-button，避免影响其他区域
 */

.oauth-login-button {
  /*约束元素尺寸，使此区域遵守容器的空间分配
 */
  width: 100%;
  /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */
  margin-bottom: 20px;
}

/*将下列呈现约束限定到 .login-footer，避免影响其他区域
 */

.login-footer {
  /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
  text-align: center;
}

/*将下列呈现约束限定到 .login-footer p，避免影响其他区域
 */

.login-footer p {
  /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
  font-size: 12px;
  /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */
  color: var(--app-text-disabled, #c0c4cc);
}
/*将下列呈现约束限定到 .brand-footer，避免影响其他区域
 */
.brand-footer { /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */ margin-top: 18px; /*规定此区域的布局与对齐方式，使子项按声明规则分配空间
 */ display: flex; /*规定此区域的布局与对齐方式，使子项按声明规则分配空间
 */ justify-content: center; /*统一布局成员之间的间隔，避免各项自行补齐间距
 */ gap: 10px; /*用视觉边界区分此元素及其状态，保持组件层级清晰
 */ color: var(--app-text-secondary); /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */ font-size: 12px; }

/* 响应式适配 */
@media (max-width: 480px) {
  /*将下列呈现约束限定到 .login-card，避免影响其他区域
 */
  .login-card {
    /*约束元素尺寸，使此区域遵守容器的空间分配
 */
    width: 95%;
    /*预留内容与边界之间的内部空间，保持阅读和交互间距
 */
    padding: 24px 20px;
    /*控制与相邻内容的外部间距，维持此布局的对齐关系
 */
    margin: 0 10px;
  }

  /*将下列呈现约束限定到 .login-header h1，避免影响其他区域
 */

  .login-header h1 {
    /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
    font-size: 20px;
  }

  /*将下列呈现约束限定到 .login-header p，避免影响其他区域
 */

  .login-header p {
    /*保持此区域的文字层级与排版节奏，便于扫描和阅读
 */
    font-size: 13px;
  }
}
</style>

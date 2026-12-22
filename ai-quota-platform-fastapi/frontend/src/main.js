/**
 * ============================================
 * Vue 3 应用入口文件
 * ============================================
 *
 * 功能说明：
 *   1. 创建 Vue 应用实例
 *   2. 注册全局插件：Pinia（状态管理）、Vue Router（路由）
 *   3. UI 组件、指令和图标由构建插件按页面实际使用引入
 *   4. 挂载应用到 #app DOM 节点
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { createApp } from 'vue'
// 复用 pinia 的正式接口，避免在本模块复制其实现
import { createPinia } from 'pinia'
// 引入 Element Plus 深色模式 CSS 变量（必须在默认样式之前）
import 'element-plus/theme-chalk/dark/css-vars.css'
// 命令式消息服务不经过模板解析，显式保留提示和确认框样式。
import 'element-plus/es/components/message/style/css'
// 复用 element-plus/es/components/message-box/style/css 的正式接口，避免在本模块复制其实现
import 'element-plus/es/components/message-box/style/css'
// 引入自定义主题 CSS 变量和共享工具类
import './styles/variables.css'
// 复用 ./styles/shared.css 的正式接口，避免在本模块复制其实现
import './styles/shared.css'
// 应用入口保留基础路由与品牌初始化，页面组件继续懒加载。
import App from './App.vue'
// 复用 ./router 的正式接口，避免在本模块复制其实现
import router from './router'
// 复用 ./i18n 的正式接口，避免在本模块复制其实现
import i18n from './i18n'
// 复用 ./utils/language 的正式接口，避免在本模块复制其实现
import { syncLanguageFromServer } from './utils/language'
// 复用 ./stores/branding 的正式接口，避免在本模块复制其实现
import { useBrandingStore } from './stores/branding'

// 创建 Vue 应用实例
const app = createApp(App)
// 初始化或更新当前状态，供后续渲染和交互使用。
const pinia = createPinia()

// 注册 Pinia 状态管理
app.use(pinia)
// 注册 Vue Router 路由
app.use(router)
// 注册 vue-i18n 国际化
app.use(i18n)

// 挂载应用到 HTML 中 id="app" 的 DOM 节点
app.mount('#app')

// 初始化或更新当前状态，供后续渲染和交互使用。
const brandingStore = useBrandingStore(pinia)
// 通过 brandingStore.applyBrand 完成 main 此阶段的边界操作
brandingStore.applyBrand()
// 根据当前状态选择对应的界面或交互分支。
if (localStorage.getItem('token')) brandingStore.loadAuthenticatedBrand()
// 根据当前状态选择对应的界面或交互分支。
else brandingStore.loadAnonymousBrand()

// 应用启动后，从后端同步用户语言偏好（覆盖 localStorage 的值）
syncLanguageFromServer()

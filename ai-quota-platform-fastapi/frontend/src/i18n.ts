// 引入当前页面所需依赖，保持模块边界清晰。
import { createI18n } from 'vue-i18n'
// 复用 ./locales/zh-CN 的正式接口，避免在本模块复制其实现
import zhCN from './locales/zh-CN'
// 复用 ./locales/en 的正式接口，避免在本模块复制其实现
import en from './locales/en'

// 初始化或更新当前状态，供后续渲染和交互使用。
const savedLang = localStorage.getItem('language') || 'zh-CN'

// 初始化或更新当前状态，供后续渲染和交互使用。
const i18n = createI18n({
  legacy: false,
  locale: savedLang,
  fallbackLocale: 'zh-CN',
  messages: {
    'zh-CN': zhCN,
    'en': en
  }
})

// 执行当前页面逻辑，保持状态变化可追踪。
export default i18n

/**
 * ============================================
 * 主题状态管理 (Pinia Store)
 * ============================================
 *
 * 功能说明：
 *   1. 管理深色/浅色主题状态
 *   2. 主题状态持久化到 localStorage
 *   3. 初始化时自动检测系统偏好或读取存储值
 *   4. 通过 toggling html 元素的 dark 类来激活 Element Plus 深色模式
 *
 * 为什么需要主题 Store？
 * Element Plus 的深色模式通过在 <html> 元素上添加 'dark' 类名来激活。
 * 将主题状态抽取为独立 Store，方便各组件响应式切换主题，
 * 同时保持主题在页面刷新后持久化。
 *
 * 使用方式：
 *   import { useThemeStore } from '../stores/theme'
 *   const themeStore = useThemeStore()
 *   themeStore.toggleTheme()   // 切换主题
 *   themeStore.isDark           // 当前是否深色模式
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { defineStore } from 'pinia'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref } from 'vue'

/**
 * 定义主题 Store。
 * 使用 Composition API 风格（setup store），与 auth.js 保持一致。
 *
 * @returns {Object} theme store 实例
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const useThemeStore = defineStore('theme', () => {
  // ============================================================
  // State（状态）
  // ============================================================
  // 获取系统深色模式偏好，作为默认值
  const systemPrefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
  // 从 localStorage 读取用户选择的主题，未设置时使用系统偏好
  const savedTheme = localStorage.getItem('theme')
  // 当前是否深色模式：优先使用用户保存的设置，否则跟随系统
  const isDark = ref(
    savedTheme !== null ? savedTheme === 'dark' : systemPrefersDark
  )

  // ============================================================
  // 内部方法
  // ============================================================

  /**
   * 同步主题状态到 DOM 和 localStorage。
   * 确保 isDark 的值、DOM 类名和 localStorage 三者保持一致。
   */
  // 定义 _applyTheme 的前端行为与交互边界。
  function _applyTheme() {
    // 切换 <html> 元素的 dark 类，激活 Element Plus 深色模式
    document.documentElement.classList.toggle('dark', isDark.value)
    // 持久化到 localStorage，页面刷新后可恢复
    localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
  }

  /**
   * 临时给 <html> 挂 theme-animating class，仅在切换瞬间启用
   * 全局颜色过渡（配合 App.vue 中的 html.theme-animating 规则），
   * 320ms 后移除。平时根元素不挂过渡，避免 hover 背景色被拖慢
   * 造成整页闪现。
   */
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let themeAnimTimer = null
  /** 在主题切换期间临时启用全局颜色过渡，并在 320ms 后清理。 */
  function _animateThemeSwitch() {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const root = document.documentElement
    // 通过 root.classList.add 完成 theme 此阶段的边界操作
    root.classList.add('theme-animating')
    // 重复切换时先取消旧计时器，保证最后一次切换负责清理 class。
    if (themeAnimTimer) clearTimeout(themeAnimTimer)
    // 同步 themeAnimTimer 的阶段状态，使后续读取反映本次处理结果
    themeAnimTimer = setTimeout(() => {
      // 通过 root.classList.remove 完成 theme 此阶段的边界操作
      root.classList.remove('theme-animating')
      // 同步 themeAnimTimer 的阶段状态，使后续读取反映本次处理结果
      themeAnimTimer = null
    }, 320)
  }

  // ============================================================
  // Actions（操作方法）
  // ============================================================

  /**
   * 切换主题（深色 ↔ 浅色）。
   * 翻转 isDark 状态，同步更新 DOM 类名和 localStorage。
   */
  // 定义 toggleTheme 的前端行为与交互边界。
  function toggleTheme() {
    // 通过 _animateThemeSwitch 完成 theme 此阶段的边界操作
    _animateThemeSwitch()
    // 同步 isDark.value 的阶段状态，使后续读取反映本次处理结果
    isDark.value = !isDark.value
    // 通过 _applyTheme 完成 theme 此阶段的边界操作
    _applyTheme()
  }

  /**
   * 显式设置主题。
   * 用于外部传入指定的主题值，例如根据设置页面的选择。
   *
   * @param {boolean} dark - true 为深色模式，false 为浅色模式
   */
  // 定义 setTheme 的前端行为与交互边界。
  function setTheme(dark) {
    // 只有目标主题发生变化时才触发过渡，重复设置不产生闪烁。
    if (dark !== isDark.value) _animateThemeSwitch()
    // 同步 isDark.value 的阶段状态，使后续读取反映本次处理结果
    isDark.value = dark
    // 通过 _applyTheme 完成 theme 此阶段的边界操作
    _applyTheme()
  }

  // ============================================================
  // 初始化：根据当前 isDark 值应用主题到 DOM
  // Store 创建时立即执行，确保首次加载时主题正确
  // ============================================================
  _applyTheme()

  // ============================================================
  // 导出给外部使用的属性和方法
  // ============================================================
  return {
    isDark,
    toggleTheme,
    setTheme
  }
})

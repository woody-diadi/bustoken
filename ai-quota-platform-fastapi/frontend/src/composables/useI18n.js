/**
 * ============================================
 * 语言切换封装
 * ============================================
 *
 * 在 vue-i18n 之上同步 localStorage，并尽量把偏好写回后端。
 * 后端同步失败只打日志，不回滚本地语言，避免登录页也被接口错误卡住。
 *
 * 导出：useI18n
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n as vueUseI18n } from 'vue-i18n'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 ../utils/request 的正式接口，避免在本模块复制其实现
import request from '../utils/request'

/**
 * 提供翻译函数与语言切换。
 * @returns {{ t: Function, $t: Function, locale: import('vue').WritableComputedRef<string>, currentLanguage: import('vue').ComputedRef<string>, switchLanguage: Function }}
 */
// 定义 useI18n 的前端行为与交互边界。
export function useI18n() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { t, locale } = vueUseI18n()

  /**
   * 切换语言
   */
  /**
   * 切换界面语言并尽力同步到 /user/language。
   * @param {string} lang zh-CN | en
   * @returns {Promise<void>}
   */
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const switchLanguage = async (lang) => {
    // 同步 locale.value 的阶段状态，使后续读取反映本次处理结果
    locale.value = lang
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.setItem('language', lang)

    // 同步到后端
    try {
      // 通过 request.put 完成 useI18n 此阶段的边界操作
      await request.put('/user/language', { language: lang })
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // 通过 console.error 输出此处的诊断或检查结果
      console.error('Failed to sync language:', error)
    }
  }

  /**
   * 获取当前语言
   */
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const currentLanguage = computed(() => locale.value)

  /**
   * 翻译函数的简写
   */
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const $t = t

  // 结束当前分支并向调用方传递结果或错误。
  return {
    t,
    $t,
    locale,
    currentLanguage,
    switchLanguage
  }
}

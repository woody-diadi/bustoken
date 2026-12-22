// 复用 ../i18n 的正式接口，避免在本模块复制其实现
import i18n from '../i18n'
// 复用 ./request 的正式接口，避免在本模块复制其实现
import request from './request'

/** Sync the server preference through the shared token refresh/retry flow. */
export async function syncLanguageFromServer() {
  // 根据 localStorage、getItem 区分处理路径，只推进当前适用的逻辑
  if (!localStorage.getItem('token')) return

  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // Keep synchronization outside i18n initialization: request itself imports i18n.
    const response = await request.get('/user/language', { skipErrorMessage: true })
    // 保存 serverLang 的阶段状态，供 language 后续判断与输出使用
    const serverLang = response?.data?.language
    // 根据 includes、serverLang 区分处理路径，只推进当前适用的逻辑
    if (['zh-CN', 'en'].includes(serverLang)) {
      // 根据 i18n、global、locale、value、serverLang 区分处理路径，只推进当前适用的逻辑
      if (i18n.global.locale.value !== serverLang) i18n.global.locale.value = serverLang
      // 通过 localStorage.setItem 同步浏览器持久化状态
      localStorage.setItem('language', serverLang)
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // Keep the local preference if synchronization fails; authentication is handled by request.
  }
}

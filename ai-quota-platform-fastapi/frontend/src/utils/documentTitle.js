/** Keep route and brand title updates consistent across asynchronous refreshes. */
// 品牌缺失或缓存损坏时只使用统一默认名称。
export const DEFAULT_BRAND_NAME = 'AI 额度平台'
// 当前页面名称独立保存，异步品牌返回不能将其清空。
let currentPageTitle = ''

/** Refresh a title; omit pageTitle to preserve the active route's localized name. */
export function updateDocumentTitle(pageTitle, brandName) {
  // 显式空字符串表示无页面标题；undefined 表示仅刷新品牌。
  if (pageTitle !== undefined) currentPageTitle = pageTitle || ''
  // 路由刷新复用品牌缓存，品牌刷新也可以直接提供刚加载的名称。
  let name = brandName
  // 根据 name 区分处理路径，只推进当前适用的逻辑
  if (!name) {
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 同步 name 的阶段状态，使后续读取反映本次处理结果
      name = JSON.parse(localStorage.getItem('effectiveBrand') || '{}')?.display_name
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 缓存损坏不应阻断页面导航。
      name = DEFAULT_BRAND_NAME
    }
  }
  // 所有调用方通过同一处写入 DOM，避免不同刷新顺序互相覆盖。
  name = name || DEFAULT_BRAND_NAME
  // 同步 document.title 的阶段状态，使后续读取反映本次处理结果
  document.title = currentPageTitle ? `${currentPageTitle} - ${name}` : name
}

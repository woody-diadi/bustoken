/**
 * ============================================
 * 企业名称展示与目录缓存
 * ============================================
 *
 * 列表行常常只有 enterprise_id，没有名称。这里缓存 id→name，
 * 并在管理员有权限时分页拉取企业目录补齐。
 * 作用域用户可能无权列出全部企业：失败时仍使用行内名称，绝不回退展示裸 ID。
 *
 * 导出：rememberEnterpriseNames / ensureEnterpriseDirectory / enterpriseDisplayName
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { reactive } from 'vue'
// 复用 ./request 的正式接口，避免在本模块复制其实现
import request from './request'

// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseNames = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
let enterpriseDirectoryPromise = null
// 初始化或更新当前状态，供后续渲染和交互使用。
let enterpriseDirectoryLoaded = false

/**
 * 从列表行/用户对象中记住企业名称。
 * @param {Array<Object>} [items=[]]
 */
// 定义 rememberEnterpriseNames 的前端行为与交互边界。
export function rememberEnterpriseNames(items = []) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const item of items) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const id = item?.enterprise_id ?? item?.id
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const name = item?.enterprise_name ?? item?.name
    // 根据当前状态选择对应的界面或交互分支。
    if (id != null && String(name || '').trim()) {
      // 通过 enterpriseNames.set 完成 entityDisplay 此阶段的边界操作
      enterpriseNames.set(String(id), String(name).trim())
    }
  }
}

/**
 * 单飞拉取企业目录并写入缓存。
 * 无权限时也会把 loaded 置 true，避免反复 403。
 * @returns {Promise<Map<string, string>>}
 */
// 定义 ensureEnterpriseDirectory 的前端行为与交互边界。
export async function ensureEnterpriseDirectory() {
  // 根据当前状态选择对应的界面或交互分支。
  if (enterpriseDirectoryLoaded) return enterpriseNames
  // 根据当前状态选择对应的界面或交互分支。
  if (!enterpriseDirectoryPromise) {
    // 同步 enterpriseDirectoryPromise 的阶段状态，使后续读取反映本次处理结果
    enterpriseDirectoryPromise = (async () => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      let page = 1
      // 初始化或更新当前状态，供后续渲染和交互使用。
      let loaded = 0
      // 初始化或更新当前状态，供后续渲染和交互使用。
      let total = 0
      // 分页拉取企业目录，直到累计数量达到后端总数或当前页为空。
      do {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const response = await request.get('/enterprises', {
          params: { page, per_page: 100 },
          skipErrorMessage: true
        })
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const items = response.data.items
        // 通过 rememberEnterpriseNames 完成 entityDisplay 此阶段的边界操作
        rememberEnterpriseNames(items)
        // 同步 loaded 的阶段状态，使后续读取反映本次处理结果
        loaded += items.length
        // 同步 total 的阶段状态，使后续读取反映本次处理结果
        total = Number(response?.data?.total ?? loaded)
        // 同步 page 的阶段状态，使后续读取反映本次处理结果
        page += 1
        // 空页表示服务端没有更多数据，提前结束，避免无效请求循环。
        if (!items.length) break
      } while (loaded < total)
    })()
      .then(() => {
        // 同步 enterpriseDirectoryLoaded 的阶段状态，使后续读取反映本次处理结果
        enterpriseDirectoryLoaded = true
        // 结束当前分支并向调用方传递结果或错误。
        return enterpriseNames
      })
      .catch(() => {
        // A scoped user may not be allowed to list every enterprise. Inline
        // enterprise names are still remembered and no identifier is exposed.
        // 作用域用户可能无权列出全部企业，失败后仍只用行内名称，不暴露 ID。
        enterpriseDirectoryLoaded = true
        // 结束当前分支并向调用方传递结果或错误。
        return enterpriseNames
      })
      .finally(() => {
        // 同步 enterpriseDirectoryPromise 的阶段状态，使后续读取反映本次处理结果
        enterpriseDirectoryPromise = null
      })
  }
  // 结束当前分支并向调用方传递结果或错误。
  return enterpriseDirectoryPromise
}

/**
 * 解析一行数据的企业展示名。
 * 优先行内名称；无 id 视为系统级；缓存未命中时异步补目录并先返回加载中文案。
 * @param {Object} row
 * @param {string} [emptyLabel='系统级']
 * @returns {string}
 */
// 定义 enterpriseDisplayName 的前端行为与交互边界。
export function enterpriseDisplayName(row, emptyLabel = '系统级') {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const id = row?.enterprise_id
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const inlineName = row?.enterprise_name
  // 根据当前状态选择对应的界面或交互分支。
  if (String(inlineName || '').trim()) {
    // 通过 rememberEnterpriseNames 完成 entityDisplay 此阶段的边界操作
    rememberEnterpriseNames([row])
    // 结束当前分支并向调用方传递结果或错误。
    return String(inlineName).trim()
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (id == null) return emptyLabel

  // 初始化或更新当前状态，供后续渲染和交互使用。
  const cachedName = enterpriseNames.get(String(id))
  // 根据当前状态选择对应的界面或交互分支。
  if (cachedName) return cachedName

  // 在 entityDisplay 此阶段完成表达式求值，保留其声明的副作用
  void ensureEnterpriseDirectory()
  // 结束当前分支并向调用方传递结果或错误。
  return '企业名称加载中'
}

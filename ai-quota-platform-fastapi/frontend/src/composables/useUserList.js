/**
 * ============================================
 * 用户列表分页 / 筛选
 * ============================================
 *
 * 用户管理等页面共用的 /users 列表状态：分页、关键词、角色、企业筛选。
 * 首次加载用 initialLoading 区分骨架屏与后续刷新。
 *
 * 导出：useUserList
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { ref } from 'vue'
// 复用 ../utils/request 的正式接口，避免在本模块复制其实现
import request from '../utils/request'
// 复用 ../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../utils/errors'

/**
 * 创建用户列表状态与拉取方法。
 * @param {Object} [options]
 * @param {Function} [options.t] 翻译函数，用于失败兜底文案
 * @param {number} [options.defaultPageSize=20]
 * @param {(users: Array) => void} [options.onLoaded] 成功后的附加处理（如缓存企业名）
 * @returns {Object} 列表状态与 fetchUsers / resetFilters
 */
// 定义 useUserList 的前端行为与交互边界。
export function useUserList({ t, defaultPageSize = 20, onLoaded } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const users = ref([])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const loading = ref(false)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const initialLoading = ref(true)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const errorMessage = ref('')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const currentPage = ref(1)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const pageSize = ref(defaultPageSize)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const total = ref(0)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const searchKeyword = ref('')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const filterRole = ref('')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const filterEnterprise = ref(null)

  /**
   * 按当前筛选条件拉取一页用户。
   * @returns {Promise<void>}
   */
  // 定义 fetchUsers 的前端行为与交互边界。
  async function fetchUsers() {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = true
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = ''
    // 统一处理异步操作失败和资源收尾。
    try {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const params = { page: currentPage.value, per_page: pageSize.value }
      // 仅把用户实际填写的筛选条件加入请求参数。
      if (searchKeyword.value) params.keyword = searchKeyword.value
      // 根据当前状态选择对应的界面或交互分支。
      if (filterRole.value) params.role = filterRole.value
      // 根据当前状态选择对应的界面或交互分支。
      if (filterEnterprise.value) params.enterprise_id = filterEnterprise.value
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const response = await request.get('/users', { params })
      // 成功响应才覆盖列表和总数，异常交给统一错误提示。
      if (response.code === 200) {
        // 同步 users.value 的阶段状态，使后续读取反映本次处理结果
        users.value = response.data.users || []
        // 同步 total.value 的阶段状态，使后续读取反映本次处理结果
        total.value = response.data.total || 0
        // 通过 onLoaded 完成 useUserList 此阶段的边界操作
        onLoaded?.(users.value)
      }
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
      errorMessage.value = getErrorMessage(error, t?.('common.loadFailedDescription'))
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
      loading.value = false
      // 同步 initialLoading.value 的阶段状态，使后续读取反映本次处理结果
      initialLoading.value = false
    }
  }

  /**
   * 清空筛选并回到第一页重新拉取。
   * @returns {Promise<void>}
   */
  // 定义 resetFilters 的前端行为与交互边界。
  function resetFilters() {
    // 同步 searchKeyword.value 的阶段状态，使后续读取反映本次处理结果
    searchKeyword.value = ''
    // 同步 filterRole.value 的阶段状态，使后续读取反映本次处理结果
    filterRole.value = ''
    // 同步 filterEnterprise.value 的阶段状态，使后续读取反映本次处理结果
    filterEnterprise.value = null
    // 同步 currentPage.value 的阶段状态，使后续读取反映本次处理结果
    currentPage.value = 1
    // 结束当前分支并向调用方传递结果或错误。
    return fetchUsers()
  }

  // 结束当前分支并向调用方传递结果或错误。
  return {
    users,
    loading,
    initialLoading,
    errorMessage,
    currentPage,
    pageSize,
    total,
    searchKeyword,
    filterRole,
    filterEnterprise,
    // 执行当前页面逻辑，保持状态变化可追踪。
    fetchUsers,
    resetFilters
  }
}

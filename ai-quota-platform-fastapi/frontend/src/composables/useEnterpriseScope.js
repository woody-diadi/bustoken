/**
 * ============================================
 * 企业作用域（admin 跨企业筛选）
 * ============================================
 *
 * 平台管理员可在页面上选择企业，把 enterprise_id 注入查询/写操作。
 * 非 admin 不在请求体或查询参数中附加选择器字段，服务端仍负责真实权限和企业范围校验。
 *
 * 导出：useEnterpriseScope
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage } from 'element-plus'

/**
 * 管理当前页面的企业选择值，并提供查询参数、写入请求体和重置方法。
 *
 * @param {{ isAdmin?: boolean, enterpriseId?: number|null }} auth 认证 store；isAdmin 决定是否附加选择值
 * @param {Function} t vue-i18n 翻译函数，用于未选择企业时的提示
 * @returns {{ enterpriseId: import('vue').Ref, enterpriseQuery: import('vue').ComputedRef, scopeBody: Function, scopeQuery: Function, resetEnterprise: Function }} 当前作用域状态和辅助函数
 */
// 定义 useEnterpriseScope 的前端行为与交互边界。
export function useEnterpriseScope(auth, t, { initialEnterpriseId = auth.isAdmin && Number(auth.enterpriseId) === 1 ? null : auth.enterpriseId || null } = {}) {
  // 不默认选中管理员的初始化归属企业；已有业务企业归属仍可作为初始选择。
  const enterpriseId = ref(initialEnterpriseId)

  // 计算查询参数：只有 admin 且 enterpriseId 为 truthy 时才转换并附加 enterprise_id，否则返回空对象。
  const enterpriseQuery = computed(() => (
    auth.isAdmin && enterpriseId.value
      ? { enterprise_id: Number(enterpriseId.value) }
      : {}
  ))

  /**
   * 给写操作补充当前选择的企业 ID。
   * 非 admin 沿用调用方请求体；admin 未选到 truthy 的企业 ID 时提示并返回 null，调用方应中止提交。
   * 本函数只执行 Number 转换和 truthy 判断，不替代服务端权限校验，也不验证正数或有限数值。
   *
   * @param {Object} body 调用方构造的业务请求体
   * @returns {Object|null} 作用域请求体；无法为 admin 取得 truthy 转换结果时返回 null
   */
  // 定义 scopeBody 的前端行为与交互边界。
  function scopeBody(body) {
    // 非 admin 不使用页面选择器附加 enterprise_id，直接交回原请求体对象。
    if (!auth.isAdmin) return body
    // 将 ref 中可能是字符串的选择值转换为接口需要的数字形式。
    const id = Number(enterpriseId.value)
    // 0、NaN、空字符串转换结果等 falsy 值都视为尚未选定；这里只停止提交，不修改原 body。
    if (!id) {
      // 通过 ElMessage.warning 展示该操作的反馈信息
      ElMessage.warning(t('common.selectEnterpriseFirst'))
      // 结束当前分支并向调用方传递结果或错误。
      return null
    }
    // 复制请求体并覆盖 enterprise_id，避免直接改变调用方持有的对象。
    return { ...body, enterprise_id: id }
  }

  /**
   * 给读操作补充企业 ID，可在当前选择值为空时回退到当前行的 enterprise_id。
   * 非 admin 返回空对象；未取得 truthy 数值时也返回空对象，由服务端按调用方身份处理范围。
   *
   * @param {Object} [row] 可选的当前数据行，用于提供回退企业 ID
   * @returns {Object} 包含 enterprise_id 的查询参数，或空对象
   */
  // 定义 scopeQuery 的前端行为与交互边界。
  function scopeQuery(row) {
    // 非 admin 不附加跨企业查询字段，避免把页面选择逻辑扩展到普通用户。
    if (!auth.isAdmin) return {}
    // 优先使用当前选择值；只有它为 falsy 时才读取 row，并用可选链兼容缺少当前行的调用。
    const id = Number(enterpriseId.value || row?.enterprise_id)
    // 这里只判断转换结果是否 truthy，不宣称已经验证为合法正整数 ID。
    return id ? { enterprise_id: id } : {}
  }

  /**
   * 将页面企业选择恢复为认证 store 中的当前企业。
   *
   * @returns {void}
   */
  // 定义 resetEnterprise 的前端行为与交互边界。
  function resetEnterprise() {
    // 初始化占位企业不能在重置时重新进入业务选择，其他企业保持原归属。
    enterpriseId.value = auth.isAdmin && Number(auth.enterpriseId) === 1 ? null : auth.enterpriseId || null
  }

  /** Explicit scope for APIs requiring enterprise_id for every role; retain caller overrides. */
  function selectedScopeParams(extra = {}) {
    // 结束当前分支并向调用方传递结果或错误。
    return { enterprise_id: enterpriseId.value, ...extra }
  }

  // 结束当前分支并向调用方传递结果或错误。
  return { enterpriseId, enterpriseQuery, scopeBody, scopeQuery, resetEnterprise, selectedScopeParams }
}

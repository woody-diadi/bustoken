// 复用 node:assert/strict 的正式接口，避免在本模块复制其实现
import assert from 'node:assert/strict'
// 复用 ../src/router/navigation.js 的正式接口，避免在本模块复制其实现
import { applicationRoutes, canAccessNavigation, menuPermissionKey, navigationClusters, visibleNavigationGroups } from '../src/router/navigation.js'
// 复用 ../src/utils/simpleFastPolicy.js 的正式接口，避免在本模块复制其实现
import { fastTasks, simpleFastTask } from '../src/utils/simpleFastPolicy.js'
// 固定 roles 的成员与顺序，使后续处理有明确输入范围
const roles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee']
// 逐项处理 roles，限定本轮处理的输入范围
for (const role of roles) {
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { role }
  // 经 visibleNavigationGroups(user).flatMap 准备 visible，供后续回归核对使用
  const visible = visibleNavigationGroups(user).flatMap(group => group.items)
  // 逐项处理 applicationRoutes、filter、item、hidden、canAccessNavigation，限定本轮处理的输入范围
  for (const item of applicationRoutes.filter(item => !item.hidden && canAccessNavigation(item, user))) {
    // 经 navigationClusters.find 准备 cluster，供后续回归核对使用
    const cluster = navigationClusters.find(cluster => cluster.names.includes(item.name))
    // 核对 visible、some、entry、cluster、key 满足 check-navigation-simplification 的回归契约，失败即停止验收
    assert.ok(visible.some(entry => cluster ? entry.cluster === cluster.key : entry.name === item.name), `${role}: ${item.name} remains reachable`)
    // 根据 role 区分处理路径，只推进当前适用的逻辑
    if (role !== 'admin') {
      // 固定 restricted 的成员与顺序，使后续处理有明确输入范围
      const restricted = { role, custom_role_id: 1, custom_permissions: [menuPermissionKey(item)] }
      // 核对 visibleNavigationGroups、restricted、flatMap、group、items 满足 check-navigation-simplification 的回归契约，失败即停止验收
      assert.ok(visibleNavigationGroups(restricted).flatMap(group => group.items).some(entry => entry.name === item.name), `${role}: single-menu ${item.name} remains reachable`)
    }
  }
}
// 核对 visibleNavigationGroups、role、custom_role_id、custom_permissions、flatMap 满足 check-navigation-simplification 的回归契约，…
assert.ok(visibleNavigationGroups({ role: 'admin', custom_role_id: 1, custom_permissions: [] }).flatMap(group => group.items).some(item => item.name === 'LicensingManagement'))
// 固定 rule 的成员与顺序，使后续处理有明确输入范围
const rule = { id: 'stable', tier: 'priority', action: 'pass', account_type: 'all', user_ids: [], model_patterns: [], fallback_action: 'pass', block_message: 'default' }
// 逐项处理 fastTasks，限定本轮处理的输入范围
for (const task of fastTasks) assert.equal(simpleFastTask([{ ...rule, tier: task.tier, action: task.action }], ['default']), task.key)
// 逐项处理 account_type、user_ids、model_patterns、fallback_action、block_message，限定本轮处理的输入范围
for (const change of [{ account_type: 'oauth' }, { user_ids: [3] }, { model_patterns: ['gpt-*'] }, { fallback_action: 'block' }, { block_message: 'custom' }, { tier: 'all' }]) assert.equal(simpleFastTask([{ ...rule, ...change }], ['default']), null)
// 核对 simpleFastTask、rule、id 满足 check-navigation-simplification 的回归契约，失败即停止验收
assert.equal(simpleFastTask([rule, { ...rule, id: 'second' }], ['default']), null)
// 核对 simpleFastTask 满足 check-navigation-simplification 的回归契约，失败即停止验收
assert.equal(simpleFastTask([]), '')
// 通过 console.log 输出此处的诊断或检查结果
console.log('Navigation simplification passed: all 7 roles, every single-menu permission, license recovery, and lossless Fast task projection.')

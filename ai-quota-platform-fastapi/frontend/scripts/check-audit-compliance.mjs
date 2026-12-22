/** 检查审计合规页面、接口、权限和 locale 的静态契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import path from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 ../src/utils/auditTaskPermissions.js 的正式接口，避免在本模块复制其实现
import { canLaunchAuditTask } from '../src/utils/auditTaskPermissions.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
/** 读取前端审计合规检查所需的源码文件。 */
const read = (relative) => fs.readFileSync(path.join(root, relative), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const auditLogs = read('src/views/platform/AuditLogs.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const panel = read('src/views/platform/AuditCompliancePanel.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = read('src/api/audit.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = read('src/stores/auth.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const navigation = read('src/router/navigation.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zh = JSON.parse(read('src/locales/zh-CN/compliance.json')).compliance
// 初始化或更新当前状态，供后续渲染和交互使用。
const en = JSON.parse(read('src/locales/en/compliance.json')).compliance

// 核对 auditLogs 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(auditLogs, /name="logs"/)
// 核对 auditLogs 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(auditLogs, /name="compliance"/)
// 核对 auditLogs 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(auditLogs, /v-if="canViewCompliance"/)
// 核对 auditLogs 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(auditLogs, /AuditCompliancePanel/)
// 核对 panel 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(panel, /status === 'incomplete'/)
// 核对 panel 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(panel, /responseType: 'blob'|downloadReport/)
// 核对 panel 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(panel, /canLaunchAuditTask/)
// 核对 panel、includes 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.ok(!panel.includes('audit.compliance.run'), 'retired permissions must not authorize audit tasks')
// 核对 panel 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(panel, /audit\.compliance/)
// 核对 panel 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(panel, /useLicensingCapabilities/)
// 每种任务都须通过组件检查及对应接口授权，不能用一个任务的权限执行另一种任务。
for (const [flag, route] of [
  ['canCreateVerification', 'create_integrity_verification'],
  ['canRetryVerification', 'retry_integrity_verification'],
  ['canCreateReport', 'create_compliance_report']
]) {
  // 核对 panel、includes、route 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.ok(panel.includes(`canLaunchAuditTask(authStore.user, '${route}')`))
  // 核对 panel、includes、flag 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.ok(panel.includes(`if (!await licenseGate.ensure('audit.compliance') || !${flag}.value) return`))
  // 核对 panel、includes、flag 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.ok(panel.includes(`v-if="${flag}`))
  // 核对 canLaunchAuditTask、role、route 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.equal(canLaunchAuditTask({ role: 'admin' }, route), true)
  // 核对 canLaunchAuditTask、role、route 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.equal(canLaunchAuditTask({ role: 'enterprise_owner' }, route), true)
  // 核对 canLaunchAuditTask、role、route 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.equal(canLaunchAuditTask({ role: 'operations_admin' }, route), false)
  // 核对 canLaunchAuditTask、route 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.equal(canLaunchAuditTask(null, route), false)
  // 逐项处理 ，限定本轮处理的输入范围
  for (const role of ['enterprise_owner', 'operations_admin']) {
    // 固定 user 的成员与顺序，使后续处理有明确输入范围
    const user = { role, custom_role_id: 7, custom_permissions: [`function.${route}`] }
    // 核对 canLaunchAuditTask、user、route 满足 check-audit-compliance 的回归契约，失败即停止验收
    assert.equal(canLaunchAuditTask(user, route), true)
    // 核对 canLaunchAuditTask、user、custom_permissions、route 满足 check-audit-compliance 的回归契约，失败即停止验收
    assert.equal(canLaunchAuditTask({ ...user, custom_permissions: [] }, route), false)
    // 核对 canLaunchAuditTask、user、custom_permissions、route 满足 check-audit-compliance 的回归契约，失败即停止验收
    assert.equal(canLaunchAuditTask({ ...user, custom_permissions: ['audit.compliance.run'] }, route), false)
    // 核对 canLaunchAuditTask、user、custom_permissions、route 满足 check-audit-compliance 的回归契约，失败即停止验收
    assert.equal(canLaunchAuditTask({ ...user, custom_permissions: ['function.list_users'] }, route), false)
  }
  // 核对 canLaunchAuditTask、role、custom_role_id、custom_permissions、route 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.equal(canLaunchAuditTask({ role: 'finance_admin', custom_role_id: 7, custom_permissions: [`function.${route}`] }, route), false)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const filter of ['user_id', 'resource_type', 'action', 'response_status', 'risk_rule', 'severity']) {
  // 核对 panel、includes、filter 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.ok(panel.includes(filter), `missing compliance report filter: ${filter}`)
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const enterpriseOwnerCapabilities = auth.match(/enterprise_owner:\s*\[([\s\S]*?)\n\s*\],/)?.[1] || ''
// 核对 enterpriseOwnerCapabilities 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(enterpriseOwnerCapabilities, /audit:compliance:read/)
// 核对 enterpriseOwnerCapabilities 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(enterpriseOwnerCapabilities, /audit:compliance:run/)
// 核对 auth 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.match(auth, /operations_admin:[^\n]+audit:compliance:read/)

// 遍历当前集合，逐项更新页面状态或输出。
for (const endpoint of [
  '/audit/compliance/summary',
  '/audit/integrity-verifications',
  '/audit/compliance-reports'
]) {
  // 核对 api、includes、endpoint 满足 check-audit-compliance 的回归契约，失败即停止验收
  assert.ok(api.includes(endpoint), `missing typed audit API: ${endpoint}`)
}
// 核对 navigation、includes 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.ok(!navigation.includes('/compliance-audit'), 'legacy compliance page must not return')
// 核对 api、includes 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.ok(!api.includes("'/compliance/"), 'legacy /compliance/* API alias must not return')
// 核对 Object、keys、zh、sort 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh).sort(), Object.keys(en).sort(), 'compliance locale keys must remain symmetric')
// 核对 Object、keys、zh、statuses、sort 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.statuses).sort(), Object.keys(en.statuses).sort())
// 核对 Object、keys、zh、reportTypes、sort 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.reportTypes).sort(), Object.keys(en.reportTypes).sort())
// 核对 Object、keys、zh、riskRules、sort 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.riskRules).sort(), Object.keys(en.riskRules).sort())
// 核对 Object、keys、zh、severities、sort 满足 check-audit-compliance 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.severities).sort(), Object.keys(en.severities).sort())

// 通过 console.log 输出此处的诊断或检查结果
console.log('Audit compliance smoke passed: retained audit logs, role-gated tab, async jobs, authenticated download, and symmetric locales.')

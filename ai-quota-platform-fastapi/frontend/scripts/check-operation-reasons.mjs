/** 检查操作原因 API、表单组件、路由和双语字典契约。 */
import fs from 'node:fs'
/** 读取操作原因 smoke 检查需要的源码或 locale 文件。 */
const read = path => fs.readFileSync(new URL(path, import.meta.url), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = read('../src/api/operationReasons.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const nav = read('../src/router/navigation.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const selector = read('../src/components/governance/OperationReasonSelect.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const management = read('../src/views/platform/OperationReasonManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const governance = read('../src/views/governance/QuotaGovernance.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const organization = read('../src/views/governance/OrganizationManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const reconciliation = read('../src/views/alerting/ReconciliationAlerts.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const types = read('../src/api/types.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zh = read('../src/locales/zh-CN/operation_reasons.json')
// 初始化或更新当前状态，供后续渲染和交互使用。
const en = read('../src/locales/en/operation_reasons.json')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zhIndex = read('../src/locales/zh-CN/index.ts')
// 初始化或更新当前状态，供后续渲染和交互使用。
const enIndex = read('../src/locales/en/index.ts')
// 遍历当前集合，逐项更新页面状态或输出。
for (const value of ['/operation-reasons/options','/operation-reasons','OperationReasonManagement','administratorRoles']) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!(api+nav+selector+management).includes(value)) throw new Error(`operation reason contract missing: ${value}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const legacy of ["reason_code: 'manual_allocation'","reason_code: 'manual_reclaim'",'manual_adjustment','project_adjustment_reclaim']) {
  // 根据当前状态选择对应的界面或交互分支。
  if ((governance+organization).includes(legacy)) throw new Error(`legacy operation reason remains: ${legacy}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const pattern of [/(?<!operation_)reason_code\s*:/, /\breason\s*:/]) {
  // 根据当前状态选择对应的界面或交互分支。
  if (pattern.test(governance+organization)) throw new Error(String(pattern))
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const legacyComment of ['audit.allocateProject', 'audit.adjustProject', 'audit.allocateDepartment', 'audit.closeProject']) {
  // 根据当前状态选择对应的界面或交互分支。
  if ((governance+organization).includes(legacyComment)) throw new Error(legacyComment)
}
// 根据当前状态选择对应的界面或交互分支。
if (reconciliation.includes('row.reason_code') || reconciliation.includes('prop="reason_code"')) throw new Error('reconciliation still reads reason_code')
// 根据当前状态选择对应的界面或交互分支。
if (!organization.includes('OperationReasonSelect') || !governance.includes('OperationReasonSelect')) throw new Error('business forms do not use OperationReasonSelect')
// 根据当前状态选择对应的界面或交互分支。
if (types.includes('operation_reason') || types.includes('manual_adjustment')) throw new Error('dynamic operation reasons leaked into types.js')
// 遍历当前集合，逐项更新页面状态或输出。
for (const key of ['quota_allocation','project_close','notePolicy']) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!(zh+en).includes(key)) throw new Error(`operation reason locale key missing: ${key}`)
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const index of [zhIndex, enIndex]) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!index.includes('...operationReasons')) throw new Error('operation reason locale is not registered')
}
// 遍历当前集合，逐项更新页面状态或输出。
for (const value of ["disabled", "clearable", "loaded", "emptyOptionsHelp"]) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!selector.includes(value)) throw new Error(`selector behavior missing: ${value}`)
}
// 根据当前状态选择对应的界面或交互分支。
if (!selector.includes("emit('change', option)")) throw new Error("selector does not expose the complete option")
// 根据当前状态选择对应的界面或交互分支。
if (!/\.operation-reason-select\s*\{[^}]*width:\s*100%/.test(selector)) throw new Error('selector container must fill the form width')
// 根据当前状态选择对应的界面或交互分支。
if (!/\.operation-reason-select\s+:deep\(\.el-select\)\s*\{[^}]*width:\s*100%/.test(selector)) throw new Error('selector control must fill the form width')
// 遍历当前集合，逐项更新页面状态或输出。
for (const value of ["status", "replacement_default_id", "expected_version", "sort_order", "updated_at", "updated_by_user_id"]) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!management.includes(value)) throw new Error(`management behavior missing: ${value}`)
}
// 根据当前状态选择对应的界面或交互分支。
if (management.includes("@click=\"delete") || management.includes("operationReasons.delete")) throw new Error("management page must not expose delete")
// 根据当前状态选择对应的界面或交互分支。
if (management.includes("common.actions")) throw new Error("management page references a missing common locale key")
// 根据当前状态选择对应的界面或交互分支。
if (!governance.includes("notePolicy") || !organization.includes("notePolicy")) throw new Error("business forms do not enforce note policy")
// 根据当前状态选择对应的界面或交互分支。
if (!types.includes("Object.freeze(['active_http', 'response_header', 'manual'])")) throw new Error("WINDOW_SOURCES contract drifted")
// 通过 console.log 输出此处的诊断或检查结果
console.log('operation reason smoke passed')

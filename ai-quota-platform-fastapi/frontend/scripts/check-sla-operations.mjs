/** 检查 SLA 运维页面、API、权限、locale 和遗留代码清理。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const page = fs.readFileSync('src/views/analytics/SlaOperations.vue', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = fs.readFileSync('src/api/sla.js', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const navigation = fs.readFileSync('src/router/navigation.js', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const middleware = fs.readFileSync('../app/core/middleware.py', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zh = JSON.parse(fs.readFileSync('src/locales/zh-CN/sla.json', 'utf8'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const en = JSON.parse(fs.readFileSync('src/locales/en/sla.json', 'utf8'))

// 遍历当前集合，逐项更新页面状态或输出。
for (const path of [
  '/operations/sla/summary',
  '/operations/sla/trends',
  '/operations/sla/account-health',
  '/operations/sla/probes',
  '/operations/sla/events',
  '/operations/sla/reports'
]) assert.ok(api.includes(path), `missing SLA API client path: ${path}`)

// 遍历当前集合，逐项更新页面状态或输出。
for (const capability of [
  'LineChart',
  'runProbe',
  'previewReport',
  'generateReport',
  'scheduleReport',
  'downloadReport'
]) assert.ok(page.includes(capability), `missing SLA page capability: ${capability}`)

// 核对 navigation、includes 满足 check-sla-operations 的回归契约，失败即停止验收
assert.ok(navigation.includes("path: '/sla-operations'"))
// 核对 navigation、includes 满足 check-sla-operations 的回归契约，失败即停止验收
assert.ok(navigation.includes("name: 'SlaOperations'"))
// 核对 navigation、includes 满足 check-sla-operations 的回归契约，失败即停止验收
assert.ok(navigation.includes('slaReadRoles'))
// 核对 middleware、includes 满足 check-sla-operations 的回归契约，失败即停止验收
assert.ok(middleware.includes('/api/v1/operations/sla/probes'))
// 核对 middleware、includes 满足 check-sla-operations 的回归契约，失败即停止验收
assert.ok(!middleware.includes('/api/v1/sla/health/check'))
// 核对 Object、keys、zh、sla、sort 满足 check-sla-operations 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.sla).sort(), Object.keys(en.sla).sort())
// 核对 Object、keys、zh、sla、tabs 满足 check-sla-operations 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.sla.tabs).sort(), Object.keys(en.sla.tabs).sort())
// 核对 Object、keys、zh、sla、filters 满足 check-sla-operations 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.sla.filters).sort(), Object.keys(en.sla.filters).sort())
// 核对 Object、keys、zh、sla、columns 满足 check-sla-operations 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.sla.columns).sort(), Object.keys(en.sla.columns).sort())
// 核对 Object、keys、zh、sla、status 满足 check-sla-operations 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.sla.status).sort(), Object.keys(en.sla.status).sort())

// 通过 console.log 输出此处的诊断或检查结果
console.log('SLA operations page, API, role, locale, and legacy cleanup checks passed.')

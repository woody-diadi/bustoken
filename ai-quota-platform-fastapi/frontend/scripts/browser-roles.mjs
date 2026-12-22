/** Exercise the built SPA in a real local browser with synthetic API data. */
import assert from 'node:assert/strict'
import { checkApprovalQuota } from './browser-approval-quota.mjs'
import { checkExportDelivery } from './browser-export-delivery.mjs'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile, mkdir, writeFile } from 'node:fs/promises'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { existsSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, extname, resolve, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath, pathToFileURL } from 'node:url'
// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ? pathToFileURL(process.env.PLAYWRIGHT_MODULE).href : '../../docs/flowcharts/node_modules/playwright/index.mjs')

// 使用生产构建与真实路由，网络仅允许本地静态资源和显式模拟接口。
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 resolve 准备 dist，供后续回归核对使用
const dist = resolve(root, 'dist')
// 经 resolve 准备 output，供后续回归核对使用
const output = resolve(root, '../var/local-hardening/browser')
// 通过 mkdir 完成 browser-roles 此阶段的边界操作
await mkdir(output, { recursive: true })
// 核对 existsSync、resolve、dist 满足 browser-roles 的回归契约，失败即停止验收
assert.ok(existsSync(resolve(dist, 'index.html')), 'Build the frontend before browser checks')
// 固定 types 的成员与顺序，使后续处理有明确输入范围
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png' }
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (request, response) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 decodeURIComponent 准备 pathname，供后续回归核对使用
    const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname)
    // 经 resolve 准备 target，供后续回归核对使用
    let target = resolve(dist, '.' + pathname)
    // 根据 target、startsWith、dist、sep 区分处理路径，只推进当前适用的逻辑
    if (!target.startsWith(dist + sep)) target = resolve(dist, 'index.html')
    // 根据 extname、target 区分处理路径，只推进当前适用的逻辑
    if (!extname(target)) target = resolve(dist, 'index.html')
    // 经 readFile 准备 bytes，供后续回归核对使用
    const bytes = await readFile(target)
    // 通过 response.writeHead 完成 browser-roles 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' })
    // 通过 response.end 完成 browser-roles 此阶段的边界操作
    response.end(bytes)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 通过 response.writeHead 完成 browser-roles 此阶段的边界操作
    response.writeHead(404)
    // 通过 response.end 完成 browser-roles 此阶段的边界操作
    response.end()
  }
})
// 通过 Promise 完成 browser-roles 此阶段的边界操作
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
// 保存 origin 的阶段状态，供 browser-roles 后续判断与输出使用
const origin = 'http://127.0.0.1:' + server.address().port
// 固定测试依赖提供浏览器控制，Windows 默认使用已安装 Edge，也支持显式浏览器路径。
const options = { headless: true }
// 根据 process、env、BROWSER_EXECUTABLE 区分处理路径，只推进当前适用的逻辑
if (process.env.BROWSER_EXECUTABLE) options.executablePath = process.env.BROWSER_EXECUTABLE
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else if (process.platform === 'win32') options.channel = 'msedge'
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch(options)
// 固定 results 的成员与顺序，使后续处理有明确输入范围
const results = []
// 固定 pageErrors 的成员与顺序，使后续处理有明确输入范围
const pageErrors = []
// 固定 roles 的成员与顺序，使后续处理有明确输入范围
const roles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee']
// 权限预期来自独立验收矩阵，不能调用被测 canAccessNavigation 计算期望值。
const checks = [
  ['/quota-eq-catalogs', 'quotaEqCatalogs', ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']],
  ['/quota-eq-valuation', 'quotaEqValuation', ['admin']],
  ['/system-management', 'systemConfig', ['admin', 'enterprise_owner']],
  ['/users', 'users', ['admin', 'enterprise_owner', 'department_admin']],
  ['/supply', 'supplyAccounts', ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin']],
  ['/cost-management', 'costManagement', ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin']],
  ['/routing', 'routing', ['admin', 'enterprise_owner', 'finance_admin']]
]

/** Seed an isolated synthetic session without touching any deployed application. */
async function contextFor(role, language = 'zh-CN', custom = false) {
  // 经 browser.newContext 准备 context，供后续回归核对使用
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  // 全局授权状态只能由管理员布局请求，普通角色不应读取部署人数。
  context.licensingStatusRequests = 0
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7001, username: 'synthetic-' + role, role, enterprise_id: role === 'admin' ? null : 700,
    enterprise_name: 'Synthetic enterprise', is_active: true,
    ...(custom ? { custom_role_id: 9, custom_permissions: ['menu.approval_management'] } : {}) }
  // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
  const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
  // 通过 context.addInitScript 完成 browser-roles 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user))
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('token', token)
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('language', language)
  }, { user, token, language })
  // 模拟只读最小数据；任何外部域名或写请求都中止并计入失败。
  await context.route('**/*', async route => {
    // 经 route.request 准备 request，供后续回归核对使用
    const request = route.request()
    // 经 URL 准备 url，供后续回归核对使用
    const url = new URL(request.url())
    // 根据 url、origin 区分处理路径，只推进当前适用的逻辑
    if (url.origin !== origin) throw new Error('Unexpected external request: ' + url.origin)
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 核对 request、method 满足 browser-roles 的回归契约，失败即停止验收
    assert.equal(request.method(), 'GET', 'Browser navigation must not mutate business data')
    // 固定 data 的成员与顺序，使后续处理有明确输入范围
    let data = { items: [], data: [], total: 0, unread_count: 0 }
    // 根据 test、url、pathname 区分处理路径，只推进当前适用的逻辑
    if (/approval\/(templates|requests)$/.test(url.pathname)) data = []
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/approval/workflows/status')) data = {}
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/user/language')) data = { language }
    // 根据 url、pathname、includes 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
    // 根据 url、pathname、includes 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.includes('/auth/profile')) data = user
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/licensing/status')) {
      // 同步 context.licensingStatusRequests 的阶段状态，使后续读取反映本次处理结果
      context.licensingStatusRequests += 1
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = { license_verification: 'verified', expires_at: null, user_limit_exceeded: false }
    }
    // 通过 route.fulfill 完成 browser-roles 此阶段的边界操作
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
  })
  // 将 context 交还调用方，结束本次处理路径
  return context
}

// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 保存 labels 的阶段状态，供 browser-roles 后续判断与输出使用
    const labels = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'menu.json'), 'utf8')).menu
    // 保存 simplifiedLabels 的阶段状态，供 browser-roles 后续判断与输出使用
    const simplifiedLabels = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'simplification.json'), 'utf8')).simplification
    // 保存 approvalLabels 的阶段状态，供 browser-roles 后续判断与输出使用
    const approvalLabels = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'approvals.json'), 'utf8')).approvals
    // 按当前语言核对可访问名称，覆盖提示和折叠后的反向动作。
    const shellLabels = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'runtime.json'), 'utf8')).shell
    // 逐项处理 roles，限定本轮处理的输入范围
    for (const role of roles) {
      // 经 contextFor 准备 context，供后续回归核对使用
      const context = await contextFor(role, language)
      // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
      try {
        // 经 context.newPage 准备 page，供后续回归核对使用
        const page = await context.newPage()
        // 通过 page.on 完成 browser-roles 此阶段的边界操作
        page.on('pageerror', error => pageErrors.push({ role, language, message: error.message }))
        // 通过 page.goto 完成 browser-roles 此阶段的边界操作
        await page.goto(origin + '/dashboard')
        // 通过 page.locator('.sidebar .el-menu').waitFor 完成 browser-roles 此阶段的边界操作
        await page.locator('.sidebar .el-menu').waitFor()
        // 等企业品牌异步应用完成后再验收，确保它没有覆盖路由标题。
        if (role !== 'admin') {
          // 通过 page.waitForFunction 完成 browser-roles 此阶段的边界操作
          await page.waitForFunction(() => document.documentElement.dataset.brandName === 'Synthetic Bustoken')
        }
        // 导航元信息同样必须本地化，不能只有侧栏翻译正确。
        assert.ok((await page.title()).includes(labels.resourceOverview), role + ' localized document title')
        // 核对 page、locator、innerText、includes、labels 满足 browser-roles 的回归契约，失败即停止验收
        assert.ok((await page.locator('.el-breadcrumb').innerText()).includes(labels.resourceOverview))
        // 经 results.push 累积本轮成员，让后续处理使用完整列表
        results.push({ role, language, kind: 'localized-title', path: '/dashboard', passed: true })

        // 操作实际按钮而非检查模板文本，确保英文提示与屏幕阅读器名称都正确。
        const collapse = page.locator('.sidebar').getByRole('button', { name: shellLabels.collapseNavigation, exact: true })
        // 核对 collapse、getAttribute 满足 browser-roles 的回归契约，失败即停止验收
        assert.equal(await collapse.getAttribute('title'), shellLabels.collapseNavigation)
        // 通过 collapse.click 完成 browser-roles 此阶段的边界操作
        await collapse.click()
        // 经 page.locator('.sidebar').getByRole 准备 expand，供后续回归核对使用
        const expand = page.locator('.sidebar').getByRole('button', { name: shellLabels.expandNavigation, exact: true })
        // 通过 expand.waitFor 完成 browser-roles 此阶段的边界操作
        await expand.waitFor()
        // 核对 expand、getAttribute 满足 browser-roles 的回归契约，失败即停止验收
        assert.equal(await expand.getAttribute('title'), shellLabels.expandNavigation)
        // 通过 expand.click 完成 browser-roles 此阶段的边界操作
        await expand.click()
        // 通过 collapse.waitFor 完成 browser-roles 此阶段的边界操作
        await collapse.waitFor()
        // 经 results.push 累积本轮成员，让后续处理使用完整列表
        results.push({ role, language, kind: 'localized-sidebar-toggle', passed: true })

        // 验证可见菜单，同时实际点击所有角色均可访问的审批页面。
        for (const [path, label, allowed] of checks) {
          if (path === '/quota-eq-catalogs') continue // Collection entry lives in the supply subnavigation.
          // 经 page.locator('.sidebar').getByRole 准备 menu，供后续回归核对使用
          const menu = page.locator('.sidebar').getByRole('menuitem', { name: label === 'supplyAccounts' ? simplifiedLabels.supplyHub : label === 'users' ? simplifiedLabels.people : labels[label], exact: true })
          // 核对 menu、count 满足 browser-roles 的回归契约，失败即停止验收
          assert.equal(await menu.count(), allowed.includes(role) ? 1 : 0, role + ' menu ' + path)
          // 经 results.push 累积本轮成员，让后续处理使用完整列表
          results.push({ role, language, kind: 'menu', path, passed: true })
        }
        // 通过 page.locator('.sidebar').getByRole('menuitem', { name: labels.approva… 完成 browser-roles 此阶段的边界操作
        await page.locator('.sidebar').getByRole('menuitem', { name: labels.approvals, exact: true }).click()
        // 通过 page.waitForURL 完成 browser-roles 此阶段的边界操作
        await page.waitForURL(origin + '/approvals')
        // 通过 page.locator('.main-content .el-tabs').waitFor 完成 browser-roles 此阶段的边界操作
        await page.locator('.main-content .el-tabs').waitFor()
        // 模板写入操作只对管理员和企业主展示，其他五种角色不得出现入口。
        const createButton = page.getByRole('button', { name: approvalLabels.createTemplate, exact: true })
        // 核对 createButton、count 满足 browser-roles 的回归契约，失败即停止验收
        assert.equal(await createButton.count(), ['admin', 'enterprise_owner'].includes(role) ? 1 : 0)
        // 经 results.push 累积本轮成员，让后续处理使用完整列表
        results.push({ role, language, kind: 'write-action-visibility', path: '/approvals/templates', passed: true })

        // 经 results.push 累积本轮成员，让后续处理使用完整列表
        results.push({ role, language, kind: 'click', path: '/approvals', passed: true })
        // 低权限角色直接输入受限 URL 必须被路由守卫重定向。
        for (const [path, , allowed] of checks) {
          // 根据 allowed、includes、role 区分处理路径，只推进当前适用的逻辑
          if (allowed.includes(role)) continue
          // 通过 page.goto 完成 browser-roles 此阶段的边界操作
          await page.goto(origin + path)
          // 通过 page.waitForURL 完成 browser-roles 此阶段的边界操作
          await page.waitForURL(origin + '/dashboard')
          // 通过 page.locator('.sidebar .el-menu').waitFor 完成 browser-roles 此阶段的边界操作
          await page.locator('.sidebar .el-menu').waitFor()
          // 经 results.push 累积本轮成员，让后续处理使用完整列表
          results.push({ role, language, kind: 'direct-denial', path, passed: true })
        }
        // 根据 role 区分处理路径，只推进当前适用的逻辑
        if (role === 'employee' || role === 'admin') {
          // 通过 page.screenshot 完成 browser-roles 此阶段的边界操作
          await page.screenshot({ path: resolve(output, role + '-' + language + '.png'), fullPage: true })
        }
        // 真实布局的后台请求与可见提醒均按角色隔离，不仅检查菜单元信息。
        assert.equal(context.licensingStatusRequests > 0, role === 'admin')
        // 核对 page、locator、count 满足 browser-roles 的回归契约，失败即停止验收
        assert.equal(await page.locator('.licensing-lifecycle-notice').count(), 0)
        // 经 results.push 累积本轮成员，让后续处理使用完整列表
        results.push({ role, language, kind: 'licensing-status-privacy', passed: true })
      // 无论受保护步骤成功或失败，均在此完成最终收尾
      } finally {
        // 通过 context.close 完成 browser-roles 此阶段的边界操作
        await context.close()
      }
    }
  }
  // 部门空值必须在页面拦截；合法创建与编辑只提交给隔离的内存 API。
  for (const language of ['zh-CN', 'en']) {
    // 保存 labels 的阶段状态，供 browser-roles 后续判断与输出使用
    const labels = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'runtime.json'), 'utf8')).organization
    // 保存 common 的阶段状态，供 browser-roles 后续判断与输出使用
    const common = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'common.json'), 'utf8')).common
    // 经 contextFor 准备 owner，供后续回归核对使用
    const owner = await contextFor('enterprise_owner', language)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 每个浏览器会话各自保存部门及写请求，不能接触部署数据。
      const writes = []
      // 固定 departments 的成员与顺序，使后续处理有明确输入范围
      const departments = []
      // 通过 owner.route 完成 browser-roles 此阶段的边界操作
      await owner.route('**/api/v1/departments**', async route => {
        // 经 route.request 准备 request，供后续回归核对使用
        const request = route.request()
        // 保存 pathname 的阶段状态，供 browser-roles 后续判断与输出使用
        const pathname = new URL(request.url()).pathname
        // 根据 test、pathname 区分处理路径，只推进当前适用的逻辑
        if (!/^\/api\/v1\/departments(?:\/\d+)?$/.test(pathname)) return route.fallback()
        // 固定 data 的成员与顺序，使后续处理有明确输入范围
        let data = { items: departments, total: departments.length }
        // 根据 request、method 区分处理路径，只推进当前适用的逻辑
        if (request.method() !== 'GET') {
          // 仅允许本用例需要的 POST/PATCH，其余方法仍视为越界请求。
          assert.ok(['POST', 'PATCH'].includes(request.method()))
          // 经 request.postDataJSON 准备 body，供后续回归核对使用
          const body = request.postDataJSON()
          // 经 writes.push 累积本轮成员，让后续处理使用完整列表
          writes.push({ method: request.method(), body })
          // 根据 request、method 区分处理路径，只推进当前适用的逻辑
          if (request.method() === 'POST') departments.push({ id: 9001, status: 'active', ...body })
          // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
          else Object.assign(departments[0], body)
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = departments[0]
        }
        // 通过 route.fulfill 完成 browser-roles 此阶段的边界操作
        await route.fulfill({ status: request.method() === 'POST' ? 201 : 200, contentType: 'application/json',
          body: JSON.stringify({ code: 200, data }) })
      })
      // 经 owner.newPage 准备 page，供后续回归核对使用
      const page = await owner.newPage()
      // 通过 page.on 完成 browser-roles 此阶段的边界操作
      page.on('pageerror', error => pageErrors.push({ role: 'enterprise_owner', language, message: error.message }))
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/organization')
      // 通过 page.getByRole('button', { name: labels.actions.createDepartment, exa… 完成 browser-roles 此阶段的边界操作
      await page.getByRole('button', { name: labels.actions.createDepartment, exact: true }).click()
      // 经 page.getByRole 准备 create，供后续回归核对使用
      const create = page.getByRole('dialog', { name: labels.dialogs.createDepartment, exact: true })
      // 通过 create.getByRole('button', { name: common.save, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await create.getByRole('button', { name: common.save, exact: true }).click()
      // 通过 create.locator('.el-form-item__error').nth(1).waitFor 完成 browser-roles 此阶段的边界操作
      await create.locator('.el-form-item__error').nth(1).waitFor()
      // 核对 writes、length 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes.length, 0, 'Empty department must not send a request')
      // 纯空白和空字符串使用相同规则，并在字段旁显示当前语言的提示。
      await create.getByLabel(labels.fields.code, { exact: true }).fill('   ')
      // 通过 create.getByLabel(labels.fields.name, { exact: true }).fill 完成 browser-roles 此阶段的边界操作
      await create.getByLabel(labels.fields.name, { exact: true }).fill('   ')
      // 通过 create.getByRole('button', { name: common.save, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await create.getByRole('button', { name: common.save, exact: true }).click()
      // 核对 create、locator、first、innerText 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(await create.locator('.el-form-item__error').first().innerText(), labels.messages.departmentCodeInvalid)
      // 核对 writes、length 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes.length, 0, 'Whitespace department must not send a request')
      // 重新打开不能保留上次的校验错误。
      await create.getByRole('button', { name: common.cancel, exact: true }).click()
      // 通过 create.waitFor 完成 browser-roles 此阶段的边界操作
      await create.waitFor({ state: 'hidden' })
      // 通过 page.getByRole('button', { name: labels.actions.createDepartment, exa… 完成 browser-roles 此阶段的边界操作
      await page.getByRole('button', { name: labels.actions.createDepartment, exact: true }).click()
      // 通过 create.waitFor 完成 browser-roles 此阶段的边界操作
      await create.waitFor()
      // 核对 create、locator、count 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(await create.locator('.el-form-item__error').count(), 0)
      // 通过 create.getByLabel(labels.fields.code, { exact: true }).fill 完成 browser-roles 此阶段的边界操作
      await create.getByLabel(labels.fields.code, { exact: true }).fill('  engineering  ')
      // 通过 create.getByLabel(labels.fields.name, { exact: true }).fill 完成 browser-roles 此阶段的边界操作
      await create.getByLabel(labels.fields.name, { exact: true }).fill('  Engineering  ')
      // 通过 Promise.all 完成 browser-roles 此阶段的边界操作
      await Promise.all([
        page.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/departments')),
        create.getByRole('button', { name: common.save, exact: true }).click()
      ])
      // 通过 create.waitFor 完成 browser-roles 此阶段的边界操作
      await create.waitFor({ state: 'hidden' })
      // 核对 writes、body、code 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes[0].body.code, 'engineering')
      // 核对 writes、body、name 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes[0].body.name, 'Engineering')
      // 编辑同样拒绝空名称，且不向后端发送不可编辑的编码。
      const row = page.locator('.el-table__row').filter({ hasText: 'engineering' })
      // 通过 row.getByRole('button', { name: common.edit, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await row.getByRole('button', { name: common.edit, exact: true }).click()
      // 经 page.getByRole 准备 edit，供后续回归核对使用
      const edit = page.getByRole('dialog', { name: labels.dialogs.editDepartment, exact: true })
      // 通过 edit.getByLabel(labels.fields.name, { exact: true }).fill 完成 browser-roles 此阶段的边界操作
      await edit.getByLabel(labels.fields.name, { exact: true }).fill('   ')
      // 通过 edit.getByRole('button', { name: common.save, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await edit.getByRole('button', { name: common.save, exact: true }).click()
      // 通过 edit.locator('.el-form-item__error').waitFor 完成 browser-roles 此阶段的边界操作
      await edit.locator('.el-form-item__error').waitFor()
      // 核对 writes、length 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes.length, 1)
      // 通过 edit.getByLabel(labels.fields.name, { exact: true }).fill 完成 browser-roles 此阶段的边界操作
      await edit.getByLabel(labels.fields.name, { exact: true }).fill('  Renamed  ')
      // 通过 Promise.all 完成 browser-roles 此阶段的边界操作
      await Promise.all([
        page.waitForResponse(response => response.request().method() === 'PATCH'),
        edit.getByRole('button', { name: common.save, exact: true }).click()
      ])
      // 通过 edit.waitFor 完成 browser-roles 此阶段的边界操作
      await edit.waitFor({ state: 'hidden' })
      // 核对 writes、body、name 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes[1].body.name, 'Renamed')
      // 核对 writes、body、code 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(writes[1].body.code, undefined)
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'enterprise_owner', language, kind: 'department-form-validation', passed: true })
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 每轮独立销毁内存 API 状态和浏览器身份。
      await owner.close()
    }

    // 无用户管理权限时不得发起用户查询；自己的姓名只可来自当前已认证身份。
    const manager = await contextFor('project_manager', language)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 保存 deniedLookups 的阶段状态，供 browser-roles 后续判断与输出使用
      let deniedLookups = 0
      // 通过 manager.route 完成 browser-roles 此阶段的边界操作
      await manager.route('**/api/v1/users**', async route => {
        // 同步 deniedLookups 的阶段状态，使后续读取反映本次处理结果
        deniedLookups += 1
        // 通过 route.fulfill 完成 browser-roles 此阶段的边界操作
        await route.fulfill({ status: 403, contentType: 'application/json',
          body: JSON.stringify({ code: 403, message: 'Forbidden', data: { error_code: 'capability_forbidden' } }) })
      })
      // 通过 manager.route 完成 browser-roles 此阶段的边界操作
      await manager.route('**/api/v1/projects**', route => route.fulfill({ status: 200, contentType: 'application/json',
        body: JSON.stringify({ code: 200, data: { total: 2, items: [
          { id: 9101, code: 'owned-project', name: 'Owned project', project_manager_id: '7001', lifecycle: 'planned' },
          { id: 9102, code: 'unknown-owner', name: 'Unknown owner', project_manager_id: 7999, lifecycle: 'planned' }
        ] } }) }))
      // 经 manager.newPage 准备 page，供后续回归核对使用
      const page = await manager.newPage()
      // 通过 page.on 完成 browser-roles 此阶段的边界操作
      page.on('pageerror', error => pageErrors.push({ role: 'project_manager', language, message: error.message }))
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/organization')
      // 通过 page.getByRole('tab', { name: labels.tabs.projects, exact: true }).cl… 完成 browser-roles 此阶段的边界操作
      await page.getByRole('tab', { name: labels.tabs.projects, exact: true }).click()
      // 经 page.locator('.el-table__row').filter 准备 ownRow，供后续回归核对使用
      const ownRow = page.locator('.el-table__row').filter({ hasText: 'owned-project' })
      // 通过 ownRow.getByText('synthetic-project_manager', { exact: true }).waitFor 完成 browser-roles 此阶段的边界操作
      await ownRow.getByText('synthetic-project_manager', { exact: true }).waitFor()
      // 等待加载完成后确认权限守卫跳过用户查询，不能靠捕获 403 绕过守卫。
      await page.waitForFunction(() => !document.querySelector('.el-loading-mask'))
      // 核对 deniedLookups 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(deniedLookups, 0, 'Project managers must not request the forbidden user directory')
      // 经 page.locator('.el-table__row').filter 准备 unknownRow，供后续回归核对使用
      const unknownRow = page.locator('.el-table__row').filter({ hasText: 'unknown-owner' })
      // 从可见表头定位负责人列，其他空字段不能干扰姓名回退断言。
      const headers = await page.locator('#pane-projects th').allTextContents()
      // 经 headers.findIndex 准备 managerColumn，供后续回归核对使用
      const managerColumn = headers.findIndex(label => label.trim() === labels.columns.projectManager)
      // 核对 managerColumn 满足 browser-roles 的回归契约，失败即停止验收
      assert.ok(managerColumn >= 0)
      // 核对 unknownRow、locator、nth、managerColumn、innerText 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal((await unknownRow.locator('td').nth(managerColumn).innerText()).trim(), '—')
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'project_manager', language, kind: 'own-name-without-user-lookup', passed: true })
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 通过 manager.close 完成 browser-roles 此阶段的边界操作
      await manager.close()
    }
  }

  // 生命周期提示在不同后台页面持续可见；离线续期通过真实预览/导入 UI 即时恢复。
  for (const language of ['zh-CN', 'en']) {
    // 保存 labels 的阶段状态，供 browser-roles 后续判断与输出使用
    const labels = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'licensing.json'), 'utf8')).licensing
    // 经 contextFor 准备 context，供后续回归核对使用
    const context = await contextFor('admin', language)
    // 保存 expiresAt 的阶段状态，供 browser-roles 后续判断与输出使用
    let expiresAt = Math.floor(Date.now() / 1000) + 20 * 86400
    // 固定 snapshot 的成员与顺序，使后续处理有明确输入范围
    let snapshot = { license_verification: 'verified', expires_at: expiresAt, user_limit_exceeded: false,
      effective_edition: 'commercial', verification_error_code: null, user_count: 4, authorized_user_limit: 20,
      community_user_limit: 5, deployment_id: 'fa5bdb34-93c1-401a-95b7-01c025a5c20a',
      accepted_revision: 11, installation_version: 2, authorized_components: [] }
    // 保存 unavailable 的阶段状态，供 browser-roles 后续判断与输出使用；保存 imports 的阶段状态，供 browser-roles 后续判断与输出使用
    let unavailable = false, imports = 0
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 仅本会话的模拟许可接口接受预览与导入；其他写请求仍由基础路由拒绝。
      await context.route('**/api/v1/licensing/**', async route => {
        // 经 route.request 准备 request，供后续回归核对使用
        const request = route.request()
        // 经 new URL(request.url()).pathname.split('/').at 准备 endpoint，供后续回归核对使用
        const endpoint = new URL(request.url()).pathname.split('/').at(-1)
        // 预留 data 的阶段状态，由实际命中的处理路径决定其内容
        let data
        // 根据 request、method、endpoint 区分处理路径，只推进当前适用的逻辑
        if (request.method() === 'GET' && endpoint === 'status') {
          // 根据 unavailable 区分处理路径，只推进当前适用的逻辑
          if (unavailable) return route.fulfill({ status: 503, contentType: 'application/json',
            body: JSON.stringify({ code: 503, message: 'Synthetic unavailable' }) })
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = snapshot
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        } else if (request.method() === 'GET' && endpoint === 'components') data = { components: [] }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (request.method() === 'GET' && endpoint === 'capabilities') {
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = { actions: { 'model.inference': { allowed: snapshot.license_verification === 'verified',
            reason_code: snapshot.verification_error_code } } }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        } else if (request.method() === 'POST' && endpoint === 'preview') {
          // 核对 request、postDataJSON、document 满足 browser-roles 的回归契约，失败即停止验收
          assert.equal(request.postDataJSON().document, '{"synthetic":"renewal"}')
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = { revision: 12, authorized_user_limit: 20, user_count: 4, user_limit_exceeded: false,
            expires_at: expiresAt, added_components: [], removed_components: [], retained_components: [],
            installation_version: 2, preview_hash: 'a'.repeat(64) }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        } else if (request.method() === 'POST' && endpoint === 'import') {
          // 核对 request、postDataJSON 满足 browser-roles 的回归契约，失败即停止验收
          assert.deepEqual(request.postDataJSON(), { document: '{"synthetic":"renewal"}',
            expected_version: 2, preview_hash: 'a'.repeat(64) })
          // 同步 imports 的阶段状态，使后续读取反映本次处理结果
          imports += 1
          // 同步 snapshot 的阶段状态，使后续读取反映本次处理结果
          snapshot = { ...snapshot, license_verification: 'verified', verification_error_code: null,
            expires_at: expiresAt, accepted_revision: 12, installation_version: 3 }
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = snapshot
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        } else assert.fail('Unexpected synthetic licensing request: ' + request.method() + ' ' + endpoint)
        // 通过 route.fulfill 完成 browser-roles 此阶段的边界操作
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
      })
      // 经 context.newPage 准备 page，供后续回归核对使用
      const page = await context.newPage()
      // 通过 page.on 完成 browser-roles 此阶段的边界操作
      page.on('pageerror', error => pageErrors.push({ role: 'admin', language, message: error.message }))
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/dashboard')
      // 经 page.locator 准备 banner，供后续回归核对使用
      const banner = page.locator('.licensing-lifecycle-notice')
      // 通过 banner.getByText(labels.lifecycle.expiring.replace('{days}', '20'), {… 完成 browser-roles 此阶段的边界操作
      await banner.getByText(labels.lifecycle.expiring.replace('{days}', '20'), { exact: true }).waitFor()
      // 核对 banner、innerText、includes、labels、lifecycle 满足 browser-roles 的回归契约，失败即停止验收
      assert.ok((await banner.innerText()).includes(labels.lifecycle.contact))
      // 核对 banner、getAttribute、includes 满足 browser-roles 的回归契约，失败即停止验收
      assert.ok((await banner.getAttribute('class')).includes('el-alert--info'))
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'admin', language, kind: 'licensing-30-day-reminder', passed: true })

      // 在第二个子页面展示加强提示，随后超额和到期均为错误且保留管理链接。
      snapshot = { ...snapshot, expires_at: Math.floor(Date.now() / 1000) + 6 * 86400 }
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/users')
      // 通过 banner.getByText(labels.lifecycle.urgent.replace('{days}', '6'), { ex… 完成 browser-roles 此阶段的边界操作
      await banner.getByText(labels.lifecycle.urgent.replace('{days}', '6'), { exact: true }).waitFor()
      // 核对 banner、getAttribute、includes 满足 browser-roles 的回归契约，失败即停止验收
      assert.ok((await banner.getAttribute('class')).includes('el-alert--warning'))
      // 通过 page.screenshot 完成 browser-roles 此阶段的边界操作
      await page.screenshot({ path: resolve(output, 'licensing-lifecycle-' + language + '.png'), fullPage: true })
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'admin', language, kind: 'licensing-7-day-global-reminder', passed: true })
      // 同步 snapshot 的阶段状态，使后续读取反映本次处理结果
      snapshot = { ...snapshot, user_limit_exceeded: true }
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/dashboard')
      // 通过 banner.getByText(labels.reasons.LICENSE_USER_LIMIT_EXCEEDED, { exact:… 完成 browser-roles 此阶段的边界操作
      await banner.getByText(labels.reasons.LICENSE_USER_LIMIT_EXCEEDED, { exact: true }).waitFor()
      // 核对 banner、getAttribute、includes 满足 browser-roles 的回归契约，失败即停止验收
      assert.ok((await banner.getAttribute('class')).includes('el-alert--error'))
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'admin', language, kind: 'licensing-over-limit-error', passed: true })

      // 同步 snapshot 的阶段状态，使后续读取反映本次处理结果
      snapshot = { ...snapshot, license_verification: 'expired', verification_error_code: 'LICENSE_EXPIRED',
        user_limit_exceeded: false, expires_at: null }
      // 同步 expiresAt 的阶段状态，使后续读取反映本次处理结果
      expiresAt = Math.floor(Date.now() / 1000) + 60 * 86400
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/dashboard')
      // 通过 banner.getByText(labels.reasons.LICENSE_EXPIRED, { exact: true }).wai… 完成 browser-roles 此阶段的边界操作
      await banner.getByText(labels.reasons.LICENSE_EXPIRED, { exact: true }).waitFor()
      // 通过 banner.getByRole('link', { name: labels.openManagement, exact: true }… 完成 browser-roles 此阶段的边界操作
      await banner.getByRole('link', { name: labels.openManagement, exact: true }).click()
      // 通过 page.waitForURL 完成 browser-roles 此阶段的边界操作
      await page.waitForURL(origin + '/licensing')
      // 通过 page.getByPlaceholder(labels.documentPlaceholder).fill 完成 browser-roles 此阶段的边界操作
      await page.getByPlaceholder(labels.documentPlaceholder).fill('{"synthetic":"renewal"}')
      // 通过 page.getByRole('button', { name: labels.preview, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await page.getByRole('button', { name: labels.preview, exact: true }).click()
      // 通过 page.getByText(labels.confirmChanges, { exact: true }).click 完成 browser-roles 此阶段的边界操作
      await page.getByText(labels.confirmChanges, { exact: true }).click()
      // 通过 page.getByRole('button', { name: labels.import, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await page.getByRole('button', { name: labels.import, exact: true }).click()
      // 通过 page.waitForFunction 完成 browser-roles 此阶段的边界操作
      await page.waitForFunction(() => !document.querySelector('.licensing-lifecycle-notice'))
      // 核对 imports 满足 browser-roles 的回归契约，失败即停止验收
      assert.equal(imports, 1, 'Expired administrators can import a complete replacement and clear the banner immediately')
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'admin', language, kind: 'licensing-expired-offline-renewal', passed: true })

      // 服务端读取失败只提供非阻断提示，重试成功后撤销错误，不保留旧状态。
      unavailable = true
      // 通过 page.goto 完成 browser-roles 此阶段的边界操作
      await page.goto(origin + '/dashboard')
      // 通过 banner.getByText(labels.lifecycle.unavailable, { exact: true }).waitF… 完成 browser-roles 此阶段的边界操作
      await banner.getByText(labels.lifecycle.unavailable, { exact: true }).waitFor()
      // 同步 unavailable 的阶段状态，使后续读取反映本次处理结果
      unavailable = false
      // 保存 common 的阶段状态，供 browser-roles 后续判断与输出使用
      const common = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'common.json'), 'utf8')).common
      // 通过 banner.getByRole('button', { name: common.retry, exact: true }).click 完成 browser-roles 此阶段的边界操作
      await banner.getByRole('button', { name: common.retry, exact: true }).click()
      // 通过 page.waitForFunction 完成 browser-roles 此阶段的边界操作
      await page.waitForFunction(() => !document.querySelector('.licensing-lifecycle-notice'))
      // 经 results.push 累积本轮成员，让后续处理使用完整列表
      results.push({ role: 'admin', language, kind: 'licensing-read-retry', passed: true })
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally {
      // 通过 context.close 完成 browser-roles 此阶段的边界操作
      await context.close()
    }
  }

  // 自定义菜单权限必须和基础角色同时生效，禁止直接 URL 绕过。
  const restricted = await contextFor('enterprise_owner', 'en', true)
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 restricted.newPage 准备 page，供后续回归核对使用
    const page = await restricted.newPage()
    // 通过 page.goto 完成 browser-roles 此阶段的边界操作
    await page.goto(origin + '/users')
    // 通过 page.waitForURL 完成 browser-roles 此阶段的边界操作
    await page.waitForURL(origin + '/approvals')
    // 核对 page、locator、getByRole、count 满足 browser-roles 的回归契约，失败即停止验收
    assert.equal(await page.locator('.sidebar').getByRole('menuitem').count(), 1)
    // 经 results.push 累积本轮成员，让后续处理使用完整列表
    results.push({ role: 'custom-enterprise-owner', kind: 'direct-denial', path: '/users', passed: true })
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 通过 restricted.close 完成 browser-roles 此阶段的边界操作
    await restricted.close()
  }
  // 无会话浏览器必须被送回登录页，不加载管理员界面。
  const anonymous = await browser.newContext()
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 anonymous.newPage 准备 page，供后续回归核对使用
    const page = await anonymous.newPage()
    // 通过 page.route 完成 browser-roles 此阶段的边界操作
    await page.route('**/api/**', route => route.fulfill({ status: 200, contentType: 'application/json', body: '{"code":200,"data":[]}' }))
    // 通过 page.goto 完成 browser-roles 此阶段的边界操作
    await page.goto(origin + '/users')
    // 通过 page.waitForURL 完成 browser-roles 此阶段的边界操作
    await page.waitForURL(origin + '/login')
    // 核对 page、locator、count 满足 browser-roles 的回归契约，失败即停止验收
    assert.equal(await page.locator('.sidebar').count(), 0)
    // 匿名登录页也使用真实译文键，防止标题直接显示缺失的 i18n 键。
    const loginLabel = JSON.parse(await readFile(resolve(root, 'src/locales/zh-CN/common.json'), 'utf8')).auth.login
    // 核对 page、title、includes、loginLabel 满足 browser-roles 的回归契约，失败即停止验收
    assert.ok((await page.title()).includes(loginLabel))
    // 经 results.push 累积本轮成员，让后续处理使用完整列表
    results.push({ role: 'anonymous', kind: 'login-redirect', path: '/users', passed: true })
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 通过 anonymous.close 完成 browser-roles 此阶段的边界操作
    await anonymous.close()
  }
  // 核对 pageErrors 满足 browser-roles 的回归契约，失败即停止验收
  await checkApprovalQuota({ contextFor, origin, results, pageErrors })
  await checkExportDelivery({ contextFor, origin, results, pageErrors })
  assert.deepEqual(pageErrors, [], 'The built SPA must not produce uncaught runtime errors')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // 通过 writeFile 完成 browser-roles 此阶段的边界操作
  await writeFile(resolve(output, 'results.json'), JSON.stringify({ generated_at: new Date().toISOString(), browser: browser.version(),
    scope: 'Built SPA, synthetic APIs, seven roles, two languages; no external systems', results, pageErrors }, null, 2))
  // 通过 browser.close 完成 browser-roles 此阶段的边界操作
  await browser.close()
  // 通过 Promise 完成 browser-roles 此阶段的边界操作
  await new Promise(resolve => server.close(resolve))
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Real browser checks passed: ' + results.length)

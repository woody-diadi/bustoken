/** Production SPA, local synthetic API only; no upstream credentials or requests. */
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { resolve, extname, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { pathToFileURL } from 'node:url'
// 复用 ../src/router/navigation.js 的正式接口，避免在本模块复制其实现
import { applicationRoutes, menuPermissionKey, visibleNavigationGroups } from '../src/router/navigation.js'
// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ? pathToFileURL(process.env.PLAYWRIGHT_MODULE).href : '../../docs/flowcharts/node_modules/playwright/index.mjs')
// 经 resolve 准备 dist，供后续回归核对使用；固定 errors 的成员与顺序，使后续处理有明确输入范围
const dist = resolve(process.env.FRONTEND_DIST || 'dist'), errors = []
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (req, res) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const path = new URL(req.url, 'http://localhost').pathname; const file = extname(path) ? resolve(dist, '.' + path) : resolve(dist, 'index.html'); assert.ok(file.startsWith(dist + sep)); res.setHeader('Content-Type', ({ '.js': 'application/javascript', '.css': 'text/css', '.html': 'text/html' })[extname(file)] || 'application/octet-stream'); res.end(await readFile(file)) } catch { res.writeHead(404).end() }
})
// 通过 Promise 完成 browser-navigation-fast 此阶段的边界操作
await new Promise(done => server.listen(0, '127.0.0.1', done))
// 保存 origin 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined })
// 固定 roles 的成员与顺序，使后续处理有明确输入范围
const roles = ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee']
// 固定 paths 的成员与顺序，使后续处理有明确输入范围
const paths = ['/model-provider-center', '/supply', '/subscription-products', '/quota-eq-catalogs', '/request-audit', '/operation-history', '/audit-logs', '/records', '/user-rate-limits', '/users', '/licensing']
// 保存 cases 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
let cases = 0
// 定义异步函数 session，接收 role, language, permission
async function session(role, language, permission) {
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7001, username: 'fixture', role, enterprise_id: 700, is_active: true, ...(permission ? { custom_role_id: 9, custom_permissions: [permission] } : {}) }
  // 经 browser.newContext 准备 context，供后续回归核对使用
  const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } })
  // 经 ['fixture', Buffer.from(JSON.stringify({ user_id: user… 准备 token，供后续回归核对使用
  const token = ['fixture', Buffer.from(JSON.stringify({ user_id: user.id, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
  // 通过 context.addInitScript 完成 browser-navigation-fast 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => { localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language) }, { user, token, language })
  // 固定 state 的成员与顺序，使后续处理有明确输入范围
  const state = { policy: { version: 1, rules: [], response_contracts: { 42: 'opaque' } }, writes: [] }
  // 通过 context.route 完成 browser-navigation-fast 此阶段的边界操作
  await context.route('**/*', async route => {
    // 经 route.request 准备 req，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
    const req = route.request(), url = new URL(req.url()); assert.equal(url.origin, origin)
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 经 url.pathname.replace 准备 path，供后续回归核对使用
    const path = url.pathname.replace('/api/v1', '')
    // 固定 data 的成员与顺序，使后续处理有明确输入范围
    let data = { items: [], total: 0, unread_count: 0 }
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/auth/profile') data = user
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/user/language') data = { language }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path.includes('/branding/')) data = { display_name: 'Fixture' }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/licensing/status') data = { license_verification: 'verified', user_limit_exceeded: true, allowed: false }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/enterprises') data = { items: [{ id: 700, name: 'Fixture enterprise' }], total: 1 }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/providers') data = { items: [{ id: 31, enterprise_id: 700, scope: 'enterprise', name: 'Fixture provider', provider_type: 'openai_api', api_base_url: 'https://api.openai.com/v1' }], total: 1 }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/provider-accounts' && state.accounts) data = { items: [{ id: 41, enterprise_id: 700, scope: 'enterprise', provider_scope_key: 'enterprise:700', provider_id: 31, account_label: 'Fixture account', availability_mode: 'unlimited', manual_status: 'enabled', subscription_product_id: 8, auth_scheme: 'api_key', max_concurrency: 1, priority: 100, weight: '1' }], total: 1 }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/model-collections') data = { items: [{ id: 7, code: 'local-model', display_name: 'Local model' }], total: 1 }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/management/service-tier-policy') {
      // 根据 req、method、state、conflict 区分处理路径，只推进当前适用的逻辑
      if (req.method() === 'PUT' && state.conflict) return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 409, message: 'service_tier_policy_version_conflict' }) })
      // 根据 req、method 区分处理路径，只推进当前适用的逻辑
      if (req.method() === 'PUT') { const body = req.postDataJSON(); state.writes.push(body); assert.equal(body.expected_version, state.policy.version); state.policy = { ...body, version: body.expected_version + 1 } }
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = state.policy
    }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else assert.equal(req.method(), 'GET', 'Unexpected mutation: ' + path)
    // 通过 route.fulfill 完成 browser-navigation-fast 此阶段的边界操作
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage(); page.on('pageerror', error => errors.push(`${language}/${role}: ${error.message}`))
  // 将 context、page、state、user 交还调用方，结束本次处理路径
  return { context, page, state, user }
}
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 保存 common 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
    const common = JSON.parse(await readFile(resolve('src/locales', language, 'common.json'), 'utf8')).common
    // 保存 simple 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
    const simple = JSON.parse(await readFile(resolve('src/locales', language, 'simplification.json'), 'utf8')).simplification
    // 保存 payg 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
    const payg = JSON.parse(await readFile(resolve('src/locales', language, 'payg.json'), 'utf8')).payg
    // 逐项处理 process、env、NAV_FAST_POLICY_ONLY、roles，限定本轮处理的输入范围
    for (const role of process.env.NAV_FAST_POLICY_ONLY ? [] : roles) {
      // 经 session 准备 { context, page, user }，供后续回归核对使用
      const { context, page, user } = await session(role, language)
      // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
      try {
        // 逐项处理 paths，限定本轮处理的输入范围
        for (const path of paths) {
          // 经 applicationRoutes.find 准备 item，供后续回归核对使用
          const item = applicationRoutes.find(item => item.path === path)
          // 通过 page.goto 完成 browser-navigation-fast 此阶段的边界操作
          await page.goto(origin + path)
          // 通过 page.locator('.sidebar .el-menu').waitFor 完成 browser-navigation-fast 此阶段的边界操作
          await page.locator('.sidebar .el-menu').waitFor()
          // 根据 item、roles、includes、role 区分处理路径，只推进当前适用的逻辑
          if (!item.roles || item.roles.includes(role)) assert.equal(new URL(page.url()).pathname, path, `${role} legacy ${path}`)
          // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
          else { await page.waitForURL(url => url.pathname !== path); assert.notEqual(new URL(page.url()).pathname, path) }
          // 推进 cases 的累计状态，将本轮处理计入后续判断
          cases++
        }
        // 核对 page、locator、count 满足 browser-navigation-fast 的回归契约，失败即停止验收
        assert.equal(await page.locator('.sidebar .el-menu-item').count(), visibleNavigationGroups(user).flatMap(group => group.items).length)
        // 通过 console.log 输出此处的诊断或检查结果
        console.log(`${language} ${role}: legacy navigation passed`)
      // 无论受保护步骤成功或失败，均在此完成最终收尾
      } finally { await context.close() }
    }
    // Every former grouped menu works as the only granted menu, with no parent grant.
    for (const item of applicationRoutes.filter(item => !process.env.NAV_FAST_POLICY_ONLY && paths.includes(item.path) && item.name !== 'LicensingManagement')) {
      // 经 session 准备 { context, page }，供后续回归核对使用
      const { context, page } = await session('enterprise_owner', language, menuPermissionKey(item))
      // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
      try { await page.goto(origin + '/login'); await page.waitForURL(url => url.pathname === item.path); await page.locator('.sidebar .el-menu-item').waitFor(); assert.equal(await page.locator('.sidebar .el-menu-item').count(), 1); await page.locator('.sidebar .el-menu-item').click(); assert.equal(new URL(page.url()).pathname, item.path); cases++ } finally { await context.close() }
    }
    // 经 session 准备 { context, page, state }，供后续回归核对使用
    const { context, page, state } = await session('enterprise_owner', language)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 通过 page.goto 完成 browser-navigation-fast 此阶段的边界操作
      await page.goto(origin + '/model-provider-center?tab=tier-policy&enterprise_id=700&provider_id=31&account_id=41&model=local-model&tier=priority')
      // 通过 page.getByText(simple.simpleHelp, { exact: true }).waitFor 完成 browser-navigation-fast 此阶段的边界操作
      await page.getByText(simple.simpleHelp, { exact: true }).waitFor()
      // 逐项处理 ，限定本轮处理的输入范围
      for (const [key, tier, action] of [['allow', 'priority', 'pass'], ['block', 'priority', 'block'], ['filter', 'priority', 'filter'], ['default', 'missing', 'force_priority']]) {
        // 通过 page.locator('.task-cards button').filter({ has: page.getByText(simpl… 完成 browser-navigation-fast 此阶段的边界…
        await page.locator('.task-cards button').filter({ has: page.getByText(simple[key], { exact: true }) }).click()
        // 通过 Promise.all 完成 browser-navigation-fast 此阶段的边界操作
        await Promise.all([page.waitForResponse(response => response.url().includes('/service-tier-policy') && response.request().method() === 'PUT'), page.getByRole('button', { name: payg.policySave, exact: true }).click()])
        // 核对 state、writes、at、rules、tier 满足 browser-navigation-fast 的回归契约，失败即停止验收
        assert.equal(state.writes.at(-1).rules[0].tier, tier); assert.equal(state.writes.at(-1).rules[0].action, action); assert.deepEqual(state.writes.at(-1).response_contracts, { 42: 'opaque' }); cases++
      }
      // 固定 complex 的成员与顺序，使后续处理有明确输入范围
      const complex = [{ id: 'special', tier: 'all', action: 'filter', account_type: 'oauth', user_ids: [4], model_patterns: ['gpt-*'], fallback_action: 'block', block_message: 'Keep this exact message' }]
      // 同步 state.policy.rules 的阶段状态，使后续读取反映本次处理结果
      state.policy.rules = complex
      // 通过 page.reload 完成 browser-navigation-fast 此阶段的边界操作
      await page.reload(); await page.locator('fieldset').waitFor()
      // 通过 page.locator('.el-radio-button').filter({ hasText: simple.simple }).c… 完成 browser-navigation-fast 此阶段的边界操作
      await page.locator('.el-radio-button').filter({ hasText: simple.simple }).click()
      // 通过 page.getByText(simple.complex, { exact: true }).waitFor 完成 browser-navigation-fast 此阶段的边界操作
      await page.getByText(simple.complex, { exact: true }).waitFor()
      // 核对 page、locator、count 满足 browser-navigation-fast 的回归契约，失败即停止验收
      assert.equal(await page.locator('.task-cards button:disabled').count(), 4)
      // 通过 page.locator('.el-radio-button').filter({ hasText: simple.advanced })… 完成 browser-navigation-fast 此阶段的边界操作
      await page.locator('.el-radio-button').filter({ hasText: simple.advanced }).click()
      // 通过 Promise.all 完成 browser-navigation-fast 此阶段的边界操作
      await Promise.all([page.waitForResponse(response => response.url().includes('/service-tier-policy') && response.request().method() === 'PUT'), page.getByRole('button', { name: payg.policySave, exact: true }).click()])
      // 核对 state、writes、at、rules 满足 browser-navigation-fast 的回归契约，失败即停止验收
      assert.deepEqual(state.writes.at(-1).rules, complex); cases++
      // 通过 page.getByRole('button', { name: simple.pricing, exact: true }).click 完成 browser-navigation-fast 此阶段的边界操作
      await page.getByRole('button', { name: simple.pricing, exact: true }).click()
      // 通过 page.waitForURL 完成 browser-navigation-fast 此阶段的边界操作
      await page.waitForURL(url => url.pathname === '/provider-configuration')
      // 保存 query 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
      const query = new URL(page.url()).searchParams
      // 逐项处理 Object、entries、enterprise_id、provider_id、account_id，限定本轮处理的输入范围
      for (const [key, value] of Object.entries({ enterprise_id: '700', provider_id: '31', account_id: '41', model: 'local-model', tier: 'priority', pricing_scope: 'account', target_tab: 'prices' })) assert.equal(query.get(key), value)
      // 同步 state.accounts 的阶段状态，使后续读取反映本次处理结果
      state.accounts = true
      // 通过 page.goto 完成 browser-navigation-fast 此阶段的边界操作
      await page.goto(origin + '/supply?enterprise_id=700&provider_id=31')
      // 通过 page.locator('.account-actions').getByRole('button', { name: common.e… 完成 browser-navigation-fast 此阶段的边界操作
      await page.locator('.account-actions').getByRole('button', { name: common.edit, exact: true }).click()
      // 经 page.getByRole 准备 dialog，供后续回归核对使用
      const dialog = page.getByRole('dialog')
      // 通过 dialog.getByRole('button', { name: simple.advancedAccount, exact: tru… 完成 browser-navigation-fast 此阶段的边界操作
      await dialog.getByRole('button', { name: simple.advancedAccount, exact: true }).click()
      // 经 dialog.locator('section').filter 准备 contract，供后续回归核对使用
      const contract = dialog.locator('section').filter({ has: page.getByRole('heading', { name: simple.contract, exact: true }) })
      // 通过 contract.getByText(new RegExp(simple.effective)).waitFor 完成 browser-navigation-fast 此阶段的边界操作
      await contract.getByText(new RegExp(simple.effective)).waitFor()
      // 核对 contract、innerText 满足 browser-navigation-fast 的回归契约，失败即停止验收
      assert.match(await contract.innerText(), /openai/)
      // 通过 contract.locator('.el-select').click 完成 browser-navigation-fast 此阶段的边界操作
      await contract.locator('.el-select').click()
      // 通过 page.getByRole('option', { name: 'codex_oauth', exact: true }).click 完成 browser-navigation-fast 此阶段的边界操作
      await page.getByRole('option', { name: 'codex_oauth', exact: true }).click()
      // 通过 Promise.all 完成 browser-navigation-fast 此阶段的边界操作
      await Promise.all([page.waitForResponse(response => response.url().includes('/service-tier-policy') && response.request().method() === 'PUT'), contract.getByRole('button', { name: common.save, exact: true }).click()])
      // 核对 state、writes、at、rules 满足 browser-navigation-fast 的回归契约，失败即停止验收
      assert.deepEqual(state.writes.at(-1).rules, complex)
      // 核对 state、writes、at、response_contracts 满足 browser-navigation-fast 的回归契约，失败即停止验收
      assert.deepEqual(state.writes.at(-1).response_contracts, { 41: 'codex_oauth', 42: 'opaque' })
      // 保存 beforeConflict 的阶段状态，供 browser-navigation-fast 后续判断与输出使用
      const beforeConflict = state.writes.length; state.conflict = true
      // 通过 contract.locator('.el-select').click 完成 browser-navigation-fast 此阶段的边界操作
      await contract.locator('.el-select').click()
      // 通过 page.getByRole('option', { name: 'opaque', exact: true }).click 完成 browser-navigation-fast 此阶段的边界操作
      await page.getByRole('option', { name: 'opaque', exact: true }).click()
      // 通过 contract.getByRole('button', { name: common.save, exact: true }).click 完成 browser-navigation-fast 此阶段的边界操作
      await contract.getByRole('button', { name: common.save, exact: true }).click()
      // 通过 contract.getByText('service_tier_policy_version_conflict', { exact: t… 完成 browser-navigation-fast 此阶段的边界操作
      await contract.getByText('service_tier_policy_version_conflict', { exact: true }).waitFor()
      // 核对 state、writes、length 满足 browser-navigation-fast 的回归契约，失败即停止验收
      assert.equal(state.writes.length, beforeConflict)
      // 同步 cases 的阶段状态，使后续读取反映本次处理结果
      cases += 2

    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { await context.close() }
  }
  // 核对 errors 满足 browser-navigation-fast 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log(`Navigation/Fast browser passed: ${cases} bilingual role, legacy URL, single-permission and lossless policy checks.`)
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(done => server.close(done)) }

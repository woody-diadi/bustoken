/** Exercise the built SPA with isolated HTTP fixtures: expiry, audit labels and SSO settings. */
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { resolve, extname, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { pathToFileURL } from 'node:url'

// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE
  ? pathToFileURL(process.env.PLAYWRIGHT_MODULE).href
  : '../../docs/flowcharts/node_modules/playwright/index.mjs')
// 经 resolve 准备 dist，供后续回归核对使用
const dist = resolve(process.env.FRONTEND_DIST || 'dist')
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (req, res) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 保存 pathname 的阶段状态，供 browser-auth-settings 后续判断与输出使用
    const pathname = new URL(req.url, 'http://localhost').pathname
    // 保存 file 的阶段状态，供 browser-auth-settings 后续判断与输出使用
    const file = extname(pathname) ? resolve(dist, '.' + pathname) : resolve(dist, 'index.html')
    // 核对 file、startsWith、dist、sep 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.ok(file.startsWith(dist + sep))
    // 通过 res.setHeader 完成 browser-auth-settings 此阶段的边界操作
    res.setHeader('Content-Type', ({ '.js': 'application/javascript', '.css': 'text/css', '.html': 'text/html' })[extname(file)] || 'application/octet-stream')
    // 通过 res.end 完成 browser-auth-settings 此阶段的边界操作
    res.end(await readFile(file))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { res.writeHead(404).end() }
})
// 通过 Promise 完成 browser-auth-settings 此阶段的边界操作
await new Promise(done => server.listen(0, '127.0.0.1', done))
// 保存 origin 的阶段状态，供 browser-auth-settings 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined })
// 固定 errors 的成员与顺序，使后续处理有明确输入范围
const errors = []
// 固定 actions 的成员与顺序，使后续处理有明确输入范围
const actions = ['user.2fa.setup', 'user.2fa.enable', 'user.2fa.disable', 'user.2fa.reset', 'enterprise.create', 'enterprise.update', 'enterprise.enable', 'enterprise.disable']

// 定义异步函数 session，接收 language, { expired = true, refreshFail…
async function session(language, { expired = true, refreshFails = false } = {}) {
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7, username: 'fixture', role: 'enterprise_owner', enterprise_id: 70, is_active: true }
  // 为 token 固定可复用的处理边界，调用时再执行函数体
  const token = exp => ['fixture', Buffer.from(JSON.stringify({ user_id: user.id, role: user.role, exp })).toString('base64url'), 'local'].join('.')
  // 经 token 准备 oldToken，供后续回归核对使用；经 token 准备 newToken，供后续回归核对使用
  const oldToken = token(1), newToken = token(4102444800)
  // 经 browser.newContext 准备 context，供后续回归核对使用
  const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } })
  // 通过 context.addInitScript 完成 browser-auth-settings 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 根据 localStorage、getItem 区分处理路径，只推进当前适用的逻辑
    if (localStorage.getItem('fixtureInitialized')) return
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('fixtureInitialized', 'true')
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user))
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('token', token)
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('refreshToken', 'fixture-refresh')
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('language', language === 'en' ? 'zh-CN' : 'en')
  }, { user, token: expired ? oldToken : newToken, language })
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 writes 的成员与顺序，使后续处理有明确输入范围
  const calls = [], writes = []
  // 固定 sso 的成员与顺序，使后续处理有明确输入范围
  const sso = { id: 3, enterprise_id: 70, name: 'Fixture SSO', code: 'fixture', provider_type: 'oidc', client_id: 'fixture-client', scopes: 'openid', redirect_uri: 'https://example.com/callback', enabled: true, priority: 0, require_two_factor: false, subject_claim: 'sub', email_claim: 'email' }
  // 经 Set 准备 initial，供后续回归核对使用
  const initial = new Set()
  // 预留 releaseRefresh 的阶段状态，由实际命中的处理路径决定其内容
  let releaseRefresh
  // 经 Promise 准备 started，供后续回归核对使用
  const started = new Promise(done => { releaseRefresh = done })
  // 通过 context.route 完成 browser-auth-settings 此阶段的边界操作
  await context.route('**/*', async route => {
    // 经 route.request 准备 req，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
    const req = route.request(), url = new URL(req.url())
    // 核对 url、origin 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(url.origin, origin, 'Fixture must never contact an external service')
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 经 url.pathname.replace 准备 path，供后续回归核对使用
    const path = url.pathname.replace('/api/v1', '')
    // 保存 authorization 的阶段状态，供 browser-auth-settings 后续判断与输出使用
    const authorization = req.headers().authorization
    // 经 calls.push 累积本轮成员，让后续处理使用完整列表
    calls.push({ path, authorization, action: url.searchParams.get('action'), method: req.method() })
    // 为 respond 固定可复用的处理边界，调用时再执行函数体
    const respond = (data, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ code: status, data }) })
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/auth/refresh') {
      // 核对 req、postDataJSON、refresh_token 满足 browser-auth-settings 的回归契约，失败即停止验收
      assert.equal(req.postDataJSON().refresh_token, 'fixture-refresh')
      // 在 browser-auth-settings 此阶段完成表达式求值，保留其声明的副作用
      await started
      // 将 refreshFails、respond、token、newToken、refresh_token 交还调用方，结束本次处理路径
      return refreshFails ? respond({}, 401) : respond({ token: newToken, refresh_token: 'rotated-refresh', user })
    }
    // 根据 authorization、oldToken 区分处理路径，只推进当前适用的逻辑
    if (authorization === `Bearer ${oldToken}`) {
      // 通过 initial.add 完成 browser-auth-settings 此阶段的边界操作
      initial.add(path)
      // 根据 initial、has 区分处理路径，只推进当前适用的逻辑
      if (initial.has('/branding/current') && initial.has('/user/language')) releaseRefresh()
      // 将 respond 交还调用方，结束本次处理路径
      return respond({}, 401)
    }
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/user/language') return respond({ language })
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/auth/profile') return respond(user)
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/auth/sso/providers') return respond({ providers: [] })
    // 根据 path、includes 区分处理路径，只推进当前适用的逻辑
    if (path.includes('/branding')) return respond({ display_name: 'Fixture' })
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/licensing/capabilities') return respond({ actions: { 'integrations.sso': { allowed: true } } })
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/management/sso-configs') return respond({ items: [sso], total: 1 })
    // 根据 path、req、method 区分处理路径，只推进当前适用的逻辑
    if (path === '/management/sso-configs/3' && req.method() === 'PUT') {
      // 经 writes.push 累积本轮成员，让后续处理使用完整列表
      writes.push(req.postDataJSON())
      // 通过 Object.assign 完成 browser-auth-settings 此阶段的边界操作
      Object.assign(sso, req.postDataJSON())
      // 将 respond、sso 交还调用方，结束本次处理路径
      return respond(sso)
    }
    // 核对 req、method 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(req.method(), 'GET', 'Unexpected mutation: ' + path)
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/audit/logs' || path === '/operation-history') {
      // 经 actions.filter(action => !url.searchParams.get('action… 准备 items，供后续回归核对使用
      const items = actions.filter(action => !url.searchParams.get('action') || action === url.searchParams.get('action'))
        .map((action, i) => ({ id: i + 1, action, username: 'fixture', enterprise_id: 70, target_type: action.split('.')[0], resource_type: action.split('.')[0], created_at: '2026-10-21T00:00:00Z' }))
      // 将 respond、path、items、total、length 交还调用方，结束本次处理路径
      return respond({ [path === '/audit/logs' ? 'logs' : 'items']: items, total: items.length })
    }
    // 将 respond、items、total、unread_count 交还调用方，结束本次处理路径
    return respond({ items: [], total: 0, unread_count: 0 })
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage()
  // 通过 page.setDefaultTimeout 完成 browser-auth-settings 此阶段的边界操作
  page.setDefaultTimeout(10000)
  // 通过 page.on 完成 browser-auth-settings 此阶段的边界操作
  page.on('pageerror', error => errors.push(error.message))
  // 将 context、page、calls、writes、newToken 交还调用方，结束本次处理路径
  return { context, page, calls, writes, newToken }
}

// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 经 JSON.parse 准备 { common }，供后续回归核对使用
    const { common } = JSON.parse(await readFile(resolve('src/locales', language, 'common.json'), 'utf8'))
    // 经 session 准备 { context, page, calls, newToken }，供后续回归核对使用
    const { context, page, calls, newToken } = await session(language)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 通过 page.goto 完成 browser-auth-settings 此阶段的边界操作
      await page.goto(origin + '/audit-logs')
      // 通过 page.waitForFunction 完成 browser-auth-settings 此阶段的边界操作
      await page.waitForFunction(language => localStorage.getItem('language') === language, language)
      // 核对 calls、filter、call、path、length 满足 browser-auth-settings 的回归契约，失败即停止验收
      assert.equal(calls.filter(call => call.path === '/auth/refresh').length, 1)
      // 逐项处理 ，限定本轮处理的输入范围
      for (const path of ['/user/language', '/branding/current']) {
        // 经 calls.filter 准备 attempts，供后续回归核对使用
        const attempts = calls.filter(call => call.path === path)
        // 核对 attempts、length 满足 browser-auth-settings 的回归契约，失败即停止验收
        assert.equal(attempts.length, 2, path + ' must be retried after refresh')
        // 核对 attempts、authorization 满足 browser-auth-settings 的回归契约，失败即停止验收
        assert.equal(attempts[1].authorization, `Bearer ${newToken}`)
      }
      // 核对 page、evaluate、localStorage、getItem 满足 browser-auth-settings 的回归契约，失败即停止验收
      assert.equal(await page.evaluate(() => localStorage.getItem('refreshToken')), 'rotated-refresh')
      // 保存 labels 的阶段状态，供 browser-auth-settings 后续判断与输出使用
      const labels = language === 'zh-CN'
        ? ['设置双因素认证', '启用双因素认证', '停用双因素认证', '重置双因素认证', '创建企业', '更新企业', '启用企业', '停用企业']
        : ['Set up two-factor authentication', 'Enable two-factor authentication', 'Disable two-factor authentication', 'Reset two-factor authentication', 'Create enterprise', 'Update enterprise', 'Enable enterprise', 'Disable enterprise']
      // 逐项处理 ，限定本轮处理的输入范围
      for (const [path, endpoint] of [['/audit-logs', '/audit/logs'], ['/operation-history', '/operation-history']]) {
        // 根据 path 区分处理路径，只推进当前适用的逻辑
        if (path !== '/audit-logs') await page.goto(origin + path)
        // 逐项处理 labels，限定本轮处理的输入范围
        for (const label of labels) await page.locator('.el-table').getByText(label, { exact: true }).waitFor()
        // 核对 page、locator、innerText 满足 browser-auth-settings 的回归契约，失败即停止验收
        assert.doesNotMatch(await page.locator('.el-table').innerText(), /user\.2fa\.|enterprise\.(create|update|enable|disable)/)
        // 保存 selector 的阶段状态，供 browser-auth-settings 后续判断与输出使用
        const selector = path === '/audit-logs' ? page.locator('.audit-filter-row .el-select').nth(1) : page.locator('.filter-form .el-select').first()
        // 通过 selector.click 完成 browser-auth-settings 此阶段的边界操作
        await selector.click()
        // 通过 page.getByRole('option', { name: labels[1], exact: true }).click 完成 browser-auth-settings 此阶段的边界操作
        await page.getByRole('option', { name: labels[1], exact: true }).click()
        // 通过 Promise.all 完成 browser-auth-settings 此阶段的边界操作
        await Promise.all([
          page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1' + endpoint && new URL(response.url()).searchParams.get('action') === 'user.2fa.enable'),
          page.getByRole('button', { name: common.search, exact: true }).click(),
        ])
        // 核对 calls、filter、call、path、endpoint 满足 browser-auth-settings 的回归契约，失败即停止验收
        assert.equal(calls.filter(call => call.path === endpoint).at(-1).action, 'user.2fa.enable')
      }
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // 通过 console.error 输出此处的诊断或检查结果
      console.error({ url: page.url(), errors, calls, body: (await page.locator('body').innerText()).slice(-5000) })
      // 通过 page.screenshot 完成 browser-auth-settings 此阶段的边界操作
      await page.screenshot({ path: '/tmp/bustoken-auth-settings-failure.png', fullPage: true })
      // 将此路径的失败交给调用方处理，避免按成功状态继续推进
      throw error
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { await context.close() }
  }

  // 经 session 准备 failed，供后续回归核对使用
  const failed = await session('en', { refreshFails: true })
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 failed.page.goto 完成 browser-auth-settings 此阶段的边界操作
    await failed.page.goto(origin + '/audit-logs')
    // 通过 failed.page.waitForURL 完成 browser-auth-settings 此阶段的边界操作
    await failed.page.waitForURL('**/login')
    // 核对 failed、page、evaluate、localStorage、getItem 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(await failed.page.evaluate(() => localStorage.getItem('token')), null)
    // 核对 failed、page、evaluate、localStorage、getItem 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(await failed.page.evaluate(() => localStorage.getItem('language')), 'zh-CN')
    // 核对 failed、calls、filter、call、path 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(failed.calls.filter(call => call.path === '/user/language').length, 1)
    // 通过 failed.page.reload 完成 browser-auth-settings 此阶段的边界操作
    await failed.page.reload()
    // 通过 failed.page.getByRole('button', { name: '登录', exact: true }).waitFor 完成 browser-auth-settings 此阶段的边界操作
    await failed.page.getByRole('button', { name: '登录', exact: true }).waitFor()
    // 核对 failed、calls、filter、call、path 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(failed.calls.filter(call => call.path === '/user/language').length, 1, 'Anonymous startup must not fetch user preferences')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { await failed.context.close() }

  // 经 session 准备 settings，供后续回归核对使用
  const settings = await session('zh-CN', { expired: false })
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 保存 { page, writes } 的阶段状态，供 browser-auth-settings 后续判断与输出使用
    const { page, writes } = settings
    // 通过 page.goto 完成 browser-auth-settings 此阶段的边界操作
    await page.goto(origin + '/system-management')
    // 通过 page.getByRole('tab', { name: '身份与 OA', exact: true }).click 完成 browser-auth-settings 此阶段的边界操作
    await page.getByRole('tab', { name: '身份与 OA', exact: true }).click()
    // 通过 page.getByRole('columnheader', { name: 'SSO 登录验证已绑定的 2FA', exact: tru… 完成 browser-auth-settings 此阶段的边界操作
    await page.getByRole('columnheader', { name: 'SSO 登录验证已绑定的 2FA', exact: true }).waitFor()
    // 为 field 固定可复用的处理边界，调用时再执行函数体
    const field = () => page.getByRole('dialog').locator('.el-form-item').filter({ has: page.locator('label').getByText('SSO 登录验证已绑定的 2FA', { exact: true }) }).getByRole('switch')
    // 通过 page.getByRole('button', { name: '新建', exact: true }).click 完成 browser-auth-settings 此阶段的边界操作
    await page.getByRole('button', { name: '新建', exact: true }).click()
    // 核对 field、getAttribute 满足 browser-auth-settings 的回归契约，失败即停止验收
    assert.equal(await field().getAttribute('aria-checked'), 'true', 'New providers default to enabled 2FA')
    // 通过 page.getByRole('dialog').getByRole('button', { name: '取消', exact: tru… 完成 browser-auth-settings 此阶段的边界操作
    await page.getByRole('dialog').getByRole('button', { name: '取消', exact: true }).click()
    // 逐项处理 ，限定本轮处理的输入范围
    for (const required of [true, false]) {
      // 通过 page.getByRole('button', { name: '编辑', exact: true }).click 完成 browser-auth-settings 此阶段的边界操作
      await page.getByRole('button', { name: '编辑', exact: true }).click()
      // 核对 field、getAttribute 满足 browser-auth-settings 的回归契约，失败即停止验收
      assert.equal(await field().getAttribute('aria-checked'), String(!required), 'Saved false must not be overwritten by the default')
      // 通过 field().locator('..').locator('.el-switch__core').click 完成 browser-auth-settings 此阶段的边界操作
      await field().locator('..').locator('.el-switch__core').click()
      // 通过 Promise.all 完成 browser-auth-settings 此阶段的边界操作
      await Promise.all([
        page.waitForResponse(response => response.url().endsWith('/management/sso-configs/3') && response.request().method() === 'PUT'),
        page.getByRole('dialog').getByRole('button', { name: '保存', exact: true }).click(),
      ])
      // 通过 page.getByRole('dialog').waitFor 完成 browser-auth-settings 此阶段的边界操作
      await page.getByRole('dialog').waitFor({ state: 'hidden' })
      // 核对 writes、at、require_two_factor 满足 browser-auth-settings 的回归契约，失败即停止验收
      assert.equal(writes.at(-1).require_two_factor, required)
    }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { await settings.context.close() }
  // 核对 errors 满足 browser-auth-settings 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Auth/settings browser checks passed: language retry, failed/anonymous sessions, bilingual audit labels and filters, SSO defaults and boolean saves.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // 通过 browser.close 完成 browser-auth-settings 此阶段的边界操作
  await browser.close()
  // 通过 Promise 完成 browser-auth-settings 此阶段的边界操作
  await new Promise(done => server.close(done))
}

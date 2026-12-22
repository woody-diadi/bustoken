/** Exercise account health settings in the production SPA with isolated API fixtures. */
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile, mkdir } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, extname, resolve, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || '../../docs/flowcharts/node_modules/playwright/index.mjs')
// 经 resolve 准备 root，供后续回归核对使用
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 resolve 准备 dist，供后续回归核对使用；经 resolve 准备 output，供后续回归核对使用
const dist = resolve(root, 'dist'), output = resolve(root, '../test/report/account-health-browser')
// 通过 mkdir 完成 browser-account-health 此阶段的边界操作
await mkdir(output, { recursive: true })
// 固定 types 的成员与顺序，使后续处理有明确输入范围
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png' }
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (request, response) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 resolve 准备 target，供后续回归核对使用
    let target = resolve(dist, '.' + new URL(request.url, 'http://localhost').pathname)
    // 根据 target、startsWith、dist、sep、extname 区分处理路径，只推进当前适用的逻辑
    if (!target.startsWith(dist + sep) || !extname(target)) target = resolve(dist, 'index.html')
    // 通过 response.writeHead 完成 browser-account-health 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' })
    // 通过 response.end 完成 browser-account-health 此阶段的边界操作
    response.end(await readFile(target))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { response.writeHead(404); response.end() }
})
// 通过 Promise 完成 browser-account-health 此阶段的边界操作
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
// 保存 origin 的阶段状态，供 browser-account-health 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) })
// 固定 failures 的成员与顺序，使后续处理有明确输入范围
const failures = []
// 定义异步函数 session，接收 role, language = 'zh-CN'
async function session(role, language = 'zh-CN') {
  // 经 browser.newContext 准备 context，供后续回归核对使用
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7001, username: 'synthetic-' + role, role, enterprise_id: role === 'admin' ? null : 700, is_active: true }
  // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
  const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
  // 通过 context.addInitScript 完成 browser-account-health 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language)
  }, { user, token, language })
  // 固定 snapshot 的成员与顺序，使后续处理有明确输入范围
  let snapshot = {
    enterprise_id: 700, configured: false, version: 0,
    settings: { enabled: true, failure_threshold: 4, failure_window_seconds: 150, cooldown_seconds: 33, rate_limit_seconds: 70, auth_cooldown_seconds: 350, max_cooldown_seconds: 90000, probe_lease_seconds: 120, redis_timeout_ms: 200, state_retention_seconds: 90000 },
  }
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围
  const calls = []; let conflict = false
  // 通过 context.route 完成 browser-account-health 此阶段的边界操作
  await context.route('**/*', async route => {
    // 经 route.request 准备 request，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
    const request = route.request(), url = new URL(request.url())
    // 核对 url、origin 满足 browser-account-health 的回归契约，失败即停止验收
    assert.equal(url.origin, origin, 'Browser must never contact external services')
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 固定 data 的成员与顺序，使后续处理有明确输入范围
    let data = { items: [], total: 0, unread_count: 0 }
    // 根据 url、pathname、includes 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/auth/profile')) data = user
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/user/language')) data = { language }
    // 根据 test、url、pathname 区分处理路径，只推进当前适用的逻辑
    if (/approval\/(templates|requests)$/.test(url.pathname)) data = []
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/approval/workflows/status')) data = {}
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/account-health-policy')) {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push(request.method())
      // 根据 role 区分处理路径，只推进当前适用的逻辑
      if (role === 'admin') assert.equal(url.searchParams.get('enterprise_id'), '700')
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else assert.equal(url.searchParams.get('enterprise_id'), null)
      // 根据 request、method 区分处理路径，只推进当前适用的逻辑
      if (request.method() === 'PUT') {
        // 核对 includes、role 满足 browser-account-health 的回归契约，失败即停止验收
        assert.ok(['enterprise_owner', 'operations_admin'].includes(role))
        // 经 request.postDataJSON 准备 body，供后续回归核对使用
        const body = request.postDataJSON()
        // 核对 Object、keys、body、sort 满足 browser-account-health 的回归契约，失败即停止验收
        assert.deepEqual(Object.keys(body).sort(), ['expected_version', 'settings'])
        // 核对 body、expected_version 满足 browser-account-health 的回归契约，失败即停止验收
        assert.equal(body.expected_version, snapshot.version)
        // 根据 conflict 区分处理路径，只推进当前适用的逻辑
        if (conflict) return route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ message: 'Conflict' }) })
        // 同步 snapshot 的阶段状态，使后续读取反映本次处理结果
        snapshot = { ...snapshot, configured: true, version: snapshot.version + 1, settings: body.settings }
      }
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = snapshot
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else assert.equal(request.method(), 'GET', 'No unrelated writes')
    // 将 route、fulfill、status、contentType、body 交还调用方，结束本次处理路径
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data, message: 'OK' }) })
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage()
  // 通过 page.on 完成 browser-account-health 此阶段的边界操作
  page.on('pageerror', error => failures.push(error.message))
  // 将 context、page、calls、setConflict、value 交还调用方，结束本次处理路径
  return { context, page, calls, setConflict: value => { conflict = value } }
}
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 经 session 准备 state，供后续回归核对使用；保存 { page, context, calls } 的阶段状态，供 browser-account-health 后续判断与输出使用
    const state = await session('enterprise_owner', language), { page, context, calls } = state
    // 通过 page.goto 完成 browser-account-health 此阶段的边界操作
    await page.goto(origin + '/supply')
    // 通过 page.getByRole('button', { name: language === 'en' ? 'Account health … 完成 browser-account-health 此阶段的边界操作
    await page.getByRole('button', { name: language === 'en' ? 'Account health settings' : '账号健康配置', exact: true }).click()
    // 通过 page.waitForURL 完成 browser-account-health 此阶段的边界操作
    await page.waitForURL('**/supply/account-health')
    // 经 page.locator 准备 threshold，供后续回归核对使用
    const threshold = page.locator('[data-field="failure_threshold"] input')
    // 通过 threshold.waitFor 完成 browser-account-health 此阶段的边界操作
    await threshold.waitFor()
    // 核对 threshold、inputValue 满足 browser-account-health 的回归契约，失败即停止验收
    assert.equal(await threshold.inputValue(), '4', 'The form must use server values')
    // 经 page.getByRole 准备 save，供后续回归核对使用
    const save = page.getByRole('button', { name: language === 'en' ? 'Save' : '保存', exact: true })
    // 通过 threshold.fill 完成 browser-account-health 此阶段的边界操作
    await threshold.fill('8'); await threshold.blur(); await save.click()
    // Wait for the form's Save button to reflect the committed snapshot.
    await page.waitForFunction(
      button => button.disabled && !button.classList.contains('is-loading'),
      await save.elementHandle()
    )
    // 核对 calls、slice 满足 browser-account-health 的回归契约，失败即停止验收
    assert.deepEqual(calls.slice(0, 2), ['GET', 'PUT'])
    // 通过 page.reload 完成 browser-account-health 此阶段的边界操作
    await page.reload(); await threshold.waitFor(); assert.equal(await threshold.inputValue(), '8')
    // 通过 state.setConflict 完成 browser-account-health 此阶段的边界操作
    state.setConflict(true)
    // 通过 threshold.fill 完成 browser-account-health 此阶段的边界操作
    await threshold.fill('9'); await threshold.blur(); await save.click()
    // 通过 page.locator('.el-alert－error').waitFor 完成 browser-account-health 此阶段的边界操作
    await page.locator('.el-alert--error').waitFor()
    // 核对 threshold、inputValue 满足 browser-account-health 的回归契约，失败即停止验收
    assert.equal(await threshold.inputValue(), '9', 'Keep unsaved input after conflict')
    // 通过 page.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新'… 完成 browser-account-health 此阶段的边界操作
    await page.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新', exact: true }).click()
    // 通过 page.waitForFunction 完成 browser-account-health 此阶段的边界操作
    await page.waitForFunction(() => document.querySelector('[data-field="failure_threshold"] input')?.value === '8')
    // 通过 page.screenshot 完成 browser-account-health 此阶段的边界操作
    await page.screenshot({ path: resolve(output, `settings-${language}.png`), fullPage: true })
    // 保存 count 的阶段状态，供 browser-account-health 后续判断与输出使用
    const count = calls.filter(method => method === 'PUT').length
    // 经 page.locator 准备 maximum，供后续回归核对使用
    const maximum = page.locator('[data-field="max_cooldown_seconds"] input')
    // 通过 maximum.fill 完成 browser-account-health 此阶段的边界操作
    await maximum.fill('1'); await maximum.blur(); await save.click()
    // 通过 page.locator('.el-alert－error').waitFor 完成 browser-account-health 此阶段的边界操作
    await page.locator('.el-alert--error').waitFor()
    // 核对 calls、filter、method、length 满足 browser-account-health 的回归契约，失败即停止验收
    assert.equal(calls.filter(method => method === 'PUT').length, count, 'Reject incompatible durations before sending')
    // 通过 context.close 完成 browser-account-health 此阶段的边界操作
    await context.close()
  }
  // 逐项处理 ，限定本轮处理的输入范围
  for (const role of ['admin', 'finance_admin', 'department_admin']) {
    // 经 session 准备 { page, context, calls }，供后续回归核对使用
    const { page, context, calls } = await session(role)
    // 通过 page.goto 完成 browser-account-health 此阶段的边界操作
    await page.goto(origin + '/supply/account-health' + (role === 'admin' ? '?enterprise_id=700' : ''))
    // 通过 page.locator('[data-field="failure_threshold"] input').waitFor 完成 browser-account-health 此阶段的边界操作
    await page.locator('[data-field="failure_threshold"] input').waitFor()
    // 核对 page、locator、isDisabled 满足 browser-account-health 的回归契约，失败即停止验收
    assert.ok(await page.locator('[data-field="failure_threshold"] input').isDisabled())
    // 核对 page、getByRole、name、exact、count 满足 browser-account-health 的回归契约，失败即停止验收
    assert.equal(await page.getByRole('button', { name: '保存', exact: true }).count(), 0)
    // 核对 calls 满足 browser-account-health 的回归契约，失败即停止验收
    assert.deepEqual(calls, ['GET'])
    // 通过 context.close 完成 browser-account-health 此阶段的边界操作
    await context.close()
  }
  // 核对 failures 满足 browser-account-health 的回归契约，失败即停止验收
  assert.deepEqual(failures, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Account health browser checks passed: entry, server defaults, save/reload, conflicts, validation, read-only roles and both languages.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(resolve => server.close(resolve)) }

/** Production SPA interaction tests with isolated synthetic API responses. */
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
const dist = resolve(root, 'dist'), output = resolve(root, '../test/report/overdraft-browser')
// 通过 mkdir 完成 browser-overdraft 此阶段的边界操作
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
    // 通过 response.writeHead 完成 browser-overdraft 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' })
    // 通过 response.end 完成 browser-overdraft 此阶段的边界操作
    response.end(await readFile(target))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { response.writeHead(404); response.end() }
})
// 通过 Promise 完成 browser-overdraft 此阶段的边界操作
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
// 保存 origin 的阶段状态，供 browser-overdraft 后续判断与输出使用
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
  // 通过 context.addInitScript 完成 browser-overdraft 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language)
  }, { user, token, language })
  // 固定 snapshot 的成员与顺序，使后续处理有明确输入范围
  let snapshot = { enterprise_id: 700, version: 3, settings: { enabled: true, ratio: '0.15', max_quota_eq: '80.25', warning_ratio: '0.8' } }
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围
  const calls = []; let conflict = false, saveFailure = false
  // 通过 context.route 完成 browser-overdraft 此阶段的边界操作
  await context.route('**/*', async route => {
    // 经 route.request 准备 request，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
    const request = route.request(), url = new URL(request.url())
    // 核对 url、origin 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(url.origin, origin, 'Browser must never contact external services')
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 固定 data 的成员与顺序，使后续处理有明确输入范围
    let data = { items: [], total: 0, unread_count: 0 }
    // 根据 url、pathname、includes 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/auth/profile')) data = user
    // 根据 test、url、pathname 区分处理路径，只推进当前适用的逻辑
    if (/approval\/(templates|requests)$/.test(url.pathname)) data = []
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/approval/workflows/status')) data = {}
    // 根据 url、pathname、includes 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.includes('/enterprise-overdraft-policy')) {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push(request.method())
      // 核对 includes、role 满足 browser-overdraft 的回归契约，失败即停止验收
      assert.ok(['admin', 'enterprise_owner'].includes(role), 'Other roles must not enter settings')
      // 核对 url、searchParams、get 满足 browser-overdraft 的回归契约，失败即停止验收
      assert.equal(url.searchParams.get('enterprise_id'), role === 'admin' ? '700' : null)
      // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
      if (url.pathname.endsWith('/accounts')) {
        // 同步 data 的阶段状态，使后续读取反映本次处理结果
        data = { items: [{ id: 1, name: 'Synthetic Key', balance_quota_eq: '-50', reserved_quota_eq: '25', pending_settlement_quota_eq: '20', actual_overdraft_quota_eq: '50', effective_available_quota_eq: '5.25', overdraft: { limit_quota_eq: snapshot.settings.max_quota_eq }, warning: true }], next_after_id: null, policy_version: snapshot.version }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else {
        // 根据 request、method 区分处理路径，只推进当前适用的逻辑
        if (request.method() === 'PUT') {
          // 经 request.postDataJSON 准备 body，供后续回归核对使用
          const body = request.postDataJSON()
          // 核对 body、expected_version 满足 browser-overdraft 的回归契约，失败即停止验收
          assert.equal(body.expected_version, snapshot.version)
          // 核对 body、settings、ratio 满足 browser-overdraft 的回归契约，失败即停止验收
          assert.equal(typeof body.settings.ratio, 'string')
          // 核对 body、settings、ratio 满足 browser-overdraft 的回归契约，失败即停止验收
          assert.equal(body.settings.ratio, '0.15000000')
          // 核对 body、settings、max_quota_eq 满足 browser-overdraft 的回归契约，失败即停止验收
          assert.equal(body.settings.max_quota_eq, conflict ? '95' : '90.5')
          // 根据 conflict 区分处理路径，只推进当前适用的逻辑
          if (conflict) return route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ message: 'Conflict' }) })
          // 根据 saveFailure 区分处理路径，只推进当前适用的逻辑
          if (saveFailure) return route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ message: 'Synthetic save failure' }) })
          // 同步 snapshot 的阶段状态，使后续读取反映本次处理结果
          snapshot = { ...snapshot, version: snapshot.version + 1, settings: body.settings }
        }
        // 同步 data 的阶段状态，使后续读取反映本次处理结果
        data = snapshot
      }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else assert.equal(request.method(), 'GET', 'No unrelated writes')
    // 通过 route.fulfill 完成 browser-overdraft 此阶段的边界操作
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data, message: 'OK' }) })
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage()
  // 通过 page.on 完成 browser-overdraft 此阶段的边界操作
  page.on('pageerror', error => failures.push(error.message))
  // 将 context、page、calls、setConflict、value 交还调用方，结束本次处理路径
  return { context, page, calls, setConflict: value => { conflict = value }, setSaveFailure: value => { saveFailure = value } }
}
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 经 session 准备 state，供后续回归核对使用；保存 { page, context, calls } 的阶段状态，供 browser-overdraft 后续判断与输出使用
    const state = await session('enterprise_owner', language), { page, context, calls } = state
    // 通过 page.goto 完成 browser-overdraft 此阶段的边界操作
    await page.goto(origin + '/enterprise-settings')
    // 经 page.locator('.settings-form .el-form-item').nth(2).lo… 准备 maximum，供后续回归核对使用
    const maximum = page.locator('.settings-form .el-form-item').nth(2).locator('input')
    // 通过 maximum.waitFor 完成 browser-overdraft 此阶段的边界操作
    await maximum.waitFor()
    // 核对 maximum、inputValue 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(await maximum.inputValue(), '80.25')
    // 核对 Number、page、locator、first、inputValue 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(Number(await page.locator('.settings-form .el-input-number input').first().inputValue()), 15)
    // 通过 page.locator('.el-alert－warning').waitFor 完成 browser-overdraft 此阶段的边界操作
    await page.locator('.el-alert--warning').waitFor()
    // 通过 page.getByText('Synthetic Key', { exact: true }).waitFor 完成 browser-overdraft 此阶段的边界操作
    await page.getByText('Synthetic Key', { exact: true }).waitFor()
    // 核对 page、locator、nth、innerText 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(await page.locator('.el-table__body td').nth(3).innerText(), '20', 'Pending balance must reflect the API value')
    // 经 page.getByRole 准备 save，供后续回归核对使用
    const save = page.getByRole('button', { name: language === 'en' ? 'Save' : '保存', exact: true })
    // 通过 maximum.fill 完成 browser-overdraft 此阶段的边界操作
    await maximum.fill('90.5'); await save.click()
    // 通过 page.waitForFunction 完成 browser-overdraft 此阶段的边界操作
    await page.waitForFunction(() => document.querySelector('.el-card__header')?.textContent.includes('v4'))
    // 通过 page.reload 完成 browser-overdraft 此阶段的边界操作
    await page.reload(); await maximum.waitFor(); assert.equal(await maximum.inputValue(), '90.5')
    // 通过 state.setConflict 完成 browser-overdraft 此阶段的边界操作
    state.setConflict(true)
    // 通过 maximum.fill 完成 browser-overdraft 此阶段的边界操作
    await maximum.fill('95'); await save.click(); await page.locator('.el-alert--error').waitFor()
    // 核对 maximum、inputValue 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(await maximum.inputValue(), '95', 'Conflict retains user input')
    // 通过 page.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新'… 完成 browser-overdraft 此阶段的边界操作
    await page.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新', exact: true }).click()
    // 通过 page.waitForFunction 完成 browser-overdraft 此阶段的边界操作
    await page.waitForFunction(() => document.querySelector('.settings-form .el-form-item:nth-child(3) input')?.value === '90.5')
    // 通过 page.screenshot 完成 browser-overdraft 此阶段的边界操作
    await page.screenshot({ path: resolve(output, `settings-${language}.png`), fullPage: true })
    // 保存 count 的阶段状态，供 browser-overdraft 后续判断与输出使用
    const count = calls.filter(method => method === 'PUT').length
    // 通过 maximum.fill 完成 browser-overdraft 此阶段的边界操作
    await maximum.fill('-1'); await save.click(); await page.locator('.el-alert--error').waitFor()
    // 核对 calls、filter、method、length 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(calls.filter(method => method === 'PUT').length, count, 'Invalid values are rejected before write')
    // 通过 state.setConflict 完成 browser-overdraft 此阶段的边界操作
    state.setConflict(false); state.setSaveFailure(true)
    // 通过 maximum.fill 完成 browser-overdraft 此阶段的边界操作
    await maximum.fill('90.5'); await save.click()
    // 通过 page.locator('.el-alert－error').getByText('Synthetic save failure', {… 完成 browser-overdraft 此阶段的边界操作
    await page.locator('.el-alert--error').getByText('Synthetic save failure', { exact: true }).waitFor()
    // 核对 maximum、inputValue 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(await maximum.inputValue(), '90.5', 'Other save failures remain visible and preserve input')
    // 核对 calls、filter、method、length 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(calls.filter(method => method === 'PUT').length, count + 1)
    // 通过 context.close 完成 browser-overdraft 此阶段的边界操作
    await context.close()
  }
  // 经 session 准备 admin，供后续回归核对使用
  const admin = await session('admin')
  // 通过 admin.page.goto 完成 browser-overdraft 此阶段的边界操作
  await admin.page.goto(origin + '/enterprise-settings')
  // 通过 admin.page.locator('.el-alert－info').first().waitFor 完成 browser-overdraft 此阶段的边界操作
  await admin.page.locator('.el-alert--info').first().waitFor()
  // 核对 admin、calls、length 满足 browser-overdraft 的回归契约，失败即停止验收
  assert.equal(admin.calls.length, 0, 'Admin must select an enterprise explicitly')
  // 通过 admin.page.goto 完成 browser-overdraft 此阶段的边界操作
  await admin.page.goto(origin + '/enterprise-settings?enterprise_id=700')
  // 通过 admin.page.locator('.settings-form').waitFor 完成 browser-overdraft 此阶段的边界操作
  await admin.page.locator('.settings-form').waitFor()
  // 核对 admin、calls、includes 满足 browser-overdraft 的回归契约，失败即停止验收
  assert.ok(admin.calls.includes('GET'))
  // 通过 admin.context.close 完成 browser-overdraft 此阶段的边界操作
  await admin.context.close()
  // 逐项处理 ，限定本轮处理的输入范围
  for (const role of ['finance_admin', 'department_admin', 'employee']) {
    // 经 session 准备 state，供后续回归核对使用
    const state = await session(role)
    // 通过 state.page.goto 完成 browser-overdraft 此阶段的边界操作
    await state.page.goto(origin + '/enterprise-settings')
    // 通过 state.page.waitForURL 完成 browser-overdraft 此阶段的边界操作
    await state.page.waitForURL(url => !url.pathname.includes('enterprise-settings'))
    // 核对 state、calls、length 满足 browser-overdraft 的回归契约，失败即停止验收
    assert.equal(state.calls.length, 0)
    // 通过 state.context.close 完成 browser-overdraft 此阶段的边界操作
    await state.context.close()
  }
  // 核对 failures 满足 browser-overdraft 的回归契约，失败即停止验收
  assert.deepEqual(failures, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Overdraft SPA passed: zh/en, values, save/reload/CAS conflict, warning/pending balances, validation, explicit admin scope and forbidden roles. API responses are synthetic; MySQL API tests run separately.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(resolve => server.close(resolve)) }

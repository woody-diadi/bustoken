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
const dist = resolve(root, 'dist'), output = resolve(root, '../test/report/request-audit-browser')
// 通过 mkdir 完成 browser-request-audit 此阶段的边界操作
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
    // 通过 response.writeHead 完成 browser-request-audit 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' })
    // 通过 response.end 完成 browser-request-audit 此阶段的边界操作
    response.end(await readFile(target))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { response.writeHead(404); response.end() }
})
// 通过 Promise 完成 browser-request-audit 此阶段的边界操作
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
// 保存 origin 的阶段状态，供 browser-request-audit 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) })
// 固定 failures 的成员与顺序，使后续处理有明确输入范围
const failures = []
// 固定 entry 的成员与顺序，使后续处理有明确输入范围
const entry = {
  id: 'synthetic-audit-arrival', enterprise_id: 700, request_id: 'synthetic-model-request',
  trace_id: 'synthetic-trace', protocol: 'openai_chat', request_model: 'synthetic-model',
  status: 'completed', stage: 'settlement', http_status: 200, created_at: '2026-10-23T12:00:00Z',
}
// 固定 recording 的成员与顺序，使后续处理有明确输入范围
const recording = {
  instance_id: 'audit-service', recording: 'unknown', counts: {},
  database_backlog: { pending: 42, oldest_age_seconds: 65 }, spool: { files: 8 },
  instances: [
    { instance_id: 'synthetic-gateway-1', recording: 'unavailable', counts: { gaps: 3 }, observed_at: '2026-10-23T12:00:00Z' },
    { instance_id: 'synthetic-gateway-2', recording: 'spool', counts: { gaps: 0 }, observed_at: '2026-10-23T12:00:01Z' },
  ],
}
// 定义异步函数 session，接收 role, language = 'zh-CN'
async function session(role, language = 'zh-CN') {
  // 经 browser.newContext 准备 context，供后续回归核对使用
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7001, username: 'synthetic-' + role, role, enterprise_id: role === 'admin' ? null : 700, is_active: true }
  // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
  const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
  // 通过 context.addInitScript 完成 browser-request-audit 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language)
  }, { user, token, language })
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围
  const calls = []; let statusFailure = false
  // 通过 context.route 完成 browser-request-audit 此阶段的边界操作
  await context.route('**/*', async route => {
    // 经 route.request 准备 request，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
    const request = route.request(), url = new URL(request.url())
    // 核对 url、origin 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(url.origin, origin, 'Browser must never contact external services')
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 核对 request、method 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(request.method(), 'GET', 'Read-only smoke must not mutate any state')
    // 固定 data 的成员与顺序，使后续处理有明确输入范围
    let data = { items: [], total: 0, unread_count: 0 }
    // 根据 url、pathname、includes 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/auth/profile')) data = user
    // Valid synthetic status follows LicensingStatusRead; run the real lifecycle
    // logic without adding an unrelated licensing outage to audit screenshots.
    if (url.pathname.endsWith('/licensing/status')) data = {
      stage: 'p2_enforcement', enforcement_enabled: true, user_admission_enforced: true,
      license_verification: 'verified', effective_edition: 'community',
      catalog_revision: 'synthetic-audit-smoke', catalog_status: 'confirmed',
      user_count_policy: 'enabled_undeleted_accounts', user_count_policy_status: 'confirmed',
      count_scope: 'deployment', user_count: 1, community_user_limit: 10,
      authorized_user_limit: 10, user_limit_exceeded: false,
      commercial_license_required_by_people: false, minimum_edition_by_people: 'community',
      license_source: 'community_policy', expires_at: null, verification_error_code: null,
    }
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/user/language')) data = { language }
    // 根据 test、url、pathname 区分处理路径，只推进当前适用的逻辑
    if (/approval\/(templates|requests)$/.test(url.pathname)) data = []
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/approval/workflows/status')) data = {}
    // 根据 url、pathname、endsWith 区分处理路径，只推进当前适用的逻辑
    if (url.pathname.endsWith('/request-audit/recording-status')) {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push('status')
      // 核对 role 满足 browser-request-audit 的回归契约，失败即停止验收
      assert.equal(role, 'admin', 'Tenant roles must never request global recording status')
      // 根据 statusFailure 区分处理路径，只推进当前适用的逻辑
      if (statusFailure) return route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ code: 503, message: 'Synthetic audit status outage' }) })
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = recording
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (url.pathname.endsWith('/request-audit')) {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push('list')
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = { items: [entry], total: 1, page: 1, per_page: 20 }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (url.pathname.endsWith('/request-audit/' + entry.id)) {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push('detail')
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = {
        entry, final_recording: 'not_confirmed', recording_at: 'latest_persisted_stage',
        response_header_recording_at: 'response-start', truncated: {},
        timeline: [], content_events: [], review_calls: [], attempts: [], usage_facts: [],
        gateway_request: null, response: null,
      }
    }
    // 通过 route.fulfill 完成 browser-request-audit 此阶段的边界操作
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data, message: 'OK' }) })
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage()
  // 通过 page.on 完成 browser-request-audit 此阶段的边界操作
  page.on('pageerror', error => failures.push(error.message))
  // 将 context、page、calls、setStatusFailure、value 交还调用方，结束本次处理路径
  return { context, page, calls, setStatusFailure: value => { statusFailure = value } }
}
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 经 session 准备 state，供后续回归核对使用；保存 { page, context, calls } 的阶段状态，供 browser-request-audit 后续判断与输出使用
    const state = await session('admin', language), { page, context, calls } = state
    // 保存 labels 的阶段状态，供 browser-request-audit 后续判断与输出使用
    const labels = JSON.parse(await readFile(resolve(root, `src/locales/${language}/content_safety.json`), 'utf8')).contentSafety.requestAudit.recording
    // 保存 common 的阶段状态，供 browser-request-audit 后续判断与输出使用
    const common = JSON.parse(await readFile(resolve(root, `src/locales/${language}/common.json`), 'utf8')).common
    // 通过 page.goto 完成 browser-request-audit 此阶段的边界操作
    await page.goto(origin + '/request-audit')
    // 经 page.getByTestId 准备 panel，供后续回归核对使用
    const panel = page.getByTestId('audit-recording-panel')
    // 通过 panel.locator('li').filter({ hasText: labels.states.unavailable }).wa… 完成 browser-request-audit 此阶段的边界操作
    await panel.locator('li').filter({ hasText: labels.states.unavailable }).waitFor()
    // 通过 panel.locator('li').filter({ hasText: labels.states.spool }).waitFor 完成 browser-request-audit 此阶段的边界操作
    await panel.locator('li').filter({ hasText: labels.states.spool }).waitFor()
    // 核对 page、locator、count 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(await page.locator('.licensing-lifecycle-notice').count(), 0, 'Valid licensing fixture must not introduce an unrelated failure banner')
    // 核对 panel、locator、allTextContents、slice 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.deepEqual((await panel.locator('dd').allTextContents()).slice(0, 4), ['1', '1', '3', '42'])
    // 核对 panel、innerText、includes、labels、headerNote 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.ok((await panel.innerText()).includes(labels.headerNote))
    // 经 page.locator('.el-table__body .el-table__row').first 准备 row，供后续回归核对使用
    const row = page.locator('.el-table__body .el-table__row').first()
    // 通过 row.getByText(entry.id, { exact: true }).waitFor 完成 browser-request-audit 此阶段的边界操作
    await row.getByText(entry.id, { exact: true }).waitFor()
    // 通过 page.screenshot 完成 browser-request-audit 此阶段的边界操作
    await page.screenshot({ path: resolve(output, `degraded-${language}.png`), fullPage: true })
    // 通过 row.click 完成 browser-request-audit 此阶段的边界操作
    await row.click()
    // 经 page.locator 准备 drawer，供后续回归核对使用
    const drawer = page.locator('.el-drawer')
    // 通过 drawer.getByText(labels.finalStates.not_confirmed, { exact: true }).w… 完成 browser-request-audit 此阶段的边界操作
    await drawer.getByText(labels.finalStates.not_confirmed, { exact: true }).waitFor()
    // 通过 drawer.getByText(labels.finalNote, { exact: true }).waitFor 完成 browser-request-audit 此阶段的边界操作
    await drawer.getByText(labels.finalNote, { exact: true }).waitFor()
    // 通过 drawer.getByText(labels.headerNote, { exact: true }).waitFor 完成 browser-request-audit 此阶段的边界操作
    await drawer.getByText(labels.headerNote, { exact: true }).waitFor()
    // 通过 page.screenshot 完成 browser-request-audit 此阶段的边界操作
    await page.screenshot({ path: resolve(output, `unconfirmed-${language}.png`), fullPage: true })
    // 通过 drawer.locator('.el-drawer__close-btn').click 完成 browser-request-audit 此阶段的边界操作
    await drawer.locator('.el-drawer__close-btn').click()
    // 通过 state.setStatusFailure 完成 browser-request-audit 此阶段的边界操作
    state.setStatusFailure(true)
    // 通过 panel.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新… 完成 browser-request-audit 此阶段的边界操作
    await panel.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新', exact: true }).click()
    // 通过 panel.getByText(labels.fetchFailed, { exact: true }).waitFor 完成 browser-request-audit 此阶段的边界操作
    await panel.getByText(labels.fetchFailed, { exact: true }).waitFor()
    // 核对 row、isVisible 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.ok(await row.isVisible(), 'Status failure must leave request records visible')
    // 保存 before 的阶段状态，供 browser-request-audit 后续判断与输出使用
    const before = calls.filter(name => name === 'list').length
    // 通过 page.getByRole('button', { name: common.search, exact: true }).click 完成 browser-request-audit 此阶段的边界操作
    await page.getByRole('button', { name: common.search, exact: true }).click()
    // 通过 row.getByText(entry.id, { exact: true }).waitFor 完成 browser-request-audit 此阶段的边界操作
    await row.getByText(entry.id, { exact: true }).waitFor()
    // 核对 calls、filter、name、length 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(calls.filter(name => name === 'list').length, before + 1, 'List queries remain usable during status outage')
    // 通过 page.screenshot 完成 browser-request-audit 此阶段的边界操作
    await page.screenshot({ path: resolve(output, `status-failure-${language}.png`), fullPage: true })
    // 通过 state.setStatusFailure 完成 browser-request-audit 此阶段的边界操作
    state.setStatusFailure(false)
    // 通过 panel.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新… 完成 browser-request-audit 此阶段的边界操作
    await panel.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新', exact: true }).click()
    // 通过 panel.locator('li').filter({ hasText: labels.states.unavailable }).wa… 完成 browser-request-audit 此阶段的边界操作
    await panel.locator('li').filter({ hasText: labels.states.unavailable }).waitFor()
    // 核对 calls、filter、name、length 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(calls.filter(name => name === 'status').length, 3)
    // 通过 context.close 完成 browser-request-audit 此阶段的边界操作
    await context.close()
  }
  // 经 session 准备 owner，供后续回归核对使用
  const owner = await session('enterprise_owner')
  // 通过 owner.page.goto 完成 browser-request-audit 此阶段的边界操作
  await owner.page.goto(origin + '/request-audit')
  // 通过 owner.page.locator('.el-table__body .el-table__row').first().getByTex… 完成 browser-request-audit 此阶段的边界操作
  await owner.page.locator('.el-table__body .el-table__row').first().getByText(entry.id, { exact: true }).waitFor()
  // 核对 owner、page、getByTestId、count 满足 browser-request-audit 的回归契约，失败即停止验收
  assert.equal(await owner.page.getByTestId('audit-recording-panel').count(), 0)
  // 核对 owner、calls、filter、name、length 满足 browser-request-audit 的回归契约，失败即停止验收
  assert.equal(owner.calls.filter(name => name === 'status').length, 0)
  // 通过 owner.page.screenshot 完成 browser-request-audit 此阶段的边界操作
  await owner.page.screenshot({ path: resolve(output, 'enterprise-owner.png'), fullPage: true })
  // 通过 owner.context.close 完成 browser-request-audit 此阶段的边界操作
  await owner.context.close()
  // 逐项处理 ，限定本轮处理的输入范围
  for (const role of ['employee', 'finance_admin']) {
    // 经 session 准备 state，供后续回归核对使用
    const state = await session(role)
    // 通过 state.page.goto 完成 browser-request-audit 此阶段的边界操作
    await state.page.goto(origin + '/request-audit')
    // 通过 state.page.waitForURL 完成 browser-request-audit 此阶段的边界操作
    await state.page.waitForURL(url => !url.pathname.includes('request-audit'))
    // 核对 state、calls、filter、name、length 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(state.calls.filter(name => name === 'status').length, 0)
    // 核对 state、page、getByTestId、count 满足 browser-request-audit 的回归契约，失败即停止验收
    assert.equal(await state.page.getByTestId('audit-recording-panel').count(), 0)
    // 通过 state.context.close 完成 browser-request-audit 此阶段的边界操作
    await state.context.close()
  }
  // 核对 failures 满足 browser-request-audit 的回归契约，失败即停止验收
  assert.deepEqual(failures, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Audit Chromium SPA passed: zh/en degradation and gap counts, backlog, response-start/not-confirmed detail, 503 status isolation with usable list, recovery refresh, owner no-status access and forbidden-role redirects. All API data is synthetic; backend/MySQL evidence is separate.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(resolve => server.close(resolve)) }

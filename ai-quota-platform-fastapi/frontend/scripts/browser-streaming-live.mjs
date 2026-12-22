/** Real production SPA + TCP role proxy. No API response mocks or injected identity. */
import assert from 'node:assert/strict'
// 复用 node:child_process 的正式接口，避免在本模块复制其实现
import { spawn } from 'node:child_process'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer, request as proxyRequest } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { mkdir, readFile, writeFile } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, extname, resolve, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath, pathToFileURL } from 'node:url'
// 经 resolve 准备 root，供后续回归核对使用
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 JSON.parse 准备 config，供后续回归核对使用
const config = JSON.parse(process.env.BROWSER_LIVE_PRIVATE_CONFIG)
// 经 resolve 准备 out，供后续回归核对使用
const out = resolve(config.output); await mkdir(out, { recursive: true })
// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE || resolve(root, '../docs/flowcharts/node_modules/playwright/index.mjs')).href)
// 经 resolve 准备 dist，供后续回归核对使用；固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 errors 的成员与顺序，使后续处理有明确输入范围；固定 checks 的成员与顺序，使后续处理有明确输入范围
const dist = resolve(root, 'dist'), calls = [], errors = [], checks = []
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (request, response) => {
  // 经 URL 准备 url，供后续回归核对使用
  const url = new URL(request.url, 'http://localhost')
  // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/v1/')) {
    // 保存 role 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const role = url.pathname.startsWith('/v1/') ? 'gateway' : /^\/api\/v1\/(?:request-audit|audit-logs|audit-compliance|operation-history)(?:\/|$)/.test(url.pathname) ? 'audit' : 'management'
    // 经 proxyRequest 准备 forwarded，供后续回归核对使用
    const forwarded = proxyRequest({ hostname: '127.0.0.1', port: config.ports[role], path: request.url, method: request.method, headers: { ...request.headers, host: `127.0.0.1:${config.ports[role]}` } }, upstream => {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push({ method: request.method, path: url.pathname, role, status: upstream.statusCode })
      // 通过 response.writeHead 完成 browser-streaming-live 此阶段的边界操作
      response.writeHead(upstream.statusCode, upstream.headers); upstream.pipe(response)
    })
    // 通过 forwarded.on 完成 browser-streaming-live 此阶段的边界操作
    forwarded.on('error', error => { errors.push(`proxy:${role}:${error.code}`); response.writeHead(502).end() })
    // 通过 request.pipe 完成 browser-streaming-live 此阶段的边界操作
    request.pipe(forwarded); return
  }
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 resolve 准备 target，供后续回归核对使用
    let target = resolve(dist, '.' + decodeURIComponent(url.pathname))
    // 核对 target、startsWith、dist、sep 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.ok(target.startsWith(dist + sep) || target === dist)
    // 根据 extname、target 区分处理路径，只推进当前适用的逻辑
    if (!extname(target)) target = resolve(dist, 'index.html')
    // 通过 response.setHeader 完成 browser-streaming-live 此阶段的边界操作
    response.setHeader('Content-Type', ({ '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png' })[extname(target)] || 'application/octet-stream')
    // 通过 response.end 完成 browser-streaming-live 此阶段的边界操作
    response.end(await readFile(target))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { response.writeHead(404).end() }
})
// 通过 Promise 完成 browser-streaming-live 此阶段的边界操作
await new Promise(done => server.listen(0, '127.0.0.1', done))
// 保存 origin 的阶段状态，供 browser-streaming-live 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || '/usr/bin/chromium' })
// 固定 result 的成员与顺序，使后续处理有明确输入范围
const result = { apiMode: 'actual TCP management/gateway/audit with real database and consumers', browser: browser.version(), checks, calls, errors }
// 定义异步函数 login，接收 role, language
async function login(role, language) {
  // 经 browser.newContext 准备 context，供后续回归核对使用
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
  // 通过 context.addInitScript 完成 browser-streaming-live 此阶段的边界操作
  await context.addInitScript(language => localStorage.setItem('language', language), language)
  // Network guard only: every allowed API response still comes from its actual service.
  await context.route('**/*', route => {
    // 核对 URL、route、request、url、origin 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(new URL(route.request().url()).origin, origin, 'No external network destination is allowed')
    // 将 route、continue 交还调用方，结束本次处理路径
    return route.continue()
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage(); page.on('pageerror', error => errors.push(error.message))
  // 通过 page.goto 完成 browser-streaming-live 此阶段的边界操作
  await page.goto(origin + '/login')
  // 通过 page.locator('input[type=text]').fill 完成 browser-streaming-live 此阶段的边界操作
  await page.locator('input[type=text]').fill(config.users[role]); await page.locator('input[type=password]').fill(config.password)
  // 经 page.waitForResponse 准备 logged，供后续回归核对使用
  const logged = page.waitForResponse(response => response.url().endsWith('/auth/login') && response.request().method() === 'POST')
  // 通过 page.locator('.login-button').click 完成 browser-streaming-live 此阶段的边界操作
  await page.locator('.login-button').click(); const response = await logged
  // 核对 response、status 满足 browser-streaming-live 的回归契约，失败即停止验收
  assert.equal(response.status(), 200, `actual ${role} login`)
  // 通过 page.waitForURL 完成 browser-streaming-live 此阶段的边界操作
  await page.waitForURL(url => !url.pathname.includes('/login'))
  // 通过 page.locator('.language-switcher').click 完成 browser-streaming-live 此阶段的边界操作
  await page.locator('.language-switcher').click()
  // 经 page.waitForResponse 准备 languageSaved，供后续回归核对使用
  const languageSaved = page.waitForResponse(response => response.url().endsWith('/user/language') && response.request().method() === 'PUT')
  // 通过 page.getByRole('menuitem', { name: language === 'en' ? 'English' : '中… 完成 browser-streaming-live 此阶段的边界操作
  await page.getByRole('menuitem', { name: language === 'en' ? 'English' : '中文', exact: true }).click()
  // 核对 languageSaved、status 满足 browser-streaming-live 的回归契约，失败即停止验收
  assert.equal((await languageSaved).status(), 200)
  // 经 checks.push 累积本轮成员，让后续处理使用完整列表
  checks.push({ role, language, actualLogin: true })
  // 将 context、page 交还调用方，结束本次处理路径
  return { context, page }
}
// 定义函数 atoms，接收 value
function atoms(value) {
  // 经 String 准备 text，供后续回归核对使用
  const text = String(value); assert.match(text, /^-?\d+(?:\.\d{1,12})?$/)
  // 经 text.replace(/^-/, '').split 准备 [integer, fraction = '']，供后续回归核对使用
  const [integer, fraction = ''] = text.replace(/^-/, '').split('.')
  // 将 text、startsWith、BigInt、integer、fraction 交还调用方，结束本次处理路径
  return (text.startsWith('-') ? -1n : 1n) * (BigInt(integer) * 1000000000000n + BigInt(fraction.padEnd(12, '0')))
}
// 定义异步函数 api，接收 page, path, method = 'GET', body
async function api(page, path, method = 'GET', body) {
  // 将 page、evaluate、path、method、body 交还调用方，结束本次处理路径
  return page.evaluate(async ({ path, method, body }) => {
    // 经 fetch 准备 response，供后续回归核对使用
    const response = await fetch(path, { method, headers: { Authorization: 'Bearer ' + localStorage.getItem('token'), 'Content-Type': 'application/json', 'X-Operation-Comment': 'Isolated browser acceptance' }, ...(body === undefined ? {} : { body: JSON.stringify(body) }) })
    // 将 status、response、body、json 交还调用方，结束本次处理路径
    return { status: response.status, body: await response.json() }
  }, { path, method, body })
}
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 经 login 准备 { context, page }，供后续回归核对使用
    const { context, page } = await login('owner', language)
    // 通过 page.goto 完成 browser-streaming-live 此阶段的边界操作
    await page.goto(origin + '/enterprise-settings')
    // 经 page.locator('.settings-form .el-form-item').nth(2).lo… 准备 maximum，供后续回归核对使用
    const maximum = page.locator('.settings-form .el-form-item').nth(2).locator('input'); await maximum.waitFor()
    // 经 page.locator('.settings-form .el-input-number input').… 准备 ratio，供后续回归核对使用
    const ratio = page.locator('.settings-form .el-input-number input').first()
    // 通过 ratio.fill 完成 browser-streaming-live 此阶段的边界操作
    await ratio.fill('15'); await ratio.press('Tab')
    // 经 page.locator('.settings-form').getByRole 准备 toggle，供后续回归核对使用
    const toggle = page.locator('.settings-form').getByRole('switch')
    // 根据 toggle、getAttribute 区分处理路径，只推进当前适用的逻辑
    if (await toggle.getAttribute('aria-checked') !== 'true') await page.locator('.settings-form .el-switch').click()
    // 保存 maximumValue 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const maximumValue = language === 'en' ? '90.5' : '80.25'; await maximum.fill(maximumValue)
    // 经 page.waitForResponse 准备 saved，供后续回归核对使用
    const saved = page.waitForResponse(response => response.url().includes('/enterprise-overdraft-policy') && response.request().method() === 'PUT')
    // 通过 page.getByRole('button', { name: language === 'en' ? 'Save' : '保存', e… 完成 browser-streaming-live 此阶段的边界操作
    await page.getByRole('button', { name: language === 'en' ? 'Save' : '保存', exact: true }).click()
    // 保存 savedResponse 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const savedResponse = await saved; assert.equal(savedResponse.status(), 200)
    // 经 savedResponse.json 准备 savedBody，供后续回归核对使用
    const savedBody = await savedResponse.json(); assert.equal(Number(savedBody.data.settings.max_quota_eq), Number(maximumValue))
    // 通过 page.reload 完成 browser-streaming-live 此阶段的边界操作
    await page.reload(); await maximum.waitFor(); assert.equal(Number(await maximum.inputValue()), Number(maximumValue))
    // A real competing writer increments the version; the stale form must not overwrite it.
    const competing = await api(page, '/api/v1/enterprise-overdraft-policy', 'PUT', { expected_version: savedBody.data.version, settings: savedBody.data.settings })
    // 核对 competing、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(competing.status, 200)
    // 通过 maximum.fill 完成 browser-streaming-live 此阶段的边界操作
    await maximum.fill('95')
    // 经 page.waitForResponse 准备 rejected，供后续回归核对使用
    const rejected = page.waitForResponse(response => response.url().includes('/enterprise-overdraft-policy') && response.request().method() === 'PUT')
    // 通过 page.getByRole('button', { name: language === 'en' ? 'Save' : '保存', e… 完成 browser-streaming-live 此阶段的边界操作
    await page.getByRole('button', { name: language === 'en' ? 'Save' : '保存', exact: true }).click()
    // 核对 rejected、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal((await rejected).status(), 409)
    // 保存 conflictText 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const conflictText = language === 'en' ? 'Settings changed elsewhere. Refresh before saving again.' : '配置已被其他操作更新，请刷新后重新保存。'
    // 通过 page.locator('.el-alert－error').getByText(conflictText, { exact: true… 完成 browser-streaming-live 此阶段的边界操作
    await page.locator('.el-alert--error').getByText(conflictText, { exact: true }).waitFor()
    // 核对 maximum、inputValue 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(await maximum.inputValue(), '95')
    // 核对 page、locator、allTextContents、every、text 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.ok((await page.locator('.el-message--error').allTextContents()).every(text => !text.includes('overdraft_policy_version_conflict')), 'Raw backend CAS code must not escape into the toast')
    // 通过 page.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新'… 完成 browser-streaming-live 此阶段的边界操作
    await page.getByRole('button', { name: language === 'en' ? 'Refresh' : '刷新', exact: true }).click()
    // 通过 page.waitForFunction 完成 browser-streaming-live 此阶段的边界操作
    await page.waitForFunction(value => document.querySelector('.settings-form .el-form-item:nth-child(3) input')?.value === value, maximumValue)
    // 经 api 准备 accounts，供后续回归核对使用
    const accounts = await api(page, '/api/v1/enterprise-overdraft-policy/accounts')
    // 核对 accounts、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(accounts.status, 200); assert.equal(accounts.body.data.items.length, 1)
    // 逐项处理 accounts、body、data、items，限定本轮处理的输入范围
    for (const account of accounts.body.data.items) {
      // 保存 available 的阶段状态，供 browser-streaming-live 后续判断与输出使用
      const available = atoms(account.balance_quota_eq) - atoms(account.reserved_quota_eq) + atoms(account.overdraft.limit_quota_eq)
      // 核对 atoms、account、effective_available_quota_eq 满足 browser-streaming-live 的回归契约，失败即停止验收
      assert.equal(atoms(account.effective_available_quota_eq), available > 0n ? available : 0n)
      assert.equal(atoms(account.overdraft.limit_quota_eq), atoms('3')) // Actual seeded cycle grant is 20; 15% is 3.
    }
    // 经 checks.push 累积本轮成员，让后续处理使用完整列表
    checks.push({ role: 'owner', language, exactAccountFormula: true, accounts: accounts.body.data.items.length })
    // 通过 page.screenshot 完成 browser-streaming-live 此阶段的边界操作
    await page.screenshot({ path: resolve(out, `live-owner-settings-${language}.png`), fullPage: true, animations: 'disabled' })
    // 核对 api、page、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal((await api(page, '/api/v1/enterprise-overdraft-policy?enterprise_id=2')).status, 403)
    // 经 api 准备 ownerRecording，供后续回归核对使用
    const ownerRecording = await api(page, '/api/v1/request-audit/recording-status'); assert.equal(ownerRecording.status, 403)
    // 保存 trace 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const trace = `${config.tracePrefix}-${language}`
    // 经 page.evaluate 准备 model，供后续回归核对使用
    const model = await page.evaluate(async ({ key, trace }) => {
      // 经 fetch 准备 response，供后续回归核对使用
      const response = await fetch('/v1/chat/completions', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + key, 'X-Trace-ID': trace }, body: JSON.stringify({ model: 'deepseek-chat', stream: true, messages: [{ role: 'user', content: 'Synthetic live browser acceptance' }] }) })
      // 经 response.text 准备 body，供后续回归核对使用
      const body = await response.text(); return { status: response.status, done: body.includes('[DONE]'), controlledUsage: /"prompt_tokens":\s*100/.test(body), recording: response.headers.get('x-request-audit-recording'), recordingAt: response.headers.get('x-request-audit-recording-at') }
    }, { key: config.accessKey, trace })
    // 核对 model、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(model.status, 200); assert.ok(model.done && model.controlledUsage); assert.equal(model.recordingAt, 'response-start')
    // 预留 entry 的阶段状态，由实际命中的处理路径决定其内容；预留 detail 的阶段状态，由实际命中的处理路径决定其内容
    let entry, detail
    // 保存 deadline 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const deadline = Date.now() + 90000
    // 以 Date、now、deadline 约束重复处理，避免越过此处约定的终止边界
    while (Date.now() < deadline) {
      // 经 api 准备 response，供后续回归核对使用
      const response = await api(page, '/api/v1/request-audit?per_page=100')
      // 核对 response、status 满足 browser-streaming-live 的回归契约，失败即停止验收
      assert.equal(response.status, 200)
      // 同步 entry 的阶段状态，使后续读取反映本次处理结果
      entry = response.body.data.items.find(item => item.trace_id === trace && item.status === 'completed')
      // 根据 entry 区分处理路径，只推进当前适用的逻辑
      if (entry) { detail = await api(page, `/api/v1/request-audit/${entry.id}`); if (detail.body.data.gateway_request?.status === 'accounted') break }
      // 通过 Promise 完成 browser-streaming-live 此阶段的边界操作
      await new Promise(done => setTimeout(done, 250))
    }
    // 核对 detail、body、data、gateway_request、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(detail?.body.data.gateway_request?.status, 'accounted', 'real consumers must finish accounting')
    // 核对 detail、body、data、usage_facts、length 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(detail.body.data.usage_facts.length, 1); assert.equal(detail.body.data.final_recording, 'recorded')
    // 核对 detail、body、data、attempts、length 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(detail.body.data.attempts.length, 1)
    // 保存 attempt 的阶段状态，供 browser-streaming-live 后续判断与输出使用；保存 usage 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const attempt = detail.body.data.attempts[0], usage = detail.body.data.usage_facts[0]
    // 固定 tierEvidence 的成员与顺序，使后续处理有明确输入范围
    const tierEvidence = { gateway: detail.body.data.gateway_request.service_tier_audit, attempt: attempt.service_tier_audit, usage: usage.service_tier_audit }
    // 核对 tierEvidence、gateway、client、present 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(tierEvidence.gateway.client.present, false)
    // 核对 tierEvidence、gateway 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.ok(!('billing_tier' in tierEvidence.gateway), 'Gateway summaries must not invent a settled tier')
    // 核对 tierEvidence、attempt、policy、action、length 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.ok(typeof tierEvidence.attempt.policy.action === 'string' && tierEvidence.attempt.policy.action.length > 0)
    // 核对 tierEvidence、usage、billing_tier 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(tierEvidence.usage.billing_tier, 'default')
    // 逐项处理 detail、body、data、gateway_request、attempt，限定本轮处理的输入范围
    for (const row of [detail.body.data.gateway_request, attempt, usage]) {
      // 逐项处理 ，限定本轮处理的输入范围
      for (const secret of ['estimate_snapshot', 'pricing_snapshot', 'evidence_snapshot', 'raw_usage_snapshot']) assert.ok(!(secret in row), `No full ${secret} in audit response`)
    }

    // 通过 page.goto 完成 browser-streaming-live 此阶段的边界操作
    await page.goto(origin + '/request-audit'); await page.getByText(entry.id, { exact: true }).first().waitFor()
    // 通过 page.getByText(entry.id, { exact: true }).first().click 完成 browser-streaming-live 此阶段的边界操作
    await page.getByText(entry.id, { exact: true }).first().click(); await page.locator('.el-drawer').waitFor()
    // 通过 page.screenshot 完成 browser-streaming-live 此阶段的边界操作
    await page.screenshot({ path: resolve(out, `live-owner-audit-detail-${language}.png`), fullPage: true, animations: 'disabled' })
    // 保存 auditLabels 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const auditLabels = JSON.parse(await readFile(resolve(root, `src/locales/${language}/content_safety.json`), 'utf8')).contentSafety.requestAudit
    // 保存 priceLabels 的阶段状态，供 browser-streaming-live 后续判断与输出使用
    const priceLabels = JSON.parse(await readFile(resolve(root, `src/locales/${language}/payg.json`), 'utf8')).payg
    // 定义异步函数 expandedTier，接收 heading, label, expected, screenshot
    async function expandedTier(heading, label, expected, screenshot) {
      // 经 page.getByRole('heading', { name: heading, exact: true… 准备 table，供后续回归核对使用
      const table = page.getByRole('heading', { name: heading, exact: true }).locator('xpath=following-sibling::div[contains(@class,"el-table")][1]')
      // 通过 table.locator('.el-table__expand-icon').first().click 完成 browser-streaming-live 此阶段的边界操作
      await table.locator('.el-table__expand-icon').first().click()
      // 经 table.locator('.el-table__expanded-cell section').first 准备 card，供后续回归核对使用
      const card = table.locator('.el-table__expanded-cell section').first()
      // 经 card.locator('.el-descriptions__label').filter({ hasTe… 准备 value，供后续回归核对使用
      const value = card.locator('.el-descriptions__label').filter({ hasText: label }).locator('xpath=following-sibling::*[1]')
      // 通过 value.waitFor 完成 browser-streaming-live 此阶段的边界操作
      await value.waitFor(); assert.equal((await value.innerText()).trim(), expected)
      // 通过 card.screenshot 完成 browser-streaming-live 此阶段的边界操作
      await card.screenshot({ path: resolve(out, screenshot), animations: 'disabled' })
    }
    // 通过 expandedTier 完成 browser-streaming-live 此阶段的边界操作
    await expandedTier(auditLabels.attempts, priceLabels.policyAction, tierEvidence.attempt.policy.action, `live-attempt-tier-${language}.png`)
    // 通过 expandedTier 完成 browser-streaming-live 此阶段的边界操作
    await expandedTier(auditLabels.settlements, priceLabels.billingTier, tierEvidence.usage.billing_tier, `live-usage-tier-${language}.png`)

    // 核对 page、getByTestId、count 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(await page.getByTestId('audit-recording-panel').count(), 0)
    // 经 checks.push 累积本轮成员，让后续处理使用完整列表
    checks.push({ role: 'owner', language, policyVersion: competing.body.data.version, staleSaveStatus: 409, maximum: maximumValue, crossTenantStatus: 403, recordingStatus: 403, trace, requestId: entry.request_id, auditId: entry.id, model, gatewayStatus: detail.body.data.gateway_request.status, usageFacts: detail.body.data.usage_facts.length, attemptId: attempt.id, usageId: usage.id, tierEvidence, expandedTierCards: true })
    // 通过 context.close 完成 browser-streaming-live 此阶段的边界操作
    await context.close()
    // 经 login 准备 administrator，供后续回归核对使用
    const administrator = await login('admin', language)
    // 经 api 准备 license，供后续回归核对使用
    const license = await api(administrator.page, '/api/v1/licensing/status')
    // 核对 license、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(license.status, 200); assert.equal(license.body.data.license_verification, 'verified')
    // 通过 administrator.page.goto 完成 browser-streaming-live 此阶段的边界操作
    await administrator.page.goto(origin + '/enterprise-settings'); await administrator.page.locator('.el-alert--info').first().waitFor()
    // 核对 administrator、page、locator、count 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal(await administrator.page.locator('.settings-form').count(), 0)
    // 通过 administrator.page.goto 完成 browser-streaming-live 此阶段的边界操作
    await administrator.page.goto(origin + '/enterprise-settings?enterprise_id=1'); await administrator.page.locator('.settings-form').waitFor()
    // 通过 administrator.page.goto 完成 browser-streaming-live 此阶段的边界操作
    await administrator.page.goto(origin + '/request-audit'); const panel = administrator.page.getByTestId('audit-recording-panel'); await panel.waitFor()
    // 经 api 准备 status，供后续回归核对使用
    const status = await api(administrator.page, '/api/v1/request-audit/recording-status'); assert.equal(status.status, 200)
    // 核对 status、body、data、instances、length 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.ok(status.body.data.instances.length > 0)
    // 核对 status、body、data、instances、every 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.ok(status.body.data.instances.every(item => !(item.counts?.gaps)))
    // 通过 panel.locator('li').first().waitFor 完成 browser-streaming-live 此阶段的边界操作
    await panel.locator('li').first().waitFor()
    // 通过 administrator.page.screenshot 完成 browser-streaming-live 此阶段的边界操作
    await administrator.page.screenshot({ path: resolve(out, `live-admin-recording-${language}.png`), fullPage: true, animations: 'disabled' })
    // 经 checks.push 累积本轮成员，让后续处理使用完整列表
    checks.push({ role: 'admin', language, explicitTenantSelection: true, licenseVerification: 'verified', recordingStatus: 200, producers: status.body.data.instances.length })
    // 通过 administrator.context.close 完成 browser-streaming-live 此阶段的边界操作
    await administrator.context.close()
    // 经 login 准备 employee，供后续回归核对使用
    const employee = await login('employee', language)
    // 通过 employee.page.goto 完成 browser-streaming-live 此阶段的边界操作
    await employee.page.goto(origin + '/enterprise-settings'); await employee.page.waitForURL(url => !url.pathname.includes('/enterprise-settings'))
    // 核对 api、employee、page、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal((await api(employee.page, '/api/v1/enterprise-overdraft-policy')).status, 403)
    // 核对 api、employee、page、status 满足 browser-streaming-live 的回归契约，失败即停止验收
    assert.equal((await api(employee.page, '/api/v1/request-audit')).status, 403)
    // 通过 employee.page.screenshot 完成 browser-streaming-live 此阶段的边界操作
    await employee.page.screenshot({ path: resolve(out, `live-employee-denied-${language}.png`), fullPage: true, animations: 'disabled' })
    // 经 checks.push 累积本轮成员，让后续处理使用完整列表
    checks.push({ role: 'employee', language, forbiddenSettings: 403, forbiddenAudit: 403 })
    // 通过 employee.context.close 完成 browser-streaming-live 此阶段的边界操作
    await employee.context.close()
  }
  // Reuse the existing real collection workflow against the same actual role proxy.
  const collectionOutput = resolve(out, 'collections')
  // 经 spawn 准备 child，供后续回归核对使用
  const child = spawn(process.execPath, [resolve(root, 'scripts/browser-collections-live.mjs')], {
    cwd: root, stdio: 'inherit', env: { ...process.env,
      BROWSER_BASE_URL: origin, BROWSER_OUTPUT: collectionOutput,
      BROWSER_TEST_PASSWORD: config.password, BROWSER_OWNER_USERNAME: config.users.owner,
      BROWSER_ADMIN_USERNAME: config.users.admin, BROWSER_ENTERPRISE_ID: '1', BROWSER_EMPTY_SUPPLY: '0',
      BROWSER_SOURCE_PATTERN: config.supply.sourcePattern, BROWSER_POOL_LABEL: config.supply.poolLabel,
      BROWSER_NODE_MODULES: resolve(root, '../docs/flowcharts'),
    },
  })
  // 经 Promise 准备 collectionCode，供后续回归核对使用
  const collectionCode = await new Promise((done, reject) => { child.on('error', reject); child.on('exit', done) })
  // 核对 collectionCode 满足 browser-streaming-live 的回归契约，失败即停止验收
  assert.equal(collectionCode, 0, 'existing live collection workflow')
  // 同步 result.collections 的阶段状态，使后续读取反映本次处理结果
  result.collections = JSON.parse(await readFile(resolve(collectionOutput, 'actual-browser-result.json'), 'utf8'))
  // 核对 calls、filter、call、status 满足 browser-streaming-live 的回归契约，失败即停止验收
  assert.deepEqual(calls.filter(call => call.status >= 500), [], 'All real page APIs must avoid unexpected server errors')
  // 核对 errors 满足 browser-streaming-live 的回归契约，失败即停止验收
  assert.deepEqual(errors, []); result.result = 'passed'
// 在当前边界接管失败，按下方规则恢复状态或向上层报告
} catch (error) {
  // 同步 result.result 的阶段状态，使后续读取反映本次处理结果
  result.result = 'failed'; result.failure = { name: error.name, message: error.message }
  // 保存 index 的阶段状态，供 browser-streaming-live 后续判断与输出使用
  let index = 0
  // 逐项处理 browser、contexts，限定本轮处理的输入范围
  for (const context of browser.contexts()) for (const page of context.pages()) {
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try { await page.screenshot({ path: resolve(out, `failure-${index++}.png`), fullPage: true, animations: 'disabled', timeout: 5000 }) }
    catch { /* Failure screenshots are secondary; preserve the original failing assertion. */ }
  }
  // 将此路径的失败交给调用方处理，避免按成功状态继续推进
  throw error
}
// 无论受保护步骤成功或失败，均在此完成最终收尾
finally { await writeFile(resolve(out, 'browser-result.json'), JSON.stringify(result, null, 2)); await browser.close(); await new Promise(done => server.close(done)) }
// 通过 console.log 输出此处的诊断或检查结果
console.log(JSON.stringify({ result: result.result, checks: checks.length, realApiCalls: calls.length }))

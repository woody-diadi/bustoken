/** Exercise error mapping controls and recorded response tabs in the built SPA. */
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile, mkdir } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, extname, resolve, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 ../../docs/flowcharts/node_modules/playwright/index.mjs 的正式接口，避免在本模块复制其实现
import { chromium } from '../../docs/flowcharts/node_modules/playwright/index.mjs'

// Serve only a local production build; all API calls use synthetic in-memory fixtures.
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 resolve 准备 dist，供后续回归核对使用
const dist = resolve(root, 'dist')
// 经 resolve 准备 output，供后续回归核对使用
const output = resolve(root, '../var/error-mapping-browser')
// 通过 mkdir 完成 browser-error-mappings 此阶段的边界操作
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
    // 通过 response.writeHead 完成 browser-error-mappings 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' })
    // 通过 response.end 完成 browser-error-mappings 此阶段的边界操作
    response.end(await readFile(target))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { response.writeHead(404); response.end() }
})
// 通过 Promise 完成 browser-error-mappings 此阶段的边界操作
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
// 保存 origin 的阶段状态，供 browser-error-mappings 后续判断与输出使用
const origin = 'http://127.0.0.1:' + server.address().port
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : process.platform === 'win32' ? { channel: 'msedge' } : {}) })
// 固定 failures 的成员与顺序，使后续处理有明确输入范围
const failures = []

// 定义异步函数 session，接收 role, language = 'zh-CN'
async function session(role, language = 'zh-CN') {
  // Each browser context has its own account, rule set and recorded responses.
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7001, username: 'synthetic-' + role, role, enterprise_id: role === 'admin' ? null : 700, is_active: true }
  // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
  const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
  // 通过 context.addInitScript 完成 browser-error-mappings 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language)
  }, { user, token, language })
  // 固定 rules 的成员与顺序，使后续处理有明确输入范围
  let rules = []
  // 保存 nextId 的阶段状态，供 browser-error-mappings 后续判断与输出使用
  let nextId = 1
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围
  const calls = []
  // 固定 record 的成员与顺序，使后续处理有明确输入范围
  const record = { id: 'arrival-synthetic', enterprise_id: 700, request_id: null, trace_id: 'trace-synthetic', status: 'rejected', stage: 'upstream', http_status: 429 }
  // 为 snapshot 固定可复用的处理边界，调用时再执行函数体
  const snapshot = message => ({ body: JSON.stringify({ error: { message, code: 'quota', type: 'provider' }, trace_id: 'trace-synthetic' }), content_type: 'application/json', total_bytes: 100, truncated: false, complete: true })
  // 固定 response 的成员与顺序，使后续处理有明确输入范围
  const response = { client: snapshot('CLIENT MAPPED'), upstream: snapshot('UPSTREAM ORIGINAL'), mapped_rule_ids: [1] }
  // 通过 context.route 完成 browser-error-mappings 此阶段的边界操作
  await context.route('**/*', async route => {
    // Reject external hosts so browser checks cannot touch a real deployment or supplier.
    const request = route.request(), url = new URL(request.url())
    // 核对 url、origin 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.equal(url.origin, origin)
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 保存 path 的阶段状态，供 browser-error-mappings 后续判断与输出使用；经 request.method 准备 method，供后续回归核对使用
    const path = url.pathname, method = request.method()
    // 固定 data 的成员与顺序，使后续处理有明确输入范围
    let data = { items: [], total: 0, unread_count: 0 }
    // 根据 path、includes 区分处理路径，只推进当前适用的逻辑
    if (path.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
    // 根据 path、endsWith 区分处理路径，只推进当前适用的逻辑
    if (path.endsWith('/auth/profile')) data = user
    // 根据 path、endsWith 区分处理路径，只推进当前适用的逻辑
    if (path.endsWith('/user/language')) data = { language }
    // 根据 test、path 区分处理路径，只推进当前适用的逻辑
    if (/approval\/(templates|requests)$/.test(path)) data = []
    // 根据 path、endsWith 区分处理路径，只推进当前适用的逻辑
    if (path.endsWith('/approval/workflows/status')) data = {}
    // 根据 path、includes 区分处理路径，只推进当前适用的逻辑
    if (path.includes('/provider-error-mappings')) {
      // 经 calls.push 累积本轮成员，让后续处理使用完整列表
      calls.push({ method, path })
      // 核对 role 满足 browser-error-mappings 的回归契约，失败即停止验收
      assert.equal(role, 'enterprise_owner', 'Other roles must not even load configuration')
      // 保存 body 的阶段状态，供 browser-error-mappings 后续判断与输出使用
      const body = ['POST', 'PUT'].includes(method) ? request.postDataJSON() : null
      // 根据 body 区分处理路径，只推进当前适用的逻辑
      if (body) {
        // 核对 body、provider_id 满足 browser-error-mappings 的回归契约，失败即停止验收
        assert.equal(body.provider_id, 11)
        // 核对 body 满足 browser-error-mappings 的回归契约，失败即停止验收
        assert.ok(!('enterprise_id' in body) && !('code' in body) && !('type' in body))
      }
      // 根据 path、endsWith 区分处理路径，只推进当前适用的逻辑
      if (path.endsWith('/providers')) data = { items: [{ id: 11, name: 'Provider A' }, { id: 12, name: 'Provider B' }] }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path.endsWith('/preview')) {
        // 核对 method 满足 browser-error-mappings 的回归契约，失败即停止验收
        assert.equal(method, 'POST')
        // 同步 data 的阶段状态，使后续读取反映本次处理结果
        data = { matched: true, original_message: body.message, message: body.replacement }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else if (method === 'POST') {
        // 同步 data 的阶段状态，使后续读取反映本次处理结果
        data = { ...body, id: nextId++, enterprise_id: 700 }; rules.push(data)
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else if (method === 'PUT') {
        // 经 Number 准备 id，供后续回归核对使用
        const id = Number(path.split('/').at(-1)); data = { ...body, id, enterprise_id: 700 }
        // 同步 rules 的阶段状态，使后续读取反映本次处理结果
        rules = rules.map(rule => rule.id === id ? data : rule)
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else if (method === 'DELETE') {
        // 同步 rules 的阶段状态，使后续读取反映本次处理结果
        rules = rules.filter(rule => rule.id !== Number(path.split('/').at(-1))); data = { deleted: true }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else data = { items: rules, total: rules.length }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 核对 method 满足 browser-error-mappings 的回归契约，失败即停止验收
      assert.equal(method, 'GET', 'Unexpected mutation outside error mapping controls')
      // 根据 path 区分处理路径，只推进当前适用的逻辑
      if (path === '/api/v1/request-audit') data = { items: [record], total: 1 }
      // 根据 path、record、id 区分处理路径，只推进当前适用的逻辑
      if (path === '/api/v1/request-audit/' + record.id) data = {
        entry: record, timeline: [], content_events: [], review_calls: [], attempts: [], usage_facts: [],
        truncated: {}, gateway_request: null, response
      }
    }
    // 通过 route.fulfill 完成 browser-error-mappings 此阶段的边界操作
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
  })
  // 经 context.newPage 准备 page，供后续回归核对使用
  const page = await context.newPage()
  // 通过 page.on 完成 browser-error-mappings 此阶段的边界操作
  page.on('pageerror', error => failures.push(error.message))
  // 将 context、page、calls、response 交还调用方，结束本次处理路径
  return { context, page, calls, response }
}

// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // Labels come from each locale, while expected actions and permissions are independently fixed.
    const label = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'error_mapping.json'), 'utf8')).errorMapping
    // 经 session 准备 { context, page, calls, response }，供后续回归核对使用
    const { context, page, calls, response } = await session('enterprise_owner', language)
    // 通过 page.goto 完成 browser-error-mappings 此阶段的边界操作
    await page.goto(origin + '/provider-error-mappings')
    // 通过 page.getByRole('button', { name: label.create, exact: true }).click 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('button', { name: label.create, exact: true }).click()
    // 经 page.getByRole 准备 dialog，供后续回归核对使用
    const dialog = page.getByRole('dialog')
    // 通过 dialog.getByLabel(label.name, { exact: true }).fill 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByLabel(label.name, { exact: true }).fill('Synthetic quota rule')
    // 通过 dialog.getByLabel(label.pattern, { exact: true }).fill 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByLabel(label.pattern, { exact: true }).fill('余额不足')
    // 通过 dialog.getByLabel(label.replacement, { exact: true }).fill 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByLabel(label.replacement, { exact: true }).fill('Please contact the owner')
    // 通过 dialog.getByPlaceholder(label.sample, { exact: true }).fill 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByPlaceholder(label.sample, { exact: true }).fill('余额不足')
    // 通过 dialog.getByRole('button', { name: label.preview, exact: true }).click 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByRole('button', { name: label.preview, exact: true }).click()
    // 通过 page.locator('.error-mappings__result').getByText('Please contact the… 完成 browser-error-mappings 此阶段的边界操作
    await page.locator('.error-mappings__result').getByText('Please contact the owner', { exact: true }).waitFor()
    // 通过 dialog.getByRole('button', { name: label.save, exact: true }).click 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByRole('button', { name: label.save, exact: true }).click()
    // 通过 dialog.waitFor 完成 browser-error-mappings 此阶段的边界操作
    await dialog.waitFor({ state: 'hidden' })
    // 通过 page.getByRole('cell', { name: 'Synthetic quota rule', exact: true })… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('cell', { name: 'Synthetic quota rule', exact: true }).waitFor()
    // 通过 page.screenshot 完成 browser-error-mappings 此阶段的边界操作
    await page.screenshot({ path: resolve(output, 'configuration-' + language + '.png'), fullPage: true })
    // Editing mode keeps its provider fixed; disabled rules can be saved and later removed.
    await page.getByRole('button', { name: label.edit, exact: true }).click()
    // 通过 dialog.getByText(label.regex, { exact: true }).click 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByText(label.regex, { exact: true }).click()
    // 核对 dialog、getByRole、name、label、regex 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.equal(await dialog.getByRole('radio', { name: label.regex, exact: true }).isChecked(), true)
    // 通过 dialog.getByLabel(label.pattern, { exact: true }).fill 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByLabel(label.pattern, { exact: true }).fill('不足$')
    // 通过 dialog.locator('.el-switch__core').click 完成 browser-error-mappings 此阶段的边界操作
    await dialog.locator('.el-switch__core').click()
    // 通过 dialog.getByRole('button', { name: label.save, exact: true }).click 完成 browser-error-mappings 此阶段的边界操作
    await dialog.getByRole('button', { name: label.save, exact: true }).click()
    // 通过 dialog.waitFor 完成 browser-error-mappings 此阶段的边界操作
    await dialog.waitFor({ state: 'hidden' })
    // 通过 page.getByRole('cell', { name: label.off, exact: true }).waitFor 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('cell', { name: label.off, exact: true }).waitFor()
    // 通过 page.getByRole('button', { name: label.delete, exact: true }).click 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('button', { name: label.delete, exact: true }).click()
    // 通过 page.locator('.el-message-box').getByRole('button', { name: /^(确定|OK)… 完成 browser-error-mappings 此阶段的边界操作
    await page.locator('.el-message-box').getByRole('button', { name: /^(确定|OK)$/ }).click()
    // 通过 page.getByRole('cell', { name: 'Synthetic quota rule', exact: true })… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('cell', { name: 'Synthetic quota rule', exact: true }).waitFor({ state: 'hidden' })
    // 核对 calls、some、call、method、path 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.ok(calls.some(call => call.method === 'POST' && call.path.endsWith('/preview')))
    // 核对 calls、some、call、method 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.ok(calls.some(call => call.method === 'PUT') && calls.some(call => call.method === 'DELETE'))
    // The default tab must display what the client received, even if upstream text differs.
    await page.goto(origin + '/request-audit')
    // 通过 page.getByRole('cell', { name: 'arrival-synthetic', exact: true }).cl… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('cell', { name: 'arrival-synthetic', exact: true }).click()
    // 通过 page.getByRole('tab', { name: label.clientResponse, exact: true }).wa… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('tab', { name: label.clientResponse, exact: true }).waitFor()
    // 核对 page、locator、innerText 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.match(await page.locator('.response-detail__body').innerText(), /CLIENT MAPPED/)
    // 核对 page、locator、innerText 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.doesNotMatch(await page.locator('.response-detail__body').innerText(), /UPSTREAM ORIGINAL/)
    // 通过 page.screenshot 完成 browser-error-mappings 此阶段的边界操作
    await page.screenshot({ path: resolve(output, 'client-response-' + language + '.png'), fullPage: true })
    // 通过 page.getByRole('tab', { name: label.upstreamResponse, exact: true }).… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('tab', { name: label.upstreamResponse, exact: true }).click()
    // 核对 page、locator、innerText 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.match(await page.locator('.response-detail__body').innerText(), /UPSTREAM ORIGINAL/)
    // Successful requests have no saved bodies, and the page must explain this retention boundary.
    response.client = null; response.upstream = null; response.mapped_rule_ids = []
    // 通过 page.reload 完成 browser-error-mappings 此阶段的边界操作
    await page.reload()
    // 通过 page.getByRole('cell', { name: 'arrival-synthetic', exact: true }).cl… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('cell', { name: 'arrival-synthetic', exact: true }).click()
    // 通过 page.getByText(label.noSnapshot, { exact: true }).waitFor 完成 browser-error-mappings 此阶段的边界操作
    await page.getByText(label.noSnapshot, { exact: true }).waitFor()
    // 核对 page、locator、count 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.equal(await page.locator('.response-detail__body').count(), 0)
    // Stream records must explicitly say they contain only error events, with the client tab selected.
    response.client = { body: 'event: error\\ndata: CLIENT ERROR ONLY\\n\\n', scope: 'error_events', complete: true, truncated: false }
    // 同步 response.upstream 的阶段状态，使后续读取反映本次处理结果
    response.upstream = { ...response.client, body: 'event: error\\ndata: UPSTREAM ERROR ONLY\\n\\n' }
    // 通过 page.reload 完成 browser-error-mappings 此阶段的边界操作
    await page.reload()
    // 通过 page.getByRole('cell', { name: 'arrival-synthetic', exact: true }).cl… 完成 browser-error-mappings 此阶段的边界操作
    await page.getByRole('cell', { name: 'arrival-synthetic', exact: true }).click()
    // 通过 page.getByText(label.errorEventsOnly, { exact: true }).waitFor 完成 browser-error-mappings 此阶段的边界操作
    await page.getByText(label.errorEventsOnly, { exact: true }).waitFor()
    // 核对 page、locator、innerText 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.match(await page.locator('.response-detail__body').innerText(), /CLIENT ERROR ONLY/)
    // 核对 page、locator、innerText 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.doesNotMatch(await page.locator('.response-detail__body').innerText(), /UPSTREAM ERROR ONLY/)
    // 通过 context.close 完成 browser-error-mappings 此阶段的边界操作
    await context.close()
  }
  // Direct URL navigation must deny every other built-in role, including platform admin.
  for (const role of ['admin', 'finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee']) {
    // 经 session 准备 { context, page, calls }，供后续回归核对使用
    const { context, page, calls } = await session(role)
    // 通过 page.goto 完成 browser-error-mappings 此阶段的边界操作
    await page.goto(origin + '/provider-error-mappings')
    // 通过 page.waitForURL 完成 browser-error-mappings 此阶段的边界操作
    await page.waitForURL(url => url.pathname !== '/provider-error-mappings')
    // 核对 calls、length 满足 browser-error-mappings 的回归契约，失败即停止验收
    assert.equal(calls.length, 0)
    // 通过 context.close 完成 browser-error-mappings 此阶段的边界操作
    await context.close()
  }
  // 核对 failures 满足 browser-error-mappings 的回归契约，失败即停止验收
  assert.deepEqual(failures, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Error mapping browser checks passed: bilingual CRUD/preview, client-first response tabs, and six denied roles.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // Closing contexts releases the synthetic HTTP server and browser even after a failed assertion.
  await browser.close()
  // 通过 Promise 完成 browser-error-mappings 此阶段的边界操作
  await new Promise(resolve => server.close(resolve))
}

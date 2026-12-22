/** Verify account-drawer capacity configuration and results in the built SPA with synthetic APIs. */
// The real browser may access only this local static server; no supplier or business endpoint is contacted.
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile, mkdir } from 'node:fs/promises'
// 复用 node:module 的正式接口，避免在本模块复制其实现
import { createRequire } from 'node:module'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, extname, resolve, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'

// Reuse the project's locked browser dependency and installed Edge on Windows.
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 createRequire 准备 require，供后续回归核对使用
const require = createRequire(import.meta.url)
// 经 require 准备 { chromium }，供后续回归核对使用
const { chromium } = require(require.resolve('playwright', { paths: [process.env.BROWSER_NODE_MODULES || resolve(root, '../docs/flowcharts'), root] }))
// 经 resolve 准备 dist，供后续回归核对使用；经 resolve 准备 output，供后续回归核对使用
const dist = resolve(root, 'dist'), output = resolve(root, '../var/subscription-capacity-browser')
// 通过 mkdir 完成 browser-subscription-capacity 此阶段的边界操作
await mkdir(output, { recursive: true })
// 固定 types 的成员与顺序，使后续处理有明确输入范围
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png' }
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (request, response) => {
  // Static fallback serves SPA routes while keeping resolved paths inside the built artifact directory.
  try {
    // 经 resolve 准备 target，供后续回归核对使用
    let target = resolve(dist, '.' + new URL(request.url, 'http://localhost').pathname)
    // 根据 target、startsWith、dist、sep、extname 区分处理路径，只推进当前适用的逻辑
    if (!target.startsWith(dist + sep) || !extname(target)) target = resolve(dist, 'index.html')
    // 通过 response.writeHead 完成 browser-subscription-capacity 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' })
    // 通过 response.end 完成 browser-subscription-capacity 此阶段的边界操作
    response.end(await readFile(target))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { response.writeHead(404); response.end() }
})
// 通过 Promise 完成 browser-subscription-capacity 此阶段的边界操作
await new Promise(ready => server.listen(0, '127.0.0.1', ready))
// 保存 origin 的阶段状态，供 browser-subscription-capacity 后续判断与输出使用
const origin = 'http://127.0.0.1:' + server.address().port
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : process.platform === 'win32' ? { channel: 'msedge' } : {}) })
// 固定 errors 的成员与顺序，使后续处理有明确输入范围
const errors = []
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // Independent synthetic identities and settings prevent language runs from sharing browser state.
    const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
    // 固定 user 的成员与顺序，使后续处理有明确输入范围
    const user = { id: 7001, username: 'capacity-owner', role: 'enterprise_owner', enterprise_id: 700, is_active: true }
    // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
    const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role: user.role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
    // 通过 context.addInitScript 完成 browser-subscription-capacity 此阶段的边界操作
    await context.addInitScript(({ user, token, language }) => {
      // 通过 localStorage.setItem 同步浏览器持久化状态
      localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language)
    }, { user, token, language })
    // 保存 messages 的阶段状态，供 browser-subscription-capacity 后续判断与输出使用
    const messages = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'runtime.json'), 'utf8')).supply
    // 保存 common 的阶段状态，供 browser-subscription-capacity 后续判断与输出使用
    const common = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'common.json'), 'utf8')).common
    // The historical sample deliberately includes an unobserved band and an unsettled final band.
    const windows = [{ window_type: 'balance', native_resource_code: 'credits:package', unit: 'credits', limit_value: '1000', remaining_value: '0', status: 'exhausted', quality: 'exact' }]
    // 固定 account 的成员与顺序，使后续处理有明确输入范围
    const account = { id: 42, enterprise_id: 700, scope: 'enterprise', scope_key: 'enterprise:700', provider_id: 41,
      account_label: 'Subscription A', availability_mode: 'quota_windows', manual_status: 'enabled', governance_mode: 'payg',
      version: 4, subscription_product_id: 8, quota_source_id: 9, quota_windows: windows }
    // 固定 capacity 的成员与顺序，使后续处理有明确输入范围
    const capacity = { config: { enabled: false }, cycles: [{ id: 1, window_type: 'balance', native_resource_code: 'credits:package', unit: 'credits',
      baseline_observed_at: '2026-10-01T00:00:00Z', baseline_remaining: '1000', total_native: '1000', highest_band: 100, status: 'completed',
      estimates: [
        { threshold_percent: 25, status: 'ready', consumed_fraction: '0.32', sample_native: '320', sample_quota_eq: '40', estimated_total_quota_eq: '125', observed_at: '2026-10-05T00:00:00Z' },
        { threshold_percent: 75, status: 'ready', consumed_fraction: '0.80', sample_native: '800', sample_quota_eq: '90', estimated_total_quota_eq: '112.5', observed_at: '2026-10-12T00:00:00Z' },
        { threshold_percent: 100, status: 'pending', consumed_fraction: '1', observed_at: '2026-10-16T00:00:00Z' }
      ] }] }
    // 固定 writes 的成员与顺序，使后续处理有明确输入范围
    const writes = []
    // 通过 context.route 完成 browser-subscription-capacity 此阶段的边界操作
    await context.route('**/*', async route => {
      // Capture writes with tenant/version assertions; unexpected mutation endpoints fail the browser test.
      const request = route.request(), url = new URL(request.url()), method = request.method()
      // 核对 url、origin 满足 browser-subscription-capacity 的回归契约，失败即停止验收
      assert.equal(url.origin, origin)
      // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
      if (!url.pathname.startsWith('/api/')) return route.continue()
      // 经 url.pathname.replace 准备 path，供后续回归核对使用
      const path = url.pathname.replace('/api/v1', '')
      // 固定 data 的成员与顺序，使后续处理有明确输入范围
      let data = { items: [], total: 0, page: 1, per_page: 20 }
      // 根据 path 区分处理路径，只推进当前适用的逻辑
      if (path === '/auth/profile') data = user
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/auth/unread-count') data = { count: 0 }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path.endsWith('/approval/workflows/status')) data = {}
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/providers') data.items = [{ id: 41, enterprise_id: 700, name: 'Provider A', status: 'active' }]
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/provider-accounts') { data.items = [account]; data.total = 1 }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/provider-quota-sources') data.items = [{ id: 9, name: 'Package balance' }]
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/provider-accounts/42/quota-detail') data = { account, capacity, windows, policies: [], observations: [], quota_source: { id: 9, name: 'Package balance', enabled: true } }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/provider-accounts/42/capacity-estimation' && method === 'PUT') {
        // 经 request.postDataJSON 准备 body，供后续回归核对使用
        const body = request.postDataJSON()
        // 核对 url、searchParams、get 满足 browser-subscription-capacity 的回归契约，失败即停止验收
        assert.equal(url.searchParams.get('enterprise_id'), '700'); assert.equal(body.version, 4)
        // 核对 body 满足 browser-subscription-capacity 的回归契约，失败即停止验收
        assert.deepEqual(body, { enabled: true, version: 4, window_type: 'balance', native_resource_code: 'credits:package' })
        // 经 writes.push 累积本轮成员，让后续处理使用完整列表
        writes.push(body); account.version += 1; capacity.config = body; data = { account, capacity }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else assert.equal(method, 'GET', 'Unexpected mutation: ' + path)
      // 通过 route.fulfill 完成 browser-subscription-capacity 此阶段的边界操作
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
    })
    // 经 context.newPage 准备 page，供后续回归核对使用
    const page = await context.newPage()
    // 通过 page.on 完成 browser-subscription-capacity 此阶段的边界操作
    page.on('pageerror', error => errors.push(error.message))
    // 通过 page.goto 完成 browser-subscription-capacity 此阶段的边界操作
    await page.goto(origin + '/supply')
    // Account quota, configuration and history must be reachable without visiting a separate route.
    await page.getByRole('button', { name: messages.query.viewQuota, exact: true }).click()
    // 经 page.locator 准备 panel，供后续回归核对使用
    const panel = page.locator('.capacity-panel')
    // 通过 panel.getByRole('heading', { name: messages.capacity.title, exact: tr… 完成 browser-subscription-capacity 此阶段的…
    await panel.getByRole('heading', { name: messages.capacity.title, exact: true }).waitFor()
    // Element Plus exposes the switch input for accessibility; its visible root owns pointer interaction.
    await panel.locator('.el-switch').click()
    // 通过 panel.locator('.el-select').click 完成 browser-subscription-capacity 此阶段的边界操作
    await panel.locator('.el-select').click()
    // 通过 page.getByRole('option').filter({ hasText: 'credits:package' }).click 完成 browser-subscription-capacity 此阶段的边…
    await page.getByRole('option').filter({ hasText: 'credits:package' }).click()
    // 经 page.waitForResponse 准备 saved，供后续回归核对使用
    const saved = page.waitForResponse(response => response.url().endsWith('/capacity-estimation?enterprise_id=700'))
    // 通过 panel.getByRole('button', { name: common.save, exact: true }).click 完成 browser-subscription-capacity 此阶段的边界操作
    await panel.getByRole('button', { name: common.save, exact: true }).click()
    // 在 browser-subscription-capacity 此阶段完成表达式求值，保留其声明的副作用
    await saved
    // 核对 writes、length 满足 browser-subscription-capacity 的回归契约，失败即停止验收
    assert.equal(writes.length, 1)
    // 核对 URL、page、url、pathname 满足 browser-subscription-capacity 的回归契约，失败即停止验收
    assert.equal(new URL(page.url()).pathname, '/supply')
    // 核对 panel、locator、count 满足 browser-subscription-capacity 的回归契约，失败即停止验收
    assert.equal(await panel.locator('.capacity-panel__bands article').count(), 4)
    // 通过 panel.getByText(messages.capacity.resultStatus.pending, { exact: true… 完成 browser-subscription-capacity 此阶段的…
    await panel.getByText(messages.capacity.resultStatus.pending, { exact: true }).waitFor()
    // 通过 panel.getByText(messages.capacity.skipped, { exact: true }).waitFor 完成 browser-subscription-capacity 此阶段的边界操作
    await panel.getByText(messages.capacity.skipped, { exact: true }).waitFor()
    // 通过 panel.screenshot 完成 browser-subscription-capacity 此阶段的边界操作
    await panel.screenshot({ path: resolve(output, 'capacity-' + language + '.png') })
    // Mobile validation checks the actual drawer rather than a standalone approximation of the panel.
    await page.setViewportSize({ width: 390, height: 844 })
    // 通过 panel.scrollIntoViewIfNeeded 完成 browser-subscription-capacity 此阶段的边界操作
    await panel.scrollIntoViewIfNeeded()
    // 通过 page.screenshot 完成 browser-subscription-capacity 此阶段的边界操作
    await page.screenshot({ path: resolve(output, 'mobile-' + language + '.png'), fullPage: true })
    // 经 panel.evaluate 准备 geometry，供后续回归核对使用
    const geometry = await panel.evaluate(node => ({ right: node.getBoundingClientRect().right, width: innerWidth, scroll: document.documentElement.scrollWidth }))
    // 核对 geometry、right、width、scroll 满足 browser-subscription-capacity 的回归契约，失败即停止验收
    assert.ok(geometry.right <= geometry.width + 1 && geometry.scroll <= geometry.width + 1)
    // 通过 context.close 完成 browser-subscription-capacity 此阶段的边界操作
    await context.close()
  }
  // 核对 errors 满足 browser-subscription-capacity 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Capacity browser checks passed: bilingual existing drawer, observed resource selection, versioned save, four-band history and mobile layout.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // Both the browser and the local server are released on success or any failed UI assertion.
  await browser.close(); await new Promise(done => server.close(done))
}

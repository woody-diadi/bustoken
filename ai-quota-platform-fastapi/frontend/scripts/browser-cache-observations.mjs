/** Cache evidence rendering against the built SPA; all API traffic is synthetic and local. */
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile, mkdir } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { resolve, extname, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { pathToFileURL } from 'node:url'
// 复用 ../src/utils/cacheObservation.js 的正式接口，避免在本模块复制其实现
import { cacheRatio, cacheObservationLabel } from '../src/utils/cacheObservation.js'
// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ? pathToFileURL(process.env.PLAYWRIGHT_MODULE).href : '../../docs/flowcharts/node_modules/playwright/index.mjs')
// Explicit zero is valid; missing, malformed and zero-denominator ratios are not zero.
const translate = key => key
// 逐项处理 undefined、NaN、Infinity，限定本轮处理的输入范围
for (const value of [null, undefined, '', '0', NaN, Infinity, -0.1, 1.1]) assert.equal(cacheRatio(value), null)
// 核对 cacheRatio 满足 browser-cache-observations 的回归契约，失败即停止验收
assert.equal(cacheRatio(0), '0.0%')
// 核对 cacheRatio 满足 browser-cache-observations 的回归契约，失败即停止验收
assert.equal(cacheRatio(0.75), '75.0%')
// 核对 cacheObservationLabel、status、read_ratio、translate 满足 browser-cache-observations 的回归契约，失败即停止验收
assert.equal(cacheObservationLabel({ status: 'unknown', read_ratio: 0 }, translate), 'usageExplorer.cache.unknown')
// 核对 cacheObservationLabel、status、read_ratio、translate 满足 browser-cache-observations 的回归契约，失败即停止验收
assert.equal(cacheObservationLabel({ status: 'known', read_ratio: null }, translate), 'usageExplorer.cache.noRatio')
// 经 resolve 准备 dist，供后续回归核对使用；保存 output 的阶段状态，供 browser-cache-observations 后续判断与输出使用
const dist = resolve(process.env.FRONTEND_DIST || 'dist'), output = process.env.CACHE_SCREENSHOT_DIR || '/tmp/bustoken-cache-browser'
// 通过 mkdir 完成 browser-cache-observations 此阶段的边界操作
await mkdir(output, { recursive: true })
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (req, res) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 保存 path 的阶段状态，供 browser-cache-observations 后续判断与输出使用
    const path = new URL(req.url, 'http://localhost').pathname
    // 保存 file 的阶段状态，供 browser-cache-observations 后续判断与输出使用
    const file = extname(path) ? resolve(dist, '.' + path) : resolve(dist, 'index.html')
    // 核对 file、startsWith、dist、sep 满足 browser-cache-observations 的回归契约，失败即停止验收
    assert.ok(file.startsWith(dist + sep))
    // 通过 res.setHeader 完成 browser-cache-observations 此阶段的边界操作
    res.setHeader('Content-Type', ({ '.js': 'application/javascript', '.css': 'text/css', '.html': 'text/html' })[extname(file)] || 'application/octet-stream')
    // 通过 res.end 完成 browser-cache-observations 此阶段的边界操作
    res.end(await readFile(file))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { res.writeHead(404).end() }
})
// 通过 Promise 完成 browser-cache-observations 此阶段的边界操作
await new Promise(done => server.listen(0, '127.0.0.1', done))
// 保存 origin 的阶段状态，供 browser-cache-observations 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) })
// 为 known 固定可复用的处理边界，调用时再执行函数体
const known = (read, input) => ({ status: 'known', reason: 'reported', cache_read_tokens: read, total_input_tokens: input, read_ratio: input ? read / input : null })
// 固定 unknown 的成员与顺序，使后续处理有明确输入范围
const unknown = { status: 'unknown', reason: 'missing_cache_field', cache_read_tokens: null, total_input_tokens: null, read_ratio: null }
// 固定 observations 的成员与顺序，使后续处理有明确输入范围
const observations = [known(75, 100), known(0, 100), unknown, known(0, 0)]
// 固定 errors 的成员与顺序，使后续处理有明确输入范围
const errors = []
// 定义异步函数 waitUntil，接收 check
async function waitUntil(check) { const deadline = Date.now() + 5000; while (!check()) { assert.ok(Date.now() < deadline, 'Expected deferred API request did not arrive'); await new Promise(resolve => setTimeout(resolve, 10)) } }
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 保存 labels 的阶段状态，供 browser-cache-observations 后续判断与输出使用
    const labels = JSON.parse(await readFile(`src/locales/${language}/runtime.json`, 'utf8')).usageExplorer
    // 保存 windowLabels 的阶段状态，供 browser-cache-observations 后续判断与输出使用
    const windowLabels = JSON.parse(await readFile(`src/locales/${language}/cacheAnalytics.json`, 'utf8')).cacheAnalytics
    // 逐项处理 ，限定本轮处理的输入范围
    for (const role of ['enterprise_owner', 'employee']) {
      // 经 browser.newContext 准备 context，供后续回归核对使用
      const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
      // 固定 user 的成员与顺序，使后续处理有明确输入范围
      const user = { id: 7001, username: 'fixture-' + role, role, enterprise_id: 700, is_active: true }
      // 经 ['fixture', Buffer.from(JSON.stringify({ user_id: 7001… 准备 token，供后续回归核对使用
      const token = ['fixture', Buffer.from(JSON.stringify({ user_id: 7001, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
      // 通过 context.addInitScript 完成 browser-cache-observations 此阶段的边界操作
      await context.addInitScript(({ user, token, language }) => { localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language) }, { user, token, language })
      // 经 observations.map 准备 rows，供后续回归核对使用
      const rows = observations.map((cache_observation, index) => ({ id: index + 1, request_id: `cache-fixture-${index}`, accounted_at: '2026-10-19T10:00:00Z', requested_model_raw: `fixture-model-${index}`, usage_quality: 'exact', accounting_kind: 'usage', quota_eq_amount: '0', cache_observation }))
      // 固定 cacheQueries 的成员与顺序，使后续处理有明确输入范围
      const cacheQueries = []
      // 保存 delayDetail 的阶段状态，供 browser-cache-observations 后续判断与输出使用；保存 releaseDetail 的阶段状态，供 browser-cache-observatio…
      let delayDetail = false, releaseDetail = null, delayUsage = false, releaseUsage = null
      // 通过 context.route 完成 browser-cache-observations 此阶段的边界操作
      await context.route('**/*', async route => {
        // 经 route.request 准备 req，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
        const req = route.request(), url = new URL(req.url())
        // 核对 url、origin 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(url.origin, origin, 'Never call a live provider or deployment')
        // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
        if (!url.pathname.startsWith('/api/')) return route.continue()
        // 核对 req、method 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(req.method(), 'GET')
        // 经 url.pathname.replace 准备 path，供后续回归核对使用
        const path = url.pathname.replace(/^\/api\/v1/, '')
        // 固定 data 的成员与顺序，使后续处理有明确输入范围
        let data = { items: [], total: 0, unread_count: 0 }
        // 根据 path、includes 区分处理路径，只推进当前适用的逻辑
        if (path.includes('/branding/')) data = { display_name: 'Cache fixture', primary_color: '#2457D6' }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/auth/profile')) data = user
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/user/language')) data = { language }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (/approval\/(templates|requests)$/.test(path)) data = []
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/approval/workflows/status')) data = {}
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/business-time')) data = { timezone: 'UTC', periods: { today: { start_at: '2026-10-19T00:00:00Z', end_at: '2026-10-20T00:00:00Z' } } }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/usage')) { const filter = url.searchParams.get('request_id'); data = { items: filter === 'slow-list' ? [rows[0]] : filter === 'fast-list' ? [rows[1]] : rows, total: 4 }; if (delayUsage && filter === 'slow-list') await new Promise(resolve => { releaseUsage = resolve }) }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path === '/analytics/cache') {
          // 核对 role 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.notEqual(role, 'employee', 'No restricted cache aggregate request')
          // 经 Object.fromEntries 准备 params，供后续回归核对使用
          const params = Object.fromEntries(url.searchParams)
          // 经 cacheQueries.push 累积本轮成员，让后续处理使用完整列表
          cacheQueries.push(params)
          // 核对 params、enterprise_id 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.equal(params.enterprise_id, '700')
          // 核对 params、start_at、end_at 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.ok(params.start_at && params.end_at)
          // 核对 params、page 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.equal(params.page, undefined, 'Aggregates are never page samples')
          // 保存 read 的阶段状态，供 browser-cache-observations 后续判断与输出使用
          const read = params.remote_model_id ? 0 : 750
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = { basis: 'attempt', window: { start_at: params.start_at, end_at: params.end_at, field: 'prepared_at' }, attempts: 26, known_attempts: 18, unknown_attempts: 8, coverage_ratio: 18 / 26, cache_read_tokens: read, total_input_tokens: 1000, read_ratio: read / 1000, routing_reasons: [{ reason: 'affinity_retained', count: 20 }, { reason: 'retry_failover', count: 6 }], request_summary: { basis: 'logical_request_final_attempt', requests: 9, known_requests: 6, unknown_requests: 3, hit_requests: 4, coverage_ratio: 6 / 9, hit_ratio: 4 / 6 } }
        }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.includes('/gateway-requests/')) {
          // 经 Number 准备 index，供后续回归核对使用；保存 row 的阶段状态，供 browser-cache-observations 后续判断与输出使用
          const index = Number(path.split('-').at(-1)), row = rows[index]
          // 保存 summary 的阶段状态，供 browser-cache-observations 后续判断与输出使用
          const summary = index === 2
            ? { basis: 'attempt', attempts: 1, known_attempts: 0, unknown_attempts: 1, coverage_ratio: 0, cache_read_tokens: 0, total_input_tokens: 0, read_ratio: null }
            : { basis: 'attempt', attempts: 2, known_attempts: 1, unknown_attempts: 1, coverage_ratio: 0.5, cache_read_tokens: row.cache_observation.cache_read_tokens, total_input_tokens: row.cache_observation.total_input_tokens, read_ratio: row.cache_observation.read_ratio }
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = { request: row, attempts: (index === 2 ? [unknown] : [row.cache_observation, unknown]).map((observation, i) => ({ id: i + 1, attempt_no: i + 1, status: 'succeeded', cache_observation: role === 'employee' ? null : observation })), usage_facts: [row], cache_summary: role === 'employee' ? null : summary, routing_diagnostics: role === 'employee' ? null : index === 2 ? [{ attempt_no: 1, reason: 'unknown' }] : [{ attempt_no: 1, reason: 'affinity_retained', session_hmac: `fixture-hmac-${index}`, prefix_hmac: `prefix-${index}`, account_group_hmac: `account-${index}`, selection_ms: 2, ttft_ms: null }, { attempt_no: 2, reason: 'retry_failover' }] }
        }
        // 根据 delayDetail、path、includes 区分处理路径，只推进当前适用的逻辑
        if (delayDetail && path.includes('/gateway-requests/cache-fixture-0')) await new Promise(resolve => { releaseDetail = resolve })
        // 通过 route.fulfill 完成 browser-cache-observations 此阶段的边界操作
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
      })
      // 经 context.newPage 准备 page，供后续回归核对使用
      const page = await context.newPage()
      // 通过 page.on 完成 browser-cache-observations 此阶段的边界操作
      page.on('pageerror', error => errors.push(error.message))
      // 通过 page.goto 完成 browser-cache-observations 此阶段的边界操作
      await page.goto(origin + '/usage')
      // 通过 page.getByText('fixture-model-0', { exact: true }).waitFor 完成 browser-cache-observations 此阶段的边界操作
      await page.getByText('fixture-model-0', { exact: true }).waitFor()
      // 根据 role 区分处理路径，只推进当前适用的逻辑
      if (role === 'enterprise_owner') {
        // A cancelled detail request cannot overwrite the next record's diagnostics.
        delayDetail = true
        // 通过 page.getByText('fixture-model-0', { exact: true }).click 完成 browser-cache-observations 此阶段的边界操作
        await page.getByText('fixture-model-0', { exact: true }).click()
        // 通过 waitUntil 完成 browser-cache-observations 此阶段的边界操作
        await waitUntil(() => releaseDetail)
        // 通过 page.keyboard.press 完成 browser-cache-observations 此阶段的边界操作
        await page.keyboard.press('Escape')
        // 通过 page.locator('.el-drawer').waitFor 完成 browser-cache-observations 此阶段的边界操作
        await page.locator('.el-drawer').waitFor({ state: 'hidden' })
        // 通过 page.getByText('fixture-model-1', { exact: true }).click 完成 browser-cache-observations 此阶段的边界操作
        await page.getByText('fixture-model-1', { exact: true }).click()
        // 经 page.locator 准备 drawer，供后续回归核对使用
        const drawer = page.locator('.el-drawer')
        // 通过 drawer.getByRole('tab', { name: labels.tabs.request, exact: true }).c… 完成 browser-cache-observations 此阶段…
        await drawer.getByRole('tab', { name: labels.tabs.request, exact: true }).click()
        // 经 drawer.getByTestId 准备 summary，供后续回归核对使用
        const summary = drawer.getByTestId('cache-request-summary')
        // 通过 summary.waitFor 完成 browser-cache-observations 此阶段的边界操作
        await summary.waitFor()
        // 通过 summary.locator('summary').click 完成 browser-cache-observations 此阶段的边界操作
        await summary.locator('summary').click()
        // 通过 summary.getByText('fixture-hmac-1', { exact: true }).waitFor 完成 browser-cache-observations 此阶段的边界操作
        await summary.getByText('fixture-hmac-1', { exact: true }).waitFor()
        // 经 page.waitForResponse 准备 oldResponse，供后续回归核对使用
        const oldResponse = page.waitForResponse(response => response.url().includes('/gateway-requests/cache-fixture-0'))
        // 通过 releaseDetail 完成 browser-cache-observations 此阶段的边界操作
        releaseDetail(); await oldResponse; delayDetail = false
        // 通过 page.waitForTimeout 完成 browser-cache-observations 此阶段的边界操作
        await page.waitForTimeout(100)
        // 核对 summary、getByText、exact、count 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await summary.getByText('fixture-hmac-0', { exact: true }).count(), 0)
        // 核对 summary、getByText、exact、count 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await summary.getByText('fixture-hmac-1', { exact: true }).count(), 1)
        // 核对 summary、locator、count 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await summary.locator('input').count(), 0, 'HMAC correlation evidence is read-only')
        // 通过 page.keyboard.press 完成 browser-cache-observations 此阶段的边界操作
        await page.keyboard.press('Escape'); await drawer.waitFor({ state: 'hidden' })
        // A superseded usage search cannot replace the latest matching rows.
        delayUsage = true
        // 经 page.getByPlaceholder 准备 requestFilter，供后续回归核对使用
        const requestFilter = page.getByPlaceholder(labels.requestId, { exact: true })
        // 通过 requestFilter.fill 完成 browser-cache-observations 此阶段的边界操作
        await requestFilter.fill('slow-list'); await requestFilter.press('Enter')
        // 通过 waitUntil 完成 browser-cache-observations 此阶段的边界操作
        await waitUntil(() => releaseUsage)
        // 通过 requestFilter.fill 完成 browser-cache-observations 此阶段的边界操作
        await requestFilter.fill('fast-list'); await requestFilter.press('Enter')
        // 通过 page.getByText('fixture-model-1', { exact: true }).waitFor 完成 browser-cache-observations 此阶段的边界操作
        await page.getByText('fixture-model-1', { exact: true }).waitFor()
        // 经 page.waitForResponse 准备 oldList，供后续回归核对使用
        const oldList = page.waitForResponse(response => response.url().includes('request_id=slow-list'))
        // 通过 releaseUsage 完成 browser-cache-observations 此阶段的边界操作
        releaseUsage(); await oldList; delayUsage = false
        // 通过 page.waitForTimeout 完成 browser-cache-observations 此阶段的边界操作
        await page.waitForTimeout(100)
        // 核对 page、getByText、exact、count 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await page.getByText('fixture-model-0', { exact: true }).count(), 0)
        // 通过 requestFilter.fill 完成 browser-cache-observations 此阶段的边界操作
        await requestFilter.fill(''); await requestFilter.press('Enter')
        // 通过 page.getByText('fixture-model-0', { exact: true }).waitFor 完成 browser-cache-observations 此阶段的边界操作
        await page.getByText('fixture-model-0', { exact: true }).waitFor()
      }

      // 按 index、rows、length 的循环边界推进，逐轮完成本阶段处理
      for (let index = 0; index < rows.length; index++) {
        // 通过 page.getByText(`fixture-model-${index}`, { exact: true }).click 完成 browser-cache-observations 此阶段的边界操作
        await page.getByText(`fixture-model-${index}`, { exact: true }).click()
        // 经 page.locator 准备 drawer，供后续回归核对使用
        const drawer = page.locator('.el-drawer')
        // 经 drawer.locator 准备 observation，供后续回归核对使用
        const observation = drawer.locator('[data-testid="cache-observation"]:visible')
        // 通过 observation.waitFor 完成 browser-cache-observations 此阶段的边界操作
        await observation.waitFor()
        // 核对 observation、locator、innerText 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await observation.locator('[data-testid="cache-read-ratio"]').innerText(), ['75.0%', '0.0%', labels.cache.unknown, labels.cache.noRatio][index])
        // 根据 index 区分处理路径，只推进当前适用的逻辑
        if (index === 2) assert.ok((await observation.innerText()).includes(labels.cache.reasons.missing_cache_field))
        // 通过 drawer.getByRole('tab', { name: labels.tabs.request, exact: true }).c… 完成 browser-cache-observations 此阶段…
        await drawer.getByRole('tab', { name: labels.tabs.request, exact: true }).click()
        // 经 drawer.locator 准备 summary，供后续回归核对使用
        const summary = drawer.locator('[data-testid="cache-request-summary"]:visible')
        // 根据 role 区分处理路径，只推进当前适用的逻辑
        if (role === 'employee') assert.equal(await summary.count(), 0)
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else {
          // 通过 summary.waitFor 完成 browser-cache-observations 此阶段的边界操作
          await summary.waitFor()
          // 核对 summary、locator、innerText 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.equal(await summary.locator('[data-testid="cache-coverage"]').innerText(), index === 2 ? '0.0%' : '50.0%')
          // 核对 summary、innerText、includes、labels、cache 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.ok((await summary.innerText()).includes(labels.cache.attemptScope))
          // 核对 summary、innerText、includes、index、labels 满足 browser-cache-observations 的回归契约，失败即停止验收
          assert.ok((await summary.innerText()).includes((index === 2 ? labels.cache.routing.unknown : labels.cache.routing.retry_failover)))
          // 根据 index 区分处理路径，只推进当前适用的逻辑
          if (index === 2) assert.ok((await summary.innerText()).includes(labels.cache.unknown))
          // 根据 index 区分处理路径，只推进当前适用的逻辑
          if (index === 0 || index === 2) await page.screenshot({ path: resolve(output, `${language}-${index === 0 ? 'mixed' : 'unknown'}.png`), fullPage: true })
        }
        // 通过 drawer.getByRole('tab', { name: labels.tabs.attempts, exact: true }).… 完成 browser-cache-observations 此阶段…
        await drawer.getByRole('tab', { name: labels.tabs.attempts, exact: true }).click()
        // 通过 drawer.locator('.el-tab-pane:visible .el-table__expand-icon').first()… 完成 browser-cache-observations 此阶段…
        await drawer.locator('.el-tab-pane:visible .el-table__expand-icon').first().click()
        // 经 drawer.locator 准备 attemptObservation，供后续回归核对使用
        const attemptObservation = drawer.locator('.el-tab-pane:visible [data-testid="cache-observation"]')
        // 根据 role 区分处理路径，只推进当前适用的逻辑
        if (role === 'employee') assert.equal(await attemptObservation.count(), 0)
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else { await attemptObservation.waitFor(); assert.ok((await attemptObservation.innerText()).includes(labels.cache.attemptBasis)) }
        // 通过 page.keyboard.press 完成 browser-cache-observations 此阶段的边界操作
        await page.keyboard.press('Escape')
        // 通过 drawer.waitFor 完成 browser-cache-observations 此阶段的边界操作
        await drawer.waitFor({ state: 'hidden' })
      }
      // 核对 cacheQueries、length 满足 browser-cache-observations 的回归契约，失败即停止验收
      assert.equal(cacheQueries.length, 0, 'Window diagnostics are opt-in')
      // 根据 role 区分处理路径，只推进当前适用的逻辑
      if (role === 'employee') assert.equal(await page.getByText(windowLabels.title, { exact: true }).count(), 0)
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else {
        // 通过 page.getByText(windowLabels.title, { exact: true }).click 完成 browser-cache-observations 此阶段的边界操作
        await page.getByText(windowLabels.title, { exact: true }).click()
        // 经 page.locator 准备 panel，供后续回归核对使用
        const panel = page.locator('[data-testid="cache-analytics"]')
        // 通过 panel.waitFor 完成 browser-cache-observations 此阶段的边界操作
        await panel.waitFor()
        // 核对 cacheQueries、length 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(cacheQueries.length, 0, 'Opening does not issue an unreviewed query')
        // 通过 panel.getByRole('button', { name: windowLabels.query, exact: true }).… 完成 browser-cache-observations 此阶段…
        await panel.getByRole('button', { name: windowLabels.query, exact: true }).click()
        // 通过 panel.locator('[data-testid="window-cache-ratio"]').waitFor 完成 browser-cache-observations 此阶段的边界操作
        await panel.locator('[data-testid="window-cache-ratio"]').waitFor()
        // 核对 panel、locator、innerText 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await panel.locator('[data-testid="window-cache-ratio"]').innerText(), '75.0%')
        // 核对 panel、locator、innerText 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await panel.locator('[data-testid="window-request-hit"]').innerText(), '66.7%')
        // 核对 panel、innerText、includes 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.ok((await panel.innerText()).includes('18 / 8 / 26'), 'Whole-window total exceeds the four visible records')
        // 通过 page.screenshot 完成 browser-cache-observations 此阶段的边界操作
        await page.screenshot({ path: resolve(output, `${language}-window.png`), fullPage: true })
        // 通过 panel.getByPlaceholder(windowLabels.model).fill 完成 browser-cache-observations 此阶段的边界操作
        await panel.getByPlaceholder(windowLabels.model).fill('other-model')
        // 核对 panel、locator、count 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await panel.locator('[data-testid="window-cache-ratio"]').count(), 0, 'Changing filters clears stale evidence')
        // 通过 page.getByPlaceholder(labels.requestId, { exact: true }).fill 完成 browser-cache-observations 此阶段的边界操作
        await page.getByPlaceholder(labels.requestId, { exact: true }).fill('filtered-request')
        // 通过 panel.getByRole('button', { name: windowLabels.query, exact: true }).… 完成 browser-cache-observations 此阶段…
        await panel.getByRole('button', { name: windowLabels.query, exact: true }).click()
        // 通过 panel.locator('[data-testid="window-cache-ratio"]').waitFor 完成 browser-cache-observations 此阶段的边界操作
        await panel.locator('[data-testid="window-cache-ratio"]').waitFor()
        // 核对 panel、locator、innerText 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(await panel.locator('[data-testid="window-cache-ratio"]').innerText(), '0.0%')
        // 核对 cacheQueries、at、remote_model_id 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(cacheQueries.at(-1).remote_model_id, 'other-model')
        // 核对 cacheQueries、at、request_id 满足 browser-cache-observations 的回归契约，失败即停止验收
        assert.equal(cacheQueries.at(-1).request_id, 'filtered-request')
      }
      // 通过 context.close 完成 browser-cache-observations 此阶段的边界操作
      await context.close()
    }
  }
  // 核对 errors 满足 browser-cache-observations 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log(`Cache observations: zh/en, owner/employee, known/zero/unknown/zero-input, whole-window attempt/logical request ratios, scoped filters, stale detail/list responses, read-only HMACs and screenshots passed (${output})`)
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(done => server.close(done)) }

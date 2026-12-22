/** Provider capability settings in the real SPA. All traffic remains local. */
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
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ? pathToFileURL(process.env.PLAYWRIGHT_MODULE).href : '../../docs/flowcharts/node_modules/playwright/index.mjs')
// 经 resolve 准备 dist，供后续回归核对使用；固定 errors 的成员与顺序，使后续处理有明确输入范围
const dist = resolve(process.env.FRONTEND_DIST || 'dist'), errors = []
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (req, res) => {
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const path = new URL(req.url, 'http://localhost').pathname; const file = extname(path) ? resolve(dist, '.' + path) : resolve(dist, 'index.html'); assert.ok(file.startsWith(dist + sep)); res.setHeader('Content-Type', ({ '.js': 'application/javascript', '.css': 'text/css', '.html': 'text/html' })[extname(file)] || 'application/octet-stream'); res.end(await readFile(file)) } catch { res.writeHead(404).end() }
})
// 通过 Promise 完成 browser-protocol-headers 此阶段的边界操作
await new Promise(done => server.listen(0, '127.0.0.1', done))
// 保存 origin 的阶段状态，供 browser-protocol-headers 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined })
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh-CN', 'en']) {
    // 保存 common 的阶段状态，供 browser-protocol-headers 后续判断与输出使用
    const common = JSON.parse(await readFile(`src/locales/${language}/common.json`, 'utf8')).common
    // 保存 supply 的阶段状态，供 browser-protocol-headers 后续判断与输出使用
    const supply = JSON.parse(await readFile(`src/locales/${language}/runtime.json`, 'utf8')).supply
    // 保存 labels 的阶段状态，供 browser-protocol-headers 后续判断与输出使用
    const labels = JSON.parse(await readFile(`src/locales/${language}/protocolHeaders.json`, 'utf8')).protocolHeaders
    // 保存 simple 的阶段状态，供 browser-protocol-headers 后续判断与输出使用
    const simple = JSON.parse(await readFile(`src/locales/${language}/simplification.json`, 'utf8')).simplification
    // 经 browser.newContext 准备 context，供后续回归核对使用
    const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } })
    // 固定 user 的成员与顺序，使后续处理有明确输入范围
    const user = { id: 7001, username: 'fixture', role: 'enterprise_owner', enterprise_id: 700, is_active: true }
    // 经 ['fixture', Buffer.from(JSON.stringify({ user_id: user… 准备 token，供后续回归核对使用
    const token = ['fixture', Buffer.from(JSON.stringify({ user_id: user.id, role: user.role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
    // 通过 context.addInitScript 完成 browser-protocol-headers 此阶段的边界操作
    await context.addInitScript(({ user, token, language }) => { localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language) }, { user, token, language })
    // 经 [31, 32].map 准备 providers，供后续回归核对使用
    const providers = [31, 32].map(id => ({ id, enterprise_id: 700, scope: 'enterprise', scope_key: 'enterprise:700', name: `Provider ${id}`, code: `provider-${id}`, status: 'active', provider_type: 'openai_api', api_base_url: 'https://api.openai.com/v1', request_timeout_ms: 30000, adapter_config: { custom_preserved: 'keep', supported_protocols: ['openai_chat', 'openai_responses'], ...(id === 31 ? { protocol_headers: { openai_beta: ['responses=v1'], session: false } } : {}) } }))
    // 固定 writes 的成员与顺序，使后续处理有明确输入范围
    const writes = []
    // 通过 context.route 完成 browser-protocol-headers 此阶段的边界操作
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
      else if (path === '/providers') data = { items: providers, total: providers.length }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else if (path === '/providers/31' && req.method() === 'PATCH') {
        // 经 req.postDataJSON 准备 body，供后续回归核对使用
        const body = req.postDataJSON(); writes.push(body)
        // 核对 body、enterprise_id 满足 browser-protocol-headers 的回归契约，失败即停止验收
        assert.equal(body.enterprise_id, 700)
        // 核对 body、adapter_config、custom_preserved 满足 browser-protocol-headers 的回归契约，失败即停止验收
        assert.equal(body.adapter_config.custom_preserved, 'keep')
        // 核对 body、adapter_config、supported_protocols 满足 browser-protocol-headers 的回归契约，失败即停止验收
        assert.deepEqual(body.adapter_config.supported_protocols, ['openai_chat', 'openai_responses'])
        // 核对 body、adapter_config、protocol_headers 满足 browser-protocol-headers 的回归契约，失败即停止验收
        assert.deepEqual(body.adapter_config.protocol_headers, { openai_beta: ['responses=v1', 'responses=v2'], anthropic_beta: ['prompt-caching-2024-07-31'], session: true, conversation: true })
        // 通过 Object.assign 完成 browser-protocol-headers 此阶段的边界操作
        Object.assign(providers[0], body); data = providers[0]
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else assert.equal(req.method(), 'GET', 'Unexpected mutation: ' + path)
      // 通过 route.fulfill 完成 browser-protocol-headers 此阶段的边界操作
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
    })
    // 经 context.newPage 准备 page，供后续回归核对使用
    const page = await context.newPage(); page.on('pageerror', error => errors.push(error.message))
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 通过 page.goto 完成 browser-protocol-headers 此阶段的边界操作
      await page.goto(origin + '/supply')
      // 通过 page.getByRole('tab', { name: supply.tabs.providers, exact: true }).c… 完成 browser-protocol-headers 此阶段的边界操作
      await page.getByRole('tab', { name: supply.tabs.providers, exact: true }).click()
      // 为 open 固定可复用的处理边界，调用时再执行函数体
      const open = async id => {
        // 通过 page.locator('.el-tab-pane:visible .el-table__row').filter({ hasText:… 完成 browser-protocol-headers 此阶段的边…
        await page.locator('.el-tab-pane:visible .el-table__row').filter({ hasText: `Provider ${id}` }).getByRole('button', { name: common.edit, exact: true }).click()
        // 经 page.getByRole 准备 dialog，供后续回归核对使用
        const dialog = page.getByRole('dialog')
        // 经 dialog.getByTestId 准备 editor，供后续回归核对使用
        const editor = dialog.getByTestId('protocol-headers-editor')
        // 根据 editor、isVisible 区分处理路径，只推进当前适用的逻辑
        if (!await editor.isVisible()) await dialog.getByRole('button', { name: simple.advancedProvider, exact: true }).click()
        // 通过 editor.waitFor 完成 browser-protocol-headers 此阶段的边界操作
        await editor.waitFor()
        // 将 dialog、editor 交还调用方，结束本次处理路径
        return { dialog, editor }
      }
      // 经 open 准备 { dialog, editor }，供后续回归核对使用
      let { dialog, editor } = await open(31)
      // 核对 editor、locator、count 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await editor.locator('input:not([type="checkbox"])').count(), 2, 'Only beta-token inputs; session/conversation identities are not editable text')
      // 核对 editor、getByRole、count 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await editor.getByRole('switch').count(), 2)
      // 核对 editor、getByRole、first、getAttribute 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await editor.getByRole('switch').first().getAttribute('aria-checked'), 'false')
      // 通过 editor.locator('.el-switch').first().click 完成 browser-protocol-headers 此阶段的边界操作
      await editor.locator('.el-switch').first().click()
      // 通过 dialog.getByRole('button', { name: common.cancel, exact: true }).click 完成 browser-protocol-headers 此阶段的边界操作
      await dialog.getByRole('button', { name: common.cancel, exact: true }).click()
      // 核对 writes、length 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(writes.length, 0)
      ;({ dialog, editor } = await open(31))
      // 核对 editor、getByRole、first、getAttribute 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await editor.getByRole('switch').first().getAttribute('aria-checked'), 'false', 'Cancel must not mutate the table row adapter configuration')
      // 逐项处理 ，限定本轮处理的输入范围
      for (const [index, tokenValue] of [[0, 'responses=v2'], [1, 'prompt-caching-2024-07-31']]) {
        // 经 editor.locator('.el-select').nth(index).locator('input… 准备 input，供后续回归核对使用
        const input = editor.locator('.el-select').nth(index).locator('input').first()
        // 通过 input.fill 完成 browser-protocol-headers 此阶段的边界操作
        await input.fill(tokenValue); await page.getByRole('option', { name: tokenValue, exact: true }).click(); await page.keyboard.press('Escape'); await editor.getByText(tokenValue, { exact: true }).waitFor()
      }
      // 通过 editor.locator('.el-switch').first().click 完成 browser-protocol-headers 此阶段的边界操作
      await editor.locator('.el-switch').first().click()
      // 通过 editor.locator('.el-switch').nth(1).click 完成 browser-protocol-headers 此阶段的边界操作
      await editor.locator('.el-switch').nth(1).click()
      // 通过 Promise.all 完成 browser-protocol-headers 此阶段的边界操作
      await Promise.all([page.waitForResponse(response => response.request().method() === 'PATCH'), dialog.getByRole('button', { name: supply.actions.save, exact: true }).click()])
      // 通过 dialog.waitFor 完成 browser-protocol-headers 此阶段的边界操作
      await dialog.waitFor({ state: 'hidden' }); assert.equal(writes.length, 1)
      ;({ dialog, editor } = await open(32))
      // 核对 editor、getByRole、first、getAttribute 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await editor.getByRole('switch').first().getAttribute('aria-checked'), 'false')
      // 核对 editor、getByText、exact、count 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await editor.getByText('responses=v2', { exact: true }).count(), 0, 'A different provider must not inherit unsaved or saved tokens from another provider')
      // 通过 dialog.getByRole('button', { name: common.cancel, exact: true }).click 完成 browser-protocol-headers 此阶段的边界操作
      await dialog.getByRole('button', { name: common.cancel, exact: true }).click()
      // 通过 page.getByRole('button', { name: supply.actions.newProvider, exact: t… 完成 browser-protocol-headers 此阶段的边界操作
      await page.getByRole('button', { name: supply.actions.newProvider, exact: true }).click()
      // 核对 page、getByRole、getByTestId、count 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.equal(await page.getByRole('dialog').getByTestId('protocol-headers-editor').count(), 0, 'Builtin creation does not pretend to save unsupported adapter configuration')
      // 核对 labels、identityHelp、includes、language 满足 browser-protocol-headers 的回归契约，失败即停止验收
      assert.ok(labels.identityHelp.includes(language === 'en' ? 'isolation' : '隔离'))
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { await context.close() }
  }
  // 核对 errors 满足 browser-protocol-headers 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Protocol header browser passed: zh/en, cancel isolation, explicit save, beta allowlists, identity toggles without identity text, provider switching and builtin creation.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(done => server.close(done)) }

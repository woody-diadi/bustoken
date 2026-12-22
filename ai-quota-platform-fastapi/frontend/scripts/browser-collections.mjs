/** Exercise explicit collection sources, direct prices and readonly roles in the built SPA. */
// 浏览器回归使用 Node 标准库托管本地构建，所有业务数据都是合成夹具。
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile, mkdir, writeFile } from 'node:fs/promises'
// 复用 node:module 的正式接口，避免在本模块复制其实现
import { createRequire } from 'node:module'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, extname, resolve, sep } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'

// Use the locked atlas browser dependency, or an explicit installed dependency root in local verification.
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 createRequire 准备 require，供后续回归核对使用
const require = createRequire(import.meta.url)
// 经 require 准备 { chromium }，供后续回归核对使用
const { chromium } = require(require.resolve('playwright', { paths: [process.env.BROWSER_NODE_MODULES || resolve(root, '../docs/flowcharts'), root] }))
// 截图写到已忽略目录，不把本地验收产物混入发布源码。
const dist = resolve(root, 'dist'), output = resolve(root, '../var/collections-browser')
// 通过 mkdir 完成 browser-collections 此阶段的边界操作
await mkdir(output, { recursive: true })
// 静态资源返回正确 MIME，避免浏览器因类型错误拒绝实际生产构建。
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png' }
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (request, response) => {
  // Serve only the local build. Every API request below is intercepted before it reaches this server.
  try {
    // 经 resolve 准备 target，供后续回归核对使用
    let target = resolve(dist, '.' + new URL(request.url, 'http://localhost').pathname)
    // 路径必须留在 dist 内；前端路由回退 index，不允许读取工作区其他文件。
    if (!target.startsWith(dist + sep) || !extname(target)) target = resolve(dist, 'index.html')
    // 经 readFile 准备 content，供后续回归核对使用
    const content = await readFile(target)
    // 通过 response.writeHead 完成 browser-collections 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' }); response.end(content)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 静态资源缺失明确返回 404，页面错误会由后续浏览器断言收集。
    response.writeHead(404); response.end()
  }
})
// 仅监听本机随机端口，避免占用已运行服务或暴露合成接口。
await new Promise(ready => server.listen(0, '127.0.0.1', ready))
// 保存 origin 的阶段状态，供 browser-collections 后续判断与输出使用
const origin = 'http://127.0.0.1:' + server.address().port
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : process.platform === 'win32' ? { channel: 'msedge' } : {}) })
// 固定 failures 的成员与顺序，使后续处理有明确输入范围
const failures = []

// 固定 writes 的成员与顺序，使后续处理有明确输入范围；固定 navigationResults 的成员与顺序，使后续处理有明确输入范围
const writes = [], navigationResults = []
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['en', 'zh-CN']) {
    // 保存 c 的阶段状态，供 browser-collections 后续判断与输出使用
    const c = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'workspace.json'), 'utf8')).collections
    // 保存 common 的阶段状态，供 browser-collections 后续判断与输出使用
    const common = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'common.json'), 'utf8')).common
    // 逐项处理 ，限定本轮处理的输入范围
    for (const role of ['enterprise_owner', 'admin']) {
      // 经 browser.newContext 准备 context，供后续回归核对使用
      const context = await browser.newContext({ viewport: { width: language === 'en' ? 1440 : 390, height: 1000 } })
      // 保存 injectSourceFailure 的阶段状态，供 browser-collections 后续判断与输出使用
      let injectSourceFailure = false
      // 固定 user 的成员与顺序，使后续处理有明确输入范围
      const user = { id: 7001, username: 'synthetic-' + role, role, enterprise_id: 700, is_active: true }
      // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
      const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
      // 通过 context.addInitScript 完成 browser-collections 此阶段的边界操作
      await context.addInitScript(({ user, token, language }) => { localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language) }, { user, token, language })
      // 通过 context.route 完成 browser-collections 此阶段的边界操作
      await context.route('**/*', async route => {
        // 经 route.request 准备 request，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
        const request = route.request(), url = new URL(request.url())
        // 核对 url、origin 满足 browser-collections 的回归契约，失败即停止验收
        assert.equal(url.origin, origin)
        // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
        if (!url.pathname.startsWith('/api/')) return route.continue()
        // 经 url.pathname.replace 准备 path，供后续回归核对使用
        const path = url.pathname.replace('/api/v1', '')
        // 根据 injectSourceFailure、path 区分处理路径，只推进当前适用的逻辑
        if (injectSourceFailure && path === '/account-model-bindings') { injectSourceFailure = false; return route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ code: 409, message: 'Source confirmation required', data: null }) }) }
        // 固定 data 的成员与顺序，使后续处理有明确输入范围
        let data = { items: [], total: 0 }
        // 根据 request、method 区分处理路径，只推进当前适用的逻辑
        if (request.method() !== 'GET') {
          // 核对 role 满足 browser-collections 的回归契约，失败即停止验收
          assert.equal(role, 'enterprise_owner', 'Admin must never execute business operations')
          // 核对 path 满足 browser-collections 的回归契约，失败即停止验收
          assert.equal(path, '/model-collections')
          // 经 request.postDataJSON 准备 body，供后续回归核对使用
          const body = request.postDataJSON(); writes.push(body)
          // 核对 body、enterprise_id 满足 browser-collections 的回归契约，失败即停止验收
          assert.equal(body.enterprise_id, 700)
          // 核对 body、source_binding_ids 满足 browser-collections 的回归契约，失败即停止验收
          assert.deepEqual(body.source_binding_ids, [51])
          // 核对 body、route_targets 满足 browser-collections 的回归契约，失败即停止验收
          assert.deepEqual(body.route_targets, [{ pool_id: 4, provider_id: 6, priority: 100, weight: 1 }])
          // 核对 body、idempotency_key 满足 browser-collections 的回归契约，失败即停止验收
          assert.ok(body.idempotency_key)
          // 核对 body、prices、cache_read_tokens、price 满足 browser-collections 的回归契约，失败即停止验收
          assert.equal(body.prices.cache_read_tokens.price, null)
          // 核对 body、prices、input_tokens、price 满足 browser-collections 的回归契约，失败即停止验收
          assert.equal(body.prices.input_tokens.price, null)
          // 核对 body、enable 满足 browser-collections 的回归契约，失败即停止验收
          assert.equal(body.enable, true)
          // 同步 data 的阶段状态，使后续读取反映本次处理结果
          data = { id: 19, ...body }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        } else if (path.includes('/auth/profile')) data = user
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/user/language')) data = { language }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path.endsWith('/licensing/status')) data = { license_verification: 'verified', user_limit_exceeded: false }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path === '/account-model-bindings') data = [{ id: 51, provider_account_id: 9, account_name: 'Account A', remote_model_id: 'remote/sol', endpoint: 'https://mock.invalid/v1', is_active: true, identity_current: true, discovery_status: 'available' }]
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (path === '/account-pools') data = { items: [{ id: 4, provider_id: 6, name: 'Explicit pool A' }], total: 1 }
        // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
        else if (/approval\/(templates|requests)$/.test(path)) data = []
        // 通过 route.fulfill 完成 browser-collections 此阶段的边界操作
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
      })
      // 经 context.newPage 准备 page，供后续回归核对使用
      const page = await context.newPage(); page.on('pageerror', error => failures.push(error.message))
      // 通过 page.goto 完成 browser-collections 此阶段的边界操作
      await page.goto(origin + '/quota-eq-catalogs?enterprise_id=700')
      // 根据 role 区分处理路径，只推进当前适用的逻辑
      if (role === 'admin') { await page.getByText(c.readOnly, { exact: true }).waitFor(); assert.equal(await page.getByRole('button', { name: c.create, exact: true }).count(), 0) }
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else {
        // 通过 page.getByRole('button', { name: c.create, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await page.getByRole('button', { name: c.create, exact: true }).click()
        // 经 page.getByRole 准备 dialog，供后续回归核对使用
        const dialog = page.getByRole('dialog', { name: c.title, exact: true })
        // 通过 dialog.getByLabel(c.name, { exact: true }).fill 完成 browser-collections 此阶段的边界操作
        await dialog.getByLabel(c.name, { exact: true }).fill('Explicit Sol')
        // 经 dialog.getByLabel 准备 aliases，供后续回归核对使用
        const aliases = dialog.getByLabel(c.aliases, { exact: true }); await aliases.fill('sol'); await page.getByRole('option', { name: 'sol', exact: true }).click(); await aliases.press('Escape')
        // 经 dialog.getByLabel 准备 sources，供后续回归核对使用
        const sources = dialog.getByLabel(c.sources, { exact: true }); await sources.focus(); await sources.press('ArrowDown')
        // 通过 page.getByRole('option', { name: /Account A/ }).click 完成 browser-collections 此阶段的边界操作
        await page.getByRole('option', { name: /Account A/ }).click(); await sources.press('Escape')
        // 通过 dialog.getByRole('button', { name: c.addTarget, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await dialog.getByRole('button', { name: c.addTarget, exact: true }).click()
        // 通过 dialog.getByRole('combobox', { name: c.pool, exact: true }).focus 完成 browser-collections 此阶段的边界操作
        await dialog.getByRole('combobox', { name: c.pool, exact: true }).focus(); await dialog.getByRole('combobox', { name: c.pool, exact: true }).press('ArrowDown')
        // 通过 page.getByRole('option', { name: 'Explicit pool A', exact: true }).cl… 完成 browser-collections 此阶段的边界操作
        await page.getByRole('option', { name: 'Explicit pool A', exact: true }).click()
        // 通过 dialog.locator('.el-checkbox').filter({ hasText: c.enable }).click 完成 browser-collections 此阶段的边界操作
        await dialog.locator('.el-checkbox').filter({ hasText: c.enable }).click(); assert.equal(await dialog.getByRole('checkbox', { name: c.enable, exact: true }).isChecked(), true)
        // 通过 page.screenshot 完成 browser-collections 此阶段的边界操作
        await page.screenshot({ path: resolve(output, `${language}-owner-review.png`), fullPage: true })
        // 通过 dialog.getByRole('button', { name: c.save, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await dialog.getByRole('button', { name: c.save, exact: true }).click()
        // 通过 page.locator('.el-message-box').getByRole('button').last().click 完成 browser-collections 此阶段的边界操作
        await page.locator('.el-message-box').getByRole('button').last().click()
        // 通过 dialog.waitFor 完成 browser-collections 此阶段的边界操作
        await dialog.waitFor({ state: 'hidden' })
      }
      // 通过 page.screenshot 完成 browser-collections 此阶段的边界操作
      await page.screenshot({ path: resolve(output, `${language}-${role}.png`), fullPage: true })
      // 根据 role、language 区分处理路径，只推进当前适用的逻辑
      if (role === 'enterprise_owner' && language === 'en') {
        // 同步 injectSourceFailure 的阶段状态，使后续读取反映本次处理结果
        injectSourceFailure = true
        // 通过 page.goto 完成 browser-collections 此阶段的边界操作
        await page.goto(origin + '/quota-eq-catalogs?enterprise_id=999')
        // 通过 page.getByRole('button', { name: c.create, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await page.getByRole('button', { name: c.create, exact: true }).click()
        // 经 page.getByRole 准备 editor，供后续回归核对使用
        let editor = page.getByRole('dialog', { name: c.title, exact: true })
        // 通过 editor.getByText('Source confirmation required', { exact: true }).wai… 完成 browser-collections 此阶段的边界操作
        await editor.getByText('Source confirmation required', { exact: true }).waitFor()
        // 通过 editor.getByRole('button', { name: c.fixSources, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await editor.getByRole('button', { name: c.fixSources, exact: true }).click()
        // 通过 page.waitForURL 完成 browser-collections 此阶段的边界操作
        await page.waitForURL(origin + '/supply?enterprise_id=700')
        // 通过 page.reload 完成 browser-collections 此阶段的边界操作
        await page.reload()
        // 核对 URL、page、url、searchParams、get 满足 browser-collections 的回归契约，失败即停止验收
        assert.equal(new URL(page.url()).searchParams.get('enterprise_id'), '700')
        // 经 navigationResults.push 累积本轮成员，让后续处理使用完整列表
        navigationResults.push({ scenario: 'source error fix link', sourceEnterpriseQuery: 999, authenticatedEnterprise: 700, destination: '/supply?enterprise_id=700', reloadRetainsContext: true })
        // 通过 page.goto 完成 browser-collections 此阶段的边界操作
        await page.goto(origin + '/quota-eq-catalogs?enterprise_id=999')
        // 通过 page.getByRole('button', { name: c.create, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await page.getByRole('button', { name: c.create, exact: true }).click()
        // 同步 editor 的阶段状态，使后续读取反映本次处理结果
        editor = page.getByRole('dialog', { name: c.title, exact: true })
        // 通过 editor.getByRole('button', { name: c.routing, exact: true }).click 完成 browser-collections 此阶段的边界操作
        await editor.getByRole('button', { name: c.routing, exact: true }).click()
        // 通过 page.waitForURL 完成 browser-collections 此阶段的边界操作
        await page.waitForURL(origin + '/routing?enterprise_id=700')
        // 通过 page.reload 完成 browser-collections 此阶段的边界操作
        await page.reload()
        // 核对 URL、page、url、searchParams、get 满足 browser-collections 的回归契约，失败即停止验收
        assert.equal(new URL(page.url()).searchParams.get('enterprise_id'), '700')
        // 经 navigationResults.push 累积本轮成员，让后续处理使用完整列表
        navigationResults.push({ scenario: 'route review fix link', sourceEnterpriseQuery: 999, authenticatedEnterprise: 700, destination: '/routing?enterprise_id=700', reloadRetainsContext: true })
      }
      // 通过 context.close 完成 browser-collections 此阶段的边界操作
      await context.close()
    }
  }
  // 核对 writes、length 满足 browser-collections 的回归契约，失败即停止验收
  assert.equal(writes.length, 2)
  // 核对 failures 满足 browser-collections 的回归契约，失败即停止验收
  assert.deepEqual(failures, [])
  // 核对 navigationResults、length 满足 browser-collections 的回归契约，失败即停止验收
  assert.equal(navigationResults.length, 2)
  // 通过 writeFile 完成 browser-collections 此阶段的边界操作
  await writeFile(resolve(output, 'navigation-evidence.json'), JSON.stringify({ fixtureBacked: true, realBrowser: true, navigationResults, pageErrors: failures }, null, 2))
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('Collection browser flows passed: bilingual desktop/mobile explicit sources, pools, free plan confirmation, atomic request and admin read-only. Two fix-link navigation and reload scenarios passed. Synthetic API fixtures only.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await browser.close(); await new Promise(resolve => server.close(resolve)) }

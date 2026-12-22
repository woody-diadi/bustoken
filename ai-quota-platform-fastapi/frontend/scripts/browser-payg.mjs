/** Exercise original prices, JSON merge, supplier calendars and publication in the built SPA. */
// 浏览器回归使用 Node 标准库托管本地构建，所有业务数据都是合成夹具。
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

// Use the locked atlas browser dependency, or an explicit installed dependency root in local verification.
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 createRequire 准备 require，供后续回归核对使用
const require = createRequire(import.meta.url)
// 经 require 准备 { chromium }，供后续回归核对使用
const { chromium } = require(require.resolve('playwright', { paths: [process.env.BROWSER_NODE_MODULES || resolve(root, '../docs/flowcharts'), root] }))
// 截图写到已忽略目录，不把本地验收产物混入发布源码。
const dist = resolve(root, 'dist'), output = resolve(root, '../var/payg-browser')
// 通过 mkdir 完成 browser-payg 此阶段的边界操作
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
    // 通过 response.writeHead 完成 browser-payg 此阶段的边界操作
    response.writeHead(200, { 'Content-Type': types[extname(target)] || 'application/octet-stream' }); response.end(content)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 静态资源缺失明确返回 404，页面错误会由后续浏览器断言收集。
    response.writeHead(404); response.end()
  }
})
// 仅监听本机随机端口，避免占用已运行服务或暴露合成接口。
await new Promise(ready => server.listen(0, '127.0.0.1', ready))
// 保存 origin 的阶段状态，供 browser-payg 后续判断与输出使用
const origin = 'http://127.0.0.1:' + server.address().port
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : process.platform === 'win32' ? { channel: 'msedge' } : {}) })
// 固定 failures 的成员与顺序，使后续处理有明确输入范围
const failures = []

// 定义异步函数 session，接收 language
async function session(language) {
  // 每种语言使用独立浏览器上下文，登录缓存和配置修改不会互相污染。
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 } })
  // 合成身份仅供前端路由测试，不使用真实用户或可用凭据。
  const user = { id: 7001, username: 'synthetic-owner', role: 'enterprise_owner', enterprise_id: 700, is_active: true }
  // 经 ['synthetic', Buffer.from(JSON.stringify({ user_id: us… 准备 token，供后续回归核对使用
  const token = ['synthetic', Buffer.from(JSON.stringify({ user_id: user.id, role: user.role, exp: 4102444800 })).toString('base64url'), 'local'].join('.')
  // 通过 context.addInitScript 完成 browser-payg 此阶段的边界操作
  await context.addInitScript(({ user, token, language }) => {
    // 通过 localStorage.setItem 同步浏览器持久化状态
    localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', language)
  }, { user, token, language })
  // 原价金额使用字符串；准备两维价格，检验部分导入保留遗漏的输出价格。
  const catalogs = [{ id: 71, version_no: 1, name: 'Enterprise originals', status: 'published' }]
  // 为 original 固定可复用的处理边界，调用时再执行函数体
  const original = dimension => ({ collection_id: 51, model_code: 'sample-model', service_tier: 'default', usage_dimension: dimension, price_amount: dimension === 'input_tokens' ? '2' : '8', currency: 'USD', unit_size: '1000000' })
  // 经 Map 准备 prices，供后续回归核对使用
  const prices = new Map([[71, ['input_tokens', 'output_tokens'].map(original)]])
  // 固定 rules 的成员与顺序，使后续处理有明确输入范围；固定 writes 的成员与顺序，使后续处理有明确输入范围
  const rules = [], writes = []
  // 首次组合发布模拟并发冲突，确认界面不会宣称任一项已成功。
  let rejectPublication = true
  // 为 pageData 固定可复用的处理边界，调用时再执行函数体
  const pageData = items => ({ items, total: items.length, page: 1, per_page: 200 })
  // 拦截全部请求并验证来源，浏览器测试不能访问真实供应商或业务后端。
  await context.route('**/*', async route => {
    // 经 route.request 准备 request，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
    const request = route.request(), url = new URL(request.url())
    // 核对 url、origin 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(url.origin, origin, 'Browser checks must never contact an external host')
    // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
    if (!url.pathname.startsWith('/api/')) return route.continue()
    // 解析结构化请求并记录写操作，后续验证用户流程确实调用了预览与试算。
    const path = url.pathname.replace('/api/v1', ''), method = request.method()
    // 保存 body 的阶段状态，供 browser-payg 后续判断与输出使用
    const body = method === 'POST' && request.postData() ? request.postDataJSON() : null
    // 经 pageData 准备 data，供后续回归核对使用
    let data = pageData([])
    // 根据 method 区分处理路径，只推进当前适用的逻辑
    if (method !== 'GET') writes.push({ path, method, body })
    // 导航依赖的读接口返回最小夹具，使测试聚焦计费流程。
    if (path.includes('/branding/')) data = { display_name: 'Synthetic Bustoken', primary_color: '#2457D6' }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path.endsWith('/auth/profile')) data = user
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path.endsWith('/user/language')) data = { language }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (/approval\/(templates|requests)$/.test(path)) data = []
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path.endsWith('/approval/workflows/status')) data = {}
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/quota-eq-settings') data = { quota_eq_currency: 'CNY' }
    // 模型、画像、供应商使用互相关联的固定 ID，便于核对配置传递。
    else if (path === '/model-collections') data = pageData([{ id: 51, code: 'sample-model', display_name: 'Sample model', status: 'active' }])
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/providers') data = pageData([{ id: 41, enterprise_id: 700, name: 'Provider A' }])
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/provider-accounts') {
      // 账号下拉必须把已选供应商传到服务端，不能查询全企业账号后再过滤。
      assert.equal(url.searchParams.get('provider_id'), '41'); data = pageData([{ id: 42, provider_id: 41, account_label: 'Account A' }])
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (path === '/quota-eq-rate-catalogs/import') {
      // 导入必须携带企业和自定义格式版本，避免意外接受外部格式。
      assert.equal(body.enterprise_id, 700); assert.equal(body.document.format_version, 1)
      // 保存 entry 的阶段状态，供 browser-payg 后续判断与输出使用
      const entry = body.document.models[0]
      // 核对 entry、model 满足 browser-payg 的回归契约，失败即停止验收
      assert.equal(entry.model, 'sample-model')
      // 保存 updated 的阶段状态，供 browser-payg 后续判断与输出使用
      const updated = Object.keys(entry.prices).length
      const reviewedTarget = { catalog_id: body.catalog_id || 71, version: 3 }
      if (!body.preview) {
        assert.deepEqual(body.expected_target, reviewedTarget)
        // 根据 body、catalog_id 区分处理路径，只推进当前适用的逻辑
        if (!body.catalog_id) { catalogs.unshift({ id: 72, version_no: 2, name: 'Enterprise originals', status: 'draft' }); prices.set(72, structuredClone(prices.get(71))) }
        // 每个金额及分母都保持字符串，防止 JSON 编辑链路引入浮点精度损失。
        for (const [dimension, value] of Object.entries(entry.prices)) {
          // 核对 value、price 满足 browser-payg 的回归契约，失败即停止验收
          assert.ok(value.price === null || typeof value.price === 'string'); assert.equal(typeof value.unit_size, 'string')
          // Match plan_import_item: explicit null materializes a zero, while absent dimensions remain unchanged.
          const rows = prices.get(body.catalog_id || 72)
          // 经 rows.find 准备 target，供后续回归核对使用
          let target = rows.find(row => row.usage_dimension === dimension)
          // 根据 target 区分处理路径，只推进当前适用的逻辑
          if (!target) { target = { ...original(dimension), price_amount: '0' }; rows.push(target) }
          // 通过 Object.assign 完成 browser-payg 此阶段的边界操作
          Object.assign(target, { price_amount: value.price ?? '0', unit_size: value.unit_size })
        }
      }
      // 返回与真实接口同形的维度统计，驱动弹窗计数和后续目录选择。
      data = { added: 0, updated, skipped: 0, target: reviewedTarget, catalog_id: body.preview ? 71 : body.catalog_id || 72, preview: body.preview }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (path === '/quota-eq-pricing-rules/publication/preview') {
      // 预览必须包含两个草稿及当前供应商，不能提前发布任一对象。
      assert.equal(body.catalog_id, 72); assert.equal(body.rule_id, 81); assert.equal(body.provider_id, 41)
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = { preview_key: 'joint-reviewed', catalog: catalogs[0], rule: rules[0], current_catalog: catalogs[1], current_rule: null }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (path === '/quota-eq-pricing-rules/publication/publish') {
      // 一次写请求承载全部选项；失败时保持夹具的两个草稿状态。
      assert.equal(body.preview_key, 'joint-reviewed'); assert.equal(body.catalog_id, 72); assert.equal(body.rule_id, 81)
      // 根据 rejectPublication 区分处理路径，只推进当前适用的逻辑
      if (rejectPublication) {
        // 同步 rejectPublication 的阶段状态，使后续读取反映本次处理结果
        rejectPublication = false
        // 将 route、fulfill、status、contentType、body 交还调用方，结束本次处理路径
        return route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ code: 409, message: 'Publication changed; preview again.' }) })
      }
      // 同步 catalogs[0].status 的阶段状态，使后续读取反映本次处理结果
      catalogs[0].status = 'published'; catalogs[1].status = 'retired'; rules[0].status = 'published'
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = { catalog: catalogs[0], rule: rules[0], published_at: '2026-10-19T10:00:00Z' }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (/^\/quota-eq-rate-catalogs\/\d+\/rates$/.test(path)) data = pageData(prices.get(Number(path.split('/')[2])) || [])
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/quota-eq-rate-catalogs') data = pageData(catalogs)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (path === '/quota-eq-pricing-rules' && method === 'POST') {
      // 供应商提交只含倍率和日历，明确拒绝旧单价及手工折算字段。
      assert.equal(body.enterprise_id, 700); assert.equal(body.provider_id, 41)
      // 核对 body 满足 browser-payg 的回归契约，失败即停止验收
      assert.ok(!('rate_lines' in body) && !('native_to_quota_eq_rate' in body))
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = { ...body, id: 81 + rules.length, version_no: rules.length + 1, pricing_mode: 'payg', status: 'draft' }; rules.unshift(data)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (path === '/quota-eq-pricing-rules') data = pageData(rules.filter(row => row.scope_type === url.searchParams.get('scope_type')))
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else if (/^\/quota-eq-pricing-rules\/\d+\/simulate$/.test(path)) {
      // 试算必须继续引用先前编辑的目录和模型，不能在换页签时丢失选择。
      assert.equal(body.catalog_id, 72); assert.equal(body.collection_id, 51)
      // 同步 data 的阶段状态，使后续读取反映本次处理结果
      data = { valuation: { raw_baseline_native_amount: '0.0009', upstream_billing_multiplier: '0.8', quota_eq_amount: '0.0036', catalog_snapshot: { currency: 'USD' }, time_factors: { label: 'peak', timezone: 'Australia/Sydney' } } }
    }
    // 未声明的写接口直接失败，防止回归脚本静默吞掉意外修改。
    else assert.equal(method, 'GET', 'Unexpected mutation: ' + path)
    // 通过 route.fulfill 完成 browser-payg 此阶段的边界操作
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
  })
  // 收集页面运行异常，定位流程完成也不能掩盖组件渲染错误。
  const page = await context.newPage()
  // 通过 page.on 完成 browser-payg 此阶段的边界操作
  page.on('pageerror', error => failures.push(error.message))
  // 将 context、page、writes、prices、rules 交还调用方，结束本次处理路径
  return { context, page, writes, prices, rules }
}

// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 中英文分别走完整配置流程，确认翻译不会改变按钮可达性或提交内容。
  for (const language of ['zh-CN', 'en']) {
    // 保存 p 的阶段状态，供 browser-payg 后续判断与输出使用
    const p = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'payg.json'), 'utf8')).payg
    // 保存 w 的阶段状态，供 browser-payg 后续判断与输出使用
    const w = JSON.parse(await readFile(resolve(root, 'src/locales', language, 'workspace.json'), 'utf8')).workspace
    // 经 session 准备 { context, page, writes, prices, rules }，供后续回归核对使用
    const { context, page, writes, prices, rules } = await session(language)
    // 通过 page.goto 完成 browser-payg 此阶段的边界操作
    await page.goto(origin + '/quota-eq-catalogs?tab=advanced')
    // 经 page.locator 准备 workspace，供后续回归核对使用
    const workspace = page.locator('.billing-workspace')
    // 先预览再应用部分 JSON，并断言未提供的输出维度原价保持不变。
    await workspace.getByRole('button', { name: p.importJson, exact: true }).click()
    // 经 page.getByRole 准备 dialog，供后续回归核对使用
    const dialog = page.getByRole('dialog')
    // 通过 dialog.getByRole('textbox', { name: p.jsonText, exact: true }).fill 完成 browser-payg 此阶段的边界操作
    await dialog.getByRole('textbox', { name: p.jsonText, exact: true }).fill(JSON.stringify({ format_version: 1, models: [{ model: 'sample-model', currency: 'USD', prices: { input_tokens: { price: '4', unit_size: '1000000' } } }] }))
    // 通过 dialog.getByRole('button', { name: p.previewImport, exact: true }).cl… 完成 browser-payg 此阶段的边界操作
    await dialog.getByRole('button', { name: p.previewImport, exact: true }).click()
    // 通过 dialog.getByRole('button', { name: p.applyImport, exact: true }).click 完成 browser-payg 此阶段的边界操作
    await dialog.getByRole('button', { name: p.applyImport, exact: true }).click()
    // 通过 dialog.waitFor 完成 browser-payg 此阶段的边界操作
    await dialog.waitFor({ state: 'hidden' })
    // 通过 workspace.getByRole('cell', { name: '4', exact: true }).waitFor 完成 browser-payg 此阶段的边界操作
    await workspace.getByRole('cell', { name: '4', exact: true }).waitFor()
    // 核对 prices、get、find、row、usage_dimension 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(prices.get(72).find(row => row.usage_dimension === 'output_tokens').price_amount, '8')
    // Open the existing row in the same workspace; manual editing uses the identical partial merge API.
    await workspace.locator('.el-table__body tbody tr').first().getByRole('button').click()
    // 通过 dialog.locator('tbody tr').first().locator('input').first().fill 完成 browser-payg 此阶段的边界操作
    await dialog.locator('tbody tr').first().locator('input').first().fill('5')
    // 手工编辑同样先预览差异，再保存为草稿。
    await dialog.getByRole('button', { name: p.previewImport, exact: true }).click()
    // 通过 dialog.getByRole('button', { name: p.saveOriginal, exact: true }).cli… 完成 browser-payg 此阶段的边界操作
    await dialog.getByRole('button', { name: p.saveOriginal, exact: true }).click()
    // 通过 dialog.waitFor 完成 browser-payg 此阶段的边界操作
    await dialog.waitFor({ state: 'hidden' })
    // 核对 prices、get、find、row、usage_dimension 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(prices.get(72).find(row => row.usage_dimension === 'input_tokens').price_amount, '5')
    // 核对 prices、get、find、row、usage_dimension 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(prices.get(72).find(row => row.usage_dimension === 'output_tokens').price_amount, '8')
    // 核对 prices、get、find、row、usage_dimension 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(prices.get(72).find(row => row.usage_dimension === 'cache_read_tokens').price_amount, '0')
    // 保留原价草稿，继续修改当前供应商规则，最终共同发布。
    await page.screenshot({ path: resolve(output, 'originals-' + language + '.png'), fullPage: true })
    // 供应商选择、倍率和时区连续完成，验证配置无需跨页面查找。
    await workspace.getByRole('tab', { name: p.supplier, exact: true }).click()
    // 经 workspace.locator('.el-form-item').filter({ has: page.… 准备 provider，供后续回归核对使用
    const provider = workspace.locator('.el-form-item').filter({ has: page.locator('label', { hasText: w.provider }) }).first()
    // 通过 provider.locator('.el-select').click 完成 browser-payg 此阶段的边界操作
    await provider.locator('.el-select').click()
    // 通过 page.getByRole('option', { name: 'Provider A', exact: true }).click 完成 browser-payg 此阶段的边界操作
    await page.getByRole('option', { name: 'Provider A', exact: true }).click()
    // 通过 workspace.getByLabel(p.multiplier, { exact: true }).fill 完成 browser-payg 此阶段的边界操作
    await workspace.getByLabel(p.multiplier, { exact: true }).fill('0.8')
    // 高级规则默认折叠，先按真实用户入口展开日历编辑。
    await workspace.getByRole('button', { name: p.advancedPricing, exact: true }).click()
    // 通过 workspace.getByLabel(p.timezone, { exact: true }).fill 完成 browser-payg 此阶段的边界操作
    await workspace.getByLabel(p.timezone, { exact: true }).fill('Australia/Sydney')
    // 通过 page.getByRole('option', { name: 'Australia/Sydney', exact: true }).c… 完成 browser-payg 此阶段的边界操作
    await page.getByRole('option', { name: 'Australia/Sydney', exact: true }).click()
    // 通过 workspace.getByRole('button', { name: p.addSchedule, exact: true }).c… 完成 browser-payg 此阶段的边界操作
    await workspace.getByRole('button', { name: p.addSchedule, exact: true }).click()
    // 默认、周历与日期豁免分别编辑输入倍率，验证逐维度数据能独立提交。
    const calendar = workspace.locator('.model-calendar')
    // 通过 calendar.locator('.factor-grid').first().locator('input').first().fill 完成 browser-payg 此阶段的边界操作
    await calendar.locator('.factor-grid').first().locator('input').first().fill('0.5')
    // 通过 calendar.getByRole('button', { name: p.addWeekly, exact: true }).click 完成 browser-payg 此阶段的边界操作
    await calendar.getByRole('button', { name: p.addWeekly, exact: true }).click()
    // 通过 calendar.locator('.calendar-window').first().locator('.factor-grid in… 完成 browser-payg 此阶段的边界操作
    await calendar.locator('.calendar-window').first().locator('.factor-grid input').first().fill('1.2')
    // 通过 calendar.getByRole('button', { name: p.addException, exact: true }).c… 完成 browser-payg 此阶段的边界操作
    await calendar.getByRole('button', { name: p.addException, exact: true }).click()
    // 通过 calendar.locator('.el-date-editor－date input').fill 完成 browser-payg 此阶段的边界操作
    await calendar.locator('.el-date-editor--date input').fill('2099-10-19')
    // 通过 calendar.locator('.el-date-editor－date input').press 完成 browser-payg 此阶段的边界操作
    await calendar.locator('.el-date-editor--date input').press('Enter')
    // 通过 page.screenshot 完成 browser-payg 此阶段的边界操作
    await page.screenshot({ path: resolve(output, 'calendar-' + language + '.png'), fullPage: true })
    // 保存草稿后检查日期、星期和精确倍率，不能仅以按钮点击成功作为通过。
    await workspace.getByRole('button', { name: p.saveRuleDraft, exact: true }).click()
    // 通过 workspace.getByRole('button', { name: p.simulate, exact: true }).wait… 完成 browser-payg 此阶段的边界操作
    await workspace.getByRole('button', { name: p.simulate, exact: true }).waitFor()
    // 核对 rules、payg_schedule、models、weekly、weekdays 满足 browser-payg 的回归契约，失败即停止验收
    assert.deepEqual(rules[0].payg_schedule.models[0].weekly[0].weekdays, [1, 2, 3, 4, 5])
    // 核对 rules、payg_schedule、models、exceptions、date 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(rules[0].payg_schedule.models[0].exceptions[0].date, '2099-10-19')
    // 核对 rules、payg_schedule、models、default_multipliers、input_tokens 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(rules[0].payg_schedule.models[0].default_multipliers.input_tokens, '0.5')
    // 核对 rules、payg_schedule、models、weekly、multipliers 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(rules[0].payg_schedule.models[0].weekly[0].multipliers.input_tokens, '1.2')
    // Saving carries the same catalog and supplier into preview, with no URL navigation.
    const model = workspace.locator('.el-tab-pane:visible .el-form-item').filter({ has: page.locator('label', { hasText: p.model }) }).first()
    // 通过 model.locator('.el-select').click 完成 browser-payg 此阶段的边界操作
    await model.locator('.el-select').click()
    // 通过 page.getByRole('option', { name: 'Sample model', exact: true }).click 完成 browser-payg 此阶段的边界操作
    await page.getByRole('option', { name: 'Sample model', exact: true }).click()
    // 通过 workspace.getByRole('button', { name: p.simulate, exact: true }).click 完成 browser-payg 此阶段的边界操作
    await workspace.getByRole('button', { name: p.simulate, exact: true }).click()
    // 通过 workspace.getByText('0.0036', { exact: true }).waitFor 完成 browser-payg 此阶段的边界操作
    await workspace.getByText('0.0036', { exact: true }).waitFor()
    // 默认动作先展示双方范围和版本，预览不会触发任何发布写入。
    await workspace.getByRole('button', { name: p.publishChanges, exact: true }).click()
    // 经 page.getByRole 准备 confirmation，供后续回归核对使用
    const confirmation = page.getByRole('dialog', { name: p.confirmPublication, exact: true })
    // 通过 confirmation.getByText(p.atomicPublication, { exact: true }).waitFor 完成 browser-payg 此阶段的边界操作
    await confirmation.getByText(p.atomicPublication, { exact: true }).waitFor()
    // 核对 confirmation、locator、innerText 满足 browser-payg 的回归契约，失败即停止验收
    assert.match(await confirmation.locator('[data-testid="publication-selection"]').innerText(), /v2/)
    // 保留最终确认的可审阅截图，记录企业目录与当前规则范围。
    await page.screenshot({ path: resolve(output, 'publication-confirm-' + language + '.png'), fullPage: true })
    // 核对 writes、filter、row、path、endsWith 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(writes.filter(row => row.path.endsWith('/publication/publish')).length, 0)
    // 通过 confirmation.getByRole('button', { name: p.confirmPublication, exact:… 完成 browser-payg 此阶段的边界操作
    await confirmation.getByRole('button', { name: p.confirmPublication, exact: true }).click()
    // 通过 confirmation.waitFor 完成 browser-payg 此阶段的边界操作
    await confirmation.waitFor({ state: 'hidden' })
    // 核对 rules、status 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(rules[0].status, 'draft')
    // 通过 workspace.locator('[data-testid="publication-results"]').getByText(p.… 完成 browser-payg 此阶段的边界操作
    await workspace.locator('[data-testid="publication-results"]').getByText(p.publicationRejected, { exact: true }).first().waitFor()
    // 冲突后重新预览，第二次确认成功显示双方版本与同一生效时间。
    await workspace.getByRole('button', { name: p.publishChanges, exact: true }).click()
    // 通过 confirmation.getByRole('button', { name: p.confirmPublication, exact:… 完成 browser-payg 此阶段的边界操作
    await confirmation.getByRole('button', { name: p.confirmPublication, exact: true }).click()
    // 通过 confirmation.waitFor 完成 browser-payg 此阶段的边界操作
    await confirmation.waitFor({ state: 'hidden' })
    // 核对 rules、status 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(rules[0].status, 'published')
    // 核对 workspace、locator、getByText、exact、count 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(await workspace.locator('[data-testid="publication-results"]').getByText('2026-10-19T10:00:00Z', { exact: false }).count(), 2)
    // 核对 writes、filter、row、path、endsWith 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(writes.filter(row => row.path.endsWith('/publication/publish')).length, 2)
    // 核对 writes、filter、row、test、path 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(writes.filter(row => /\/\d+\/publish$/.test(row.path)).length, 0, 'Workspace must never chain independent publish endpoints')
    // 核对 URL、page、url、pathname 满足 browser-payg 的回归契约，失败即停止验收
    assert.equal(new URL(page.url()).pathname, '/quota-eq-catalogs')
    // 通过 page.screenshot 完成 browser-payg 此阶段的边界操作
    await page.screenshot({ path: resolve(output, 'preview-' + language + '.png'), fullPage: true })
    // Narrow layouts must keep all actions reachable without widening the whole document.
    await page.locator('.sidebar .collapse-btn').click()
    // 通过 page.setViewportSize 完成 browser-payg 此阶段的边界操作
    await page.setViewportSize({ width: 390, height: 844 })
    // 通过 workspace.getByRole('tab', { name: p.supplier, exact: true }).click 完成 browser-payg 此阶段的边界操作
    await workspace.getByRole('tab', { name: p.supplier, exact: true }).click()
    // Tabs and the shell animate their widths when navigation is collapsed and the viewport changes.
    await page.waitForTimeout(400)
    // 通过 page.screenshot 完成 browser-payg 此阶段的边界操作
    await page.screenshot({ path: resolve(output, 'mobile-' + language + '.png'), fullPage: true })
    // 记录溢出节点用于失败诊断，允许像素舍入误差但不接受整页横向滚动。
    const geometry = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth,
      overflow: [...document.querySelectorAll('body *')].filter(node => node.getClientRects().length && (node.getBoundingClientRect().right > innerWidth + 1 || node.scrollWidth > node.clientWidth + 1)).slice(0, 16).map(node => ({ tag: node.tagName, class: node.className, right: node.getBoundingClientRect().right, client: node.clientWidth, scroll: node.scrollWidth, overflow: getComputedStyle(node).overflowX })) }))
    // 核对 geometry、scroll、width 满足 browser-payg 的回归契约，失败即停止验收
    assert.ok(geometry.scroll <= geometry.width + 1, 'Unexpected horizontal page overflow: ' + JSON.stringify(geometry))
    // 流程必须实际发出预览和试算请求，再释放该语言的浏览器上下文。
    assert.ok(writes.some(row => row.path.endsWith('/import') && row.body.preview))
    // 核对 writes、some、row、path、endsWith 满足 browser-payg 的回归契约，失败即停止验收
    assert.ok(writes.some(row => row.path.endsWith('/simulate')))
    // 通过 context.close 完成 browser-payg 此阶段的边界操作
    await context.close()
  }
  // 全部语言完成后统一断言无浏览器运行错误，清理在 finally 中保证执行。
  assert.deepEqual(failures, [])
  // 通过 console.log 输出此处的诊断或检查结果
  console.log('PAYG browser checks passed: bilingual JSON/manual prices, retained dimensions, weekly/date factors, preview/publication and mobile layout.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // Always stop the synthetic server and browser, including after a failed locator or assertion.
  await browser.close(); await new Promise(done => server.close(done))
}

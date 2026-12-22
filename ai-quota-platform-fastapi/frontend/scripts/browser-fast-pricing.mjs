/** Real browser regression for draft-only pricing imports and tier-policy editing. All API calls are isolated fixtures. */
import assert from 'node:assert/strict'
// 复用 node:http 的正式接口，避免在本模块复制其实现
import { createServer } from 'node:http'
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { readFile } from 'node:fs/promises'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { resolve, extname } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { pathToFileURL } from 'node:url'
// 经 import 准备 { chromium }，供后续回归核对使用
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ? pathToFileURL(process.env.PLAYWRIGHT_MODULE).href : '../../docs/flowcharts/node_modules/playwright/index.mjs')
// 经 resolve 准备 dist，供后续回归核对使用
const dist = resolve(process.env.FRONTEND_DIST || 'dist')
// 经 createServer 准备 server，供后续回归核对使用
const server = createServer(async (req, res) => { try { const path = new URL(req.url, 'http://localhost').pathname; const file = extname(path) ? resolve(dist, '.' + path) : resolve(dist, 'index.html'); assert.ok(file.startsWith(dist)); res.setHeader('Content-Type', ({ '.js': 'application/javascript', '.css': 'text/css', '.html': 'text/html' })[extname(file)] || 'application/octet-stream'); res.end(await readFile(file)) } catch { res.writeHead(404).end() } })
// 通过 Promise 完成 browser-fast-pricing 此阶段的边界操作
await new Promise(done => server.listen(0, '127.0.0.1', done))
// 保存 origin 的阶段状态，供 browser-fast-pricing 后续判断与输出使用
const origin = `http://127.0.0.1:${server.address().port}`
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}) })
// 经 browser.newContext 准备 context，供后续回归核对使用
const context = await browser.newContext({ permissions: ['clipboard-read', 'clipboard-write'] })
// 固定 user 的成员与顺序，使后续处理有明确输入范围
const user = { id: 1, username: 'fixture-owner', role: 'enterprise_owner', enterprise_id: 700, is_active: true }
// 经 ['fixture', Buffer.from(JSON.stringify({ user_id: 1, r… 准备 token，供后续回归核对使用
const token = ['fixture', Buffer.from(JSON.stringify({ user_id: 1, role: 'enterprise_owner', exp: 4102444800 })).toString('base64url'), 'local'].join('.')
// 通过 context.addInitScript 完成 browser-fast-pricing 此阶段的边界操作
await context.addInitScript(({ user, token }) => { localStorage.setItem('user', JSON.stringify(user)); localStorage.setItem('token', token); localStorage.setItem('language', 'en') }, { user, token })
// 保存 catalogStatus 的阶段状态，供 browser-fast-pricing 后续判断与输出使用；保存 publishCount 的阶段状态，供 browser-fast-pricing 后续判断与输出使用
let catalogStatus = 'draft', publishCount = 0
// 保存 modelsRequests 的阶段状态，供 browser-fast-pricing 后续判断与输出使用；固定 imports 的成员与顺序，使后续处理有明确输入范围；固定 policyWrites 的成员与顺序，使后续处…
let modelsRequests = 0, imports = [], policyWrites = [], snapshot = 'a'.repeat(64)
// 固定 changes 的成员与顺序，使后续处理有明确输入范围
const changes = [{ model: 'local-model', service_tier: 'default', dimension: 'input_tokens', outcome: 'updated', old: { price_amount: '1' }, new: { price_amount: '2' } }]
// 为 sourceRow 固定可复用的处理边界，调用时再执行函数体
const sourceRow = number => ({ provider_id: 'source', model_id: `remote/model-${number}`, name: `Model ${number}`, service_tier: 'default', currency: 'USD', prices: { input_tokens: { price: '0', unit_size: '1000000' }, output_tokens: { price: '2', unit_size: '1000000' } }, blockers: [] })
// 固定 scopedRules 的成员与顺序，使后续处理有明确输入范围
const scopedRules = [
 { id: 501, enterprise_id: 700, provider_id: 31, provider_account_id: 41, scope_type: 'account_contract', pricing_mode: 'payg', status: 'published', version_no: 3, effective_from: '2026-01-01T00:00:00Z', upstream_billing_multiplier: '0.65', payg_schedule: { timezone: 'UTC', models: [] } },
 { id: 502, enterprise_id: 700, provider_id: 31, provider_account_id: null, scope_type: 'provider_default', pricing_mode: 'payg', status: 'published', version_no: 4, effective_from: '2026-01-01T00:00:00Z', upstream_billing_multiplier: '0.9', payg_schedule: { timezone: 'UTC', models: [] } }
]
// 固定 provider 的成员与顺序，使后续处理有明确输入范围
const provider = { id: 31, enterprise_id: 700, name: 'Fixture provider', provider_type: 'openai' }
// 固定 accounts 的成员与顺序，使后续处理有明确输入范围
const accounts = [{ id: 41, account_label: 'Fixture account', provider_id: 31 }]
// 通过 context.route 完成 browser-fast-pricing 此阶段的边界操作
await context.route('**/*', async route => {
 // 经 route.request 准备 req，供后续回归核对使用；经 URL 准备 url，供后续回归核对使用
 const req = route.request(), url = new URL(req.url()); assert.equal(url.origin, origin)
 // 根据 url、pathname、startsWith 区分处理路径，只推进当前适用的逻辑
 if (!url.pathname.startsWith('/api/')) return route.continue()
 // 固定 data 的成员与顺序，使后续处理有明确输入范围
 let data = { items: [], total: 0, unread_count: 0 }
 // 经 url.pathname.replace 准备 path，供后续回归核对使用
 const path = url.pathname.replace('/api/v1', '')
 // 根据 path 区分处理路径，只推进当前适用的逻辑
 if (path === '/auth/profile') data = user
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path.includes('/branding/')) data = { display_name: 'Fixture' }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/licensing/status') data = { license_verification: 'verified', expires_at: null, user_limit_exceeded: false }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/enterprises') data = { items: [{ id: 700, name: 'Fixture enterprise' }], total: 1 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/model-collections') data = { items: [{ id: 7, code: 'local-model', display_name: 'Local model' }], total: 1 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/providers/31/configuration-workspace') data = { provider, accounts, rules: scopedRules, models: [], bindings: [], drafts: [], operations: [], products: [], product_versions: [], collections: [], aliases: [], effective_ids: { aliases: [] } }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/providers/31/configuration-workspace/drafts') data = { id: 'browser-draft', version: 1, status: 'draft', payload: req.postDataJSON().payload }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/providers/31/configuration-workspace/drafts/browser-draft/preview') data = { state_digest: 'd'.repeat(64), accounts: [], shared_models: [] }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/providers') data = { items: [provider, { id: 32, enterprise_id: 700, name: 'Other provider', provider_type: 'openai' }], total: 2 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/provider-accounts') data = { items: url.searchParams.get('provider_id') === '32' ? [] : accounts, total: url.searchParams.get('provider_id') === '32' ? 0 : 1 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/quota-eq-pricing-rules') data = { items: scopedRules.filter(rule => rule.scope_type === url.searchParams.get('scope_type') && String(rule.provider_id) === url.searchParams.get('provider_id')), total: 1 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/quota-eq-pricing-rules/501/simulate') data = { valuation: { service_tier: 'priority', pricing_rule: { id: 501, version_no: 3 }, supplier_rule_snapshot: { id: 502, version_no: 4 }, catalog_snapshot: { id: 10, version_no: 1, currency: 'USD', quota_eq_currency: 'CNY', conversion_rate: '7.1', conversion_version_id: 9, tier_price_source: 'explicit_multiplier', tier_multiplier: '2', price_explanation: { base_prices: [{ usage_dimension: 'input_tokens', price_amount: '2', unit_size: '1000000', currency: 'USD', service_tier: 'default' }], independent_tier_prices: [{ usage_dimension: 'input_tokens', price_amount: '5', unit_size: '1000000', currency: 'USD', service_tier: 'priority' }], overridden_token_prices: [{ usage_dimension: 'input_tokens', price_amount: '5', unit_size: '1000000', currency: 'USD', service_tier: 'priority' }] } }, time_factors: { label: 'peak', timezone: 'Asia/Shanghai', multipliers: { input_tokens: '1.25' } }, selected_rate_lines: [{ usage_dimension: 'input_tokens', native_unit_rate: '4', unit_size: '1000000', quantity_unit: 'token' }], upstream_billing_multiplier: '0.65', quota_eq_amount: '23.075' } }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/quota-eq-rate-catalogs/10/rates') data = { items: [{ id: 21, collection_id: 7, model_code: 'local-model', service_tier: 'default', usage_dimension: 'input_tokens', price_amount: '1', unit_size: '1000000', currency: 'USD' }], total: 1 }
 // 原价单项也经过版本预览确认；仅最后一个事务请求改变生效状态。
 else if (path === '/quota-eq-pricing-rules/publication/preview') {
   // 经 req.postDataJSON 准备 body，供后续回归核对使用
   const body = req.postDataJSON(); assert.equal(body.catalog_id, 10); assert.equal(body.rule_id, null)
   // 同步 data 的阶段状态，使后续读取反映本次处理结果
   data = { preview_key: 'reviewed-catalog', catalog: { id: 10, name: 'Catalog', version_no: 1, status: catalogStatus }, rule: null }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 } else if (path === '/quota-eq-pricing-rules/publication/publish') {
   // 经 req.postDataJSON 准备 body，供后续回归核对使用
   const body = req.postDataJSON(); assert.equal(body.catalog_id, 10); assert.equal(body.rule_id, null); assert.equal(body.preview_key, 'reviewed-catalog')
   // 推进 publishCount 的累计状态，将本轮处理计入后续判断
   publishCount++; catalogStatus = 'published'; data = { catalog: { id: 10, name: 'Catalog', version_no: 1, status: 'published' }, rule: null, published_at: '2026-10-19T10:00:00Z' }
 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/quota-eq-settings') data = { quota_eq_currency: 'CNY' }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/quota-eq-rate-catalogs') data = { items: [{ id: 10, name: 'Catalog', status: catalogStatus, version_no: 1 }], total: 1 }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/quota-eq-rate-catalogs/import') { const body = req.postDataJSON(); imports.push(body); if (!body.preview) catalogStatus = 'draft'; data = { catalog_id: 10, target: { catalog_id: 10, version: 1 }, added: 0, updated: 1, skipped: 0, items: changes } }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path.endsWith('/models-dev/providers')) data = { snapshot_id: snapshot, fetched_at: '2026-10-19T00:00:00Z', items: [{ id: 'source', name: 'Source' }, { id: 'other', name: 'Other' }] }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path.endsWith('/models-dev/models')) { modelsRequests++; assert.ok(url.searchParams.get('provider_id')); assert.equal(url.searchParams.get('page_size'), '50'); data = { snapshot_id: snapshot, fetched_at: '2026-10-19T00:00:00Z', items: [sourceRow(url.searchParams.get('page') === '2' ? 51 : 1)], total: 51 } }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path.endsWith('/models-dev/import')) { const body = req.postDataJSON(); imports.push(body); data = { preview_token: 'b'.repeat(64), blocked: false, catalog_id: 10, items: body.selections.map(item => ({ ...item, blockers: [], changes })), added: 0, updated: 1, skipped: 0 } }
 // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
 else if (path === '/management/service-tier-policy') { if (req.method() === 'PUT') policyWrites.push(req.postDataJSON()); data = { version: 1, rules: policyWrites.at(-1)?.rules || [], response_contracts: {} } }
 // 通过 route.fulfill 完成 browser-fast-pricing 此阶段的边界操作
 await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 200, data }) })
})
// 经 context.newPage 准备 page，供后续回归核对使用；固定 errors 的成员与顺序，使后续处理有明确输入范围
const page = await context.newPage(), errors = []
// 通过 page.on 完成 browser-fast-pricing 此阶段的边界操作
page.on('pageerror', error => errors.push(error.message))
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
 // 通过 page.goto 完成 browser-fast-pricing 此阶段的边界操作
 await page.goto(origin + '/quota-eq-catalogs?tab=advanced')
 // Business editing belongs to the enterprise owner; the owner scope mounts immediately.
 await page.getByRole('button', { name: 'Import JSON', exact: true }).click()
 // 经 page.getByRole 准备 json，供后续回归核对使用
 const json = page.getByRole('dialog', { name: 'Import JSON', exact: true })
 // 核对 JSON、parse、json、getByRole、name 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(JSON.parse(await json.getByRole('textbox', { name: 'JSON template', exact: true }).inputValue()).models.length, 1)
 // 经 json.getByRole 准备 input，供后续回归核对使用
 const input = json.getByRole('textbox', { name: 'JSON price document', exact: true })
 // 通过 input.fill 完成 browser-fast-pricing 此阶段的边界操作
 await input.fill('{"format_version":1,"models":[]}')
 // 通过 json.getByRole('button', { name: 'Copy template', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await json.getByRole('button', { name: 'Copy template', exact: true }).click()
 // 核对 input、inputValue 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await input.inputValue(), '{"format_version":1,"models":[]}')
 // 通过 json.locator('.workspace-toolbar .el-select').first().click 完成 browser-fast-pricing 此阶段的边界操作
 await json.locator('.workspace-toolbar .el-select').first().click()
 // 通过 page.getByRole('option', { name: 'Standard + Fast', exact: true }).cl… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('option', { name: 'Standard + Fast', exact: true }).click()
 // 经 json.getByRole('textbox', { name: 'JSON template', exa… 准备 displayed，供后续回归核对使用
 const displayed = await json.getByRole('textbox', { name: 'JSON template', exact: true }).inputValue()
 // 核对 JSON、parse、displayed、models、length 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(JSON.parse(displayed).models.length, 2)
 // 经 page.waitForEvent 准备 downloadEvent，供后续回归核对使用
 const downloadEvent = page.waitForEvent('download')
 // 通过 json.getByRole('button', { name: 'Download JSON', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await json.getByRole('button', { name: 'Download JSON', exact: true }).click()
 // 核对 readFile、downloadEvent、path 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await readFile(await (await downloadEvent).path(), 'utf8'), displayed)
 // 核对 input、inputValue 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await input.inputValue(), '{"format_version":1,"models":[]}')
 // 通过 json.getByRole('button', { name: 'Insert JSON example', exact: true }… 完成 browser-fast-pricing 此阶段的边界操作
 await json.getByRole('button', { name: 'Insert JSON example', exact: true }).click()
 // 通过 page.getByRole('button', { name: 'Cancel', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Cancel', exact: true }).click()
 // 核对 input、inputValue 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await input.inputValue(), '{"format_version":1,"models":[]}')
 // 通过 json.getByRole('button', { name: 'Validate and preview', exact: true … 完成 browser-fast-pricing 此阶段的边界操作
 await json.getByRole('button', { name: 'Validate and preview', exact: true }).click()
 // 通过 json.getByText('local-model', { exact: true }).waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await json.getByText('local-model', { exact: true }).waitFor()
 // 核对 json、getByRole、name、exact、isEnabled 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await json.getByRole('button', { name: 'Apply to catalog draft', exact: true }).isEnabled(), true)
 // 通过 input.fill 完成 browser-fast-pricing 此阶段的边界操作
 await input.fill('{"format_version":1,"models": []}')
 // 核对 json、getByRole、name、exact、isDisabled 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await json.getByRole('button', { name: 'Apply to catalog draft', exact: true }).isDisabled(), true)
 // 通过 json.getByRole('button', { name: 'Close this dialog' }).click 完成 browser-fast-pricing 此阶段的边界操作
 await json.getByRole('button', { name: 'Close this dialog' }).click()
 // 通过 page.getByRole('button', { name: 'Import from models.dev', exact: tru… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Import from models.dev', exact: true }).click()
 // 经 page.getByRole 准备 picker，供后续回归核对使用
 const picker = page.getByRole('dialog', { name: 'Import from models.dev', exact: true })
 // 核对 modelsRequests 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(modelsRequests, 0)
 // 通过 picker.locator('.filters .el-select').first().click 完成 browser-fast-pricing 此阶段的边界操作
 await picker.locator('.filters .el-select').first().click()
 // 通过 page.getByRole('option', { name: 'Source · source', exact: true }).cl… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('option', { name: 'Source · source', exact: true }).click()
 // 核对 modelsRequests 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(modelsRequests, 0)
 // 通过 picker.getByRole('button', { name: 'Query prices', exact: true }).cli… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Query prices', exact: true }).click()
 // 通过 picker.getByRole('checkbox', { name: 'remote/model-1 default', exact:… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('checkbox', { name: 'remote/model-1 default', exact: true }).waitFor({ state: 'attached' })
 // 通过 picker.getByRole('button', { name: 'Select current page', exact: true… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Select current page', exact: true }).click()
 // 通过 picker.getByRole('button', { name: 'Go to next page' }).click 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Go to next page' }).click()
 // 通过 picker.getByRole('checkbox', { name: 'remote/model-51 default', exact… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('checkbox', { name: 'remote/model-51 default', exact: true }).waitFor({ state: 'attached' })
 // 通过 picker.getByRole('button', { name: 'Select current page', exact: true… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Select current page', exact: true }).click()
 // 通过 picker.getByRole('heading', { name: 'Selected across pages: 2' }).wai… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('heading', { name: 'Selected across pages: 2' }).waitFor()
 // 通过 picker.getByRole('button', { name: 'Close this dialog' }).click 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Close this dialog' }).click()
 // 通过 picker.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await picker.waitFor({ state: 'hidden' })
 // 通过 page.getByRole('button', { name: 'Import from models.dev', exact: tru… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Import from models.dev', exact: true }).click()
 // 通过 picker.getByRole('heading', { name: 'Selected across pages: 2' }).wai… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('heading', { name: 'Selected across pages: 2' }).waitFor()
 // 核对 picker、getByRole、name、exact、isDisabled 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await picker.getByRole('button', { name: 'Apply to catalog draft', exact: true }).isDisabled(), true)
 // 通过 picker.getByRole('button', { name: 'Validate and preview', exact: tru… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Validate and preview', exact: true }).click()
 // 通过 picker.getByRole('button', { name: 'Apply to catalog draft', exact: t… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('button', { name: 'Apply to catalog draft', exact: true }).waitFor()
 // 核对 imports、at、selections、length 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(imports.at(-1).selections.length, 2)
 // Mapping edits invalidate the previously approved source/target set.
 await picker.locator('.el-table').nth(1).locator('.el-select').first().click()
 // 通过 page.getByRole('option', { name: 'Local model', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('option', { name: 'Local model', exact: true }).click()
 // 核对 picker、getByRole、name、exact、isDisabled 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await picker.getByRole('button', { name: 'Apply to catalog draft', exact: true }).isDisabled(), true)
 // 通过 picker.locator('.filters .el-select').first().click 完成 browser-fast-pricing 此阶段的边界操作
 await picker.locator('.filters .el-select').first().click()
 // 通过 page.getByRole('option', { name: 'Other · other', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('option', { name: 'Other · other', exact: true }).click()
 // 通过 picker.getByRole('heading', { name: 'Selected across pages: 0' }).wai… 完成 browser-fast-pricing 此阶段的边界操作
 await picker.getByRole('heading', { name: 'Selected across pages: 0' }).waitFor()
 // 核对 picker、getByRole、name、exact、count 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await picker.getByRole('checkbox', { name: 'remote/model-51 default', exact: true }).count(), 0)
 // 通过 page.goto 完成 browser-fast-pricing 此阶段的边界操作
 await page.goto(origin + '/model-provider-center?enterprise_id=700')
 // 通过 page.getByRole('tab', { name: 'OpenAI service-tier policy', exact: tr… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('tab', { name: 'OpenAI service-tier policy', exact: true }).click()
 // 通过 page.getByText('Full rule editor', { exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByText('Full rule editor', { exact: true }).click()
 // 通过 page.getByRole('button', { name: 'Fill example (not active until save… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Fill example (not active until saved)', exact: true }).click()
 // 通过 page.getByRole('menuitem', { name: 'Remove Fast parameter', exact: tr… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('menuitem', { name: 'Remove Fast parameter', exact: true }).click()
 // 核对 policyWrites、length 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(policyWrites.length, 0)
 // 通过 page.getByRole('button', { name: 'Add rule', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Add rule', exact: true }).click()
 // 通过 page.getByRole('button', { name: 'Move up', exact: true }).nth(1).cli… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Move up', exact: true }).nth(1).click()
 // 通过 page.getByRole('button', { name: 'Remove', exact: true }).first().cli… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Remove', exact: true }).first().click()
 // 通过 page.getByRole('button', { name: 'Save policy', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Save policy', exact: true }).click()
 // 通过 page.getByText('Policy saved', { exact: true }).waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByText('Policy saved', { exact: true }).waitFor()
 // 核对 policyWrites、rules、action 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(policyWrites[0].rules[0].action, 'filter')
 // Enter from an account: preserve account scope and load its published multiplier.
 await page.goto(origin + '/provider-configuration?enterprise_id=700&provider_id=31&account_id=41')
 // 通过 page.getByRole('button', { name: 'Original prices, multipliers and ca… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Original prices, multipliers and calendars', exact: true }).click()
 // 经 page.getByRole 准备 billing，供后续回归核对使用
 const billing = page.getByRole('dialog', { name: 'Usage-based billing', exact: true })
 // 通过 billing.getByTestId('pricing-scope').filter({ hasText: 'Fixture accou… 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByTestId('pricing-scope').filter({ hasText: 'Fixture account' }).waitFor()
 // 核对 billing、getByRole、name、exact、getAttribute 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await billing.getByRole('tab', { name: '2 · Supplier multipliers and periods', exact: true }).getAttribute('aria-selected'), 'true')
 // 核对 billing、locator、first、inputValue 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await billing.locator('input[inputmode="decimal"]').first().inputValue(), '0.65')
 // 通过 billing.screenshot 完成 browser-fast-pricing 此阶段的边界操作
 await billing.screenshot({ path: '/tmp/bustoken-account-pricing.png' })
 // 通过 billing.getByRole('button', { name: 'Preview and publish', exact: tru… 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('button', { name: 'Preview and publish', exact: true }).click()
 // 通过 billing.locator('.form-grid .el-select:visible').first().click 完成 browser-fast-pricing 此阶段的边界操作
 await billing.locator('.form-grid .el-select:visible').first().click()
 // 通过 page.getByRole('option', { name: 'Local model', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('option', { name: 'Local model', exact: true }).click()
 // 通过 billing.getByRole('button', { name: 'Calculate', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('button', { name: 'Calculate', exact: true }).click()
 // 经 billing.getByTestId 准备 explanation，供后续回归核对使用
 const explanation = billing.getByTestId('price-explanation')
 // 通过 explanation.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await explanation.waitFor()
 // 核对 explanation、innerText 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.match(await explanation.innerText(), /Explicit token tier multiplier/)
 // 核对 explanation、innerText 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.match(await explanation.innerText(), /Account 41 contract override/)
 // 核对 explanation、innerText 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.match(await explanation.innerText(), /7\.1/)
 // 核对 explanation、innerText 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.match(await explanation.innerText(), /1\.25/)
 // 核对 explanation、getByTestId、innerText 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.match(await explanation.getByTestId('overridden-prices').innerText(), /5/)
 // 通过 explanation.screenshot 完成 browser-fast-pricing 此阶段的边界操作
 await explanation.screenshot({ path: '/tmp/bustoken-price-explanation.png' })
 // 通过 billing.locator('input[inputmode="decimal"]:visible').first().fill 完成 browser-fast-pricing 此阶段的边界操作
 await billing.locator('input[inputmode="decimal"]:visible').first().fill('100')
 // 通过 explanation.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await explanation.waitFor({ state: 'detached' })
 // 通过 billing.getByRole('tab', { name: '2 · Supplier multipliers and period… 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('tab', { name: '2 · Supplier multipliers and periods', exact: true }).click()
 // 通过 billing.locator('.form-grid .el-select:visible').first().click 完成 browser-fast-pricing 此阶段的边界操作
 await billing.locator('.form-grid .el-select:visible').first().click()
 // 通过 page.getByRole('option', { name: 'Other provider', exact: true }).cli… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('option', { name: 'Other provider', exact: true }).click()
 // 通过 billing.locator('.form-grid .el-select:visible').nth(1).click 完成 browser-fast-pricing 此阶段的边界操作
 await billing.locator('.form-grid .el-select:visible').nth(1).click()
 // 核对 page、getByRole、name、exact、count 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await page.getByRole('option', { name: 'Fixture account', exact: true }).count(), 0, 'Previous provider account must not leak into the new options')
 // 通过 page.keyboard.press 完成 browser-fast-pricing 此阶段的边界操作
 await page.keyboard.press('Escape')

 // 通过 billing.getByRole('button', { name: 'Close this dialog' }).click 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('button', { name: 'Close this dialog' }).click()
 // A source account may still be selected while the explicitly chosen pricing scope is supplier-wide.
 await billing.waitFor({ state: 'hidden' })
 // 通过 page.locator('label.el-radio').filter({ hasText: 'Provider default' }… 完成 browser-fast-pricing 此阶段的边界操作
 await page.locator('label.el-radio').filter({ hasText: 'Provider default' }).click()
 // 通过 page.getByRole('button', { name: 'Original prices, multipliers and ca… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Original prices, multipliers and calendars', exact: true }).click()
 // 通过 billing.getByTestId('pricing-scope').filter({ hasText: 'Supplier defa… 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByTestId('pricing-scope').filter({ hasText: 'Supplier default (all accounts unless overridden)' }).waitFor()
 // 核对 billing、locator、first、inputValue 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await billing.locator('input[inputmode="decimal"]').first().inputValue(), '0.9')
 // 通过 billing.getByTestId('advanced-pricing-summary').waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByTestId('advanced-pricing-summary').waitFor()
 // 核对 billing、getByText、exact、isVisible、catch 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await billing.getByText('Supplier timezone', { exact: true }).isVisible().catch(() => false), false)
 // 通过 billing.screenshot 完成 browser-fast-pricing 此阶段的边界操作
 await billing.screenshot({ path: '/tmp/bustoken-advanced-pricing.png' })
 // Published originals can be edited directly; only confirmed save creates a draft.
 catalogStatus = 'published'
 // 通过 page.goto 完成 browser-fast-pricing 此阶段的边界操作
 await page.goto(origin + '/quota-eq-catalogs?tab=advanced')
 // 通过 page.getByRole('button', { name: 'Edit', exact: true }).click 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Edit', exact: true }).click()
 // 经 page.getByRole 准备 manual，供后续回归核对使用
 const manual = page.getByRole('dialog', { name: 'Edit original prices', exact: true })
 // 通过 manual.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await manual.waitFor()
 // 保存 beforeManual 的阶段状态，供 browser-fast-pricing 后续判断与输出使用
 const beforeManual = imports.length
 // 通过 manual.locator('input[inputmode="decimal"]').first().fill 完成 browser-fast-pricing 此阶段的边界操作
 await manual.locator('input[inputmode="decimal"]').first().fill('3')
 // 通过 manual.getByRole('button', { name: 'Validate and preview', exact: tru… 完成 browser-fast-pricing 此阶段的边界操作
 await manual.getByRole('button', { name: 'Validate and preview', exact: true }).click()
 // 核对 imports、at、preview 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(imports.at(-1).preview, true)
 // 核对 imports、at、catalog_id 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(imports.at(-1).catalog_id, null)
 // 核对 catalogStatus 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(catalogStatus, 'published')
 // 通过 manual.getByRole('button', { name: 'Save to draft', exact: true }).cl… 完成 browser-fast-pricing 此阶段的边界操作
 await manual.getByRole('button', { name: 'Save to draft', exact: true }).click()
 // 通过 manual.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await manual.waitFor({ state: 'hidden' })
 // 核对 imports、length 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(imports.length, beforeManual + 2)
 // 核对 imports、at、preview 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(imports.at(-1).preview, false)
 // 核对 imports、at、expected_target 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.deepEqual(imports.at(-1).expected_target, { catalog_id: 10, version: 1 })
 // 核对 catalogStatus 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(catalogStatus, 'draft')
 // 核对 publishCount 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(publishCount, 0)
 // 通过 page.getByTestId('latest-price-changes').waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByTestId('latest-price-changes').waitFor()
 // 通过 page.getByTestId('latest-price-changes').screenshot 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByTestId('latest-price-changes').screenshot({ path: '/tmp/bustoken-auto-draft-review.png' })
 // A separate publication invalidates an already accepted outer preview immediately.
 await page.goto(origin + '/provider-configuration?enterprise_id=700&provider_id=31&account_id=41')
 // 通过 page.getByRole('button', { name: 'Preview changes', exact: true }).cl… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Preview changes', exact: true }).click()
 // 通过 page.waitForFunction 完成 browser-fast-pricing 此阶段的边界操作
 await page.waitForFunction(() => [...document.querySelectorAll('button')].some(button => button.textContent.trim() === 'Apply this preview' && !button.disabled))
 // 通过 page.getByRole('button', { name: 'Original prices, multipliers and ca… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Original prices, multipliers and calendars', exact: true }).click()
 // 通过 billing.getByRole('tab', { name: '1 · Model original prices', exact: … 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('tab', { name: '1 · Model original prices', exact: true }).click()
 // 通过 billing.getByRole('button', { name: 'Publish original prices', exact:… 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('button', { name: 'Publish original prices', exact: true }).click()
 // 打开确认不能发布；必须核对所选原价后点击最终确认，再使外层预览失效。
 const confirmation = page.getByRole('dialog', { name: 'Confirm publication', exact: true })
 // 通过 confirmation.getByTestId('publication-selection').waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await confirmation.getByTestId('publication-selection').waitFor()
 // 核对 publishCount 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(publishCount, 0)
 // 通过 confirmation.getByRole('button', { name: 'Confirm publication', exact… 完成 browser-fast-pricing 此阶段的边界操作
 await confirmation.getByRole('button', { name: 'Confirm publication', exact: true }).click()
 // 通过 confirmation.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await confirmation.waitFor({ state: 'hidden' })
 // 通过 billing.getByTestId('publication-results').filter({ hasText: 'Publish… 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByTestId('publication-results').filter({ hasText: 'Published v1' }).waitFor()
 // 核对 publishCount 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(publishCount, 1)
 // 通过 billing.getByRole('button', { name: 'Close this dialog' }).click 完成 browser-fast-pricing 此阶段的边界操作
 await billing.getByRole('button', { name: 'Close this dialog' }).click()
 // 通过 billing.waitFor 完成 browser-fast-pricing 此阶段的边界操作
 await billing.waitFor({ state: 'hidden' })
 // 通过 page.getByRole('button', { name: 'Use latest prices without republish… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Use latest prices without republishing', exact: true }).waitFor()
 // 核对 page、getByRole、name、exact、isDisabled 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await page.getByRole('button', { name: 'Apply this preview', exact: true }).isDisabled(), true)
 // 通过 page.screenshot 完成 browser-fast-pricing 此阶段的边界操作
 await page.screenshot({ path: '/tmp/bustoken-stale-price-preview.png', fullPage: true })
 // 通过 page.getByRole('button', { name: 'Use latest prices without republish… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Use latest prices without republishing', exact: true }).click()
 // 通过 page.getByRole('button', { name: 'Use latest prices without republish… 完成 browser-fast-pricing 此阶段的边界操作
 await page.getByRole('button', { name: 'Use latest prices without republishing', exact: true }).waitFor({ state: 'detached' })
 // 核对 page、getByRole、name、exact、isDisabled 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.equal(await page.getByRole('button', { name: 'Apply this preview', exact: true }).isDisabled(), true)
 // 核对 errors 满足 browser-fast-pricing 的回归契约，失败即停止验收
 assert.deepEqual(errors, [])
 // 通过 console.log 输出此处的诊断或检查结果
 console.log('Fast pricing browser passed: initial template, protected clipboard/input, item diff, stale preview, provider gate, server pagination, cross-page selection, mapping invalidation, provider reset, explicit policy save, account/supplier scope isolation, effective pricing evidence, stale simulation clearing, automatic reviewed drafts, target-version binding, import restoration, advanced summaries and external-publication preview invalidation.')
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally { await context.close(); await browser.close(); await new Promise(done => server.close(done)) }

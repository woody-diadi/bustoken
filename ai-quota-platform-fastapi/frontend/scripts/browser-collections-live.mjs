/** Live browser acceptance requires the isolated collection_database fixture and actual app server. No API interception. */
import { createRequire } from 'node:module'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 经 createRequire 准备 require，供后续回归核对使用
const require = createRequire(import.meta.url)
// 经 resolve 准备 root，供后续回归核对使用
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// 经 require 准备 { chromium }，供后续回归核对使用
const { chromium } = require(require.resolve('playwright', { paths: [process.env.BROWSER_NODE_MODULES || resolve(root, '../docs/flowcharts'), root] }))
// 复用 node:fs/promises 的正式接口，避免在本模块复制其实现
import { mkdir, writeFile, readFile } from 'node:fs/promises'
// 复用 node:assert/strict 的正式接口，避免在本模块复制其实现
import assert from 'node:assert/strict'
// 保存 base 的阶段状态，供 browser-collections-live 后续判断与输出使用；保存 out 的阶段状态，供 browser-collections-live 后续判断与输出使用
const base = process.env.BROWSER_BASE_URL || 'http://127.0.0.1:18080', out = process.env.BROWSER_OUTPUT || resolve(root, '../var/collections-live-browser')
// 保存 password 的阶段状态，供 browser-collections-live 后续判断与输出使用
const password = process.env.BROWSER_TEST_PASSWORD
// 核对 password 满足 browser-collections-live 的回归契约，失败即停止验收
assert.ok(password, 'Set BROWSER_TEST_PASSWORD for the isolated synthetic accounts')
// 通过 mkdir 完成 browser-collections-live 此阶段的边界操作
await mkdir(out,{recursive:true})
// 经 chromium.launch 准备 browser，供后续回归核对使用
const browser=await chromium.launch({headless:true,...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {})})
// 固定 failures 的成员与顺序，使后续处理有明确输入范围；固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 summary 的成员与顺序，使后续处理有明确输入范围
const failures=[], calls=[], summary=[]
// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
 // 经 browser.newContext 准备 context，供后续回归核对使用
 const context=await browser.newContext({viewport:{width:1440,height:1000}})
 // 通过 context.addInitScript 完成 browser-collections-live 此阶段的边界操作
 await context.addInitScript(()=>localStorage.setItem('language','en'))
 // 经 context.newPage 准备 page，供后续回归核对使用
 const page=await context.newPage();page.on('pageerror',e=>failures.push(e.message))
 // 通过 page.on 完成 browser-collections-live 此阶段的边界操作
 page.on('console',msg=>{if(msg.type()==='error'){console.log('CONSOLE',msg.text().slice(0,500));if(/TypeError|ReferenceError|SyntaxError/.test(msg.text()))failures.push(msg.text())}})
 // 通过 page.on 完成 browser-collections-live 此阶段的边界操作
 page.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)calls.push({path:new URL(r.url()).pathname,status:r.status()})})
 // 通过 page.goto 完成 browser-collections-live 此阶段的边界操作
 await page.goto(base+'/login'); await page.locator('input[type=text]').fill(process.env.BROWSER_OWNER_USERNAME || 'collection-owner-x');await page.locator('input[type=password]').fill(password);await page.locator('.login-button').click();await page.waitForURL(url=>!url.pathname.includes('login'))
 // 保存 sourcePattern 的阶段状态，供 browser-collections-live 后续判断与输出使用；保存 poolLabel 的阶段状态，供 browser-collections-live 后续判断与输出使用
 let sourcePattern=process.env.BROWSER_SOURCE_PATTERN ? new RegExp(process.env.BROWSER_SOURCE_PATTERN) : /account-0.*sol/, poolLabel=process.env.BROWSER_POOL_LABEL || 'Pool 0'
 // 经 Number 准备 enterpriseId，供后续回归核对使用
 const enterpriseId=Number(process.env.BROWSER_ENTERPRISE_ID || 7101)
 // 根据 process、env、BROWSER_EMPTY_SUPPLY 区分处理路径，只推进当前适用的逻辑
 if(process.env.BROWSER_EMPTY_SUPPLY==='1') {
  // 通过 page.goto 完成 browser-collections-live 此阶段的边界操作
  await page.goto(base+'/supply');await page.locator('.language-switcher').click();await page.getByRole('menuitem',{name:'English',exact:true}).click()
  // 经 Date.now 准备 suffix，供后续回归核对使用；保存 providerName 的阶段状态，供 browser-collections-live 后续判断与输出使用；保存 accountName 的阶段状态，供 …
  const suffix=Date.now(), providerName='Browser Provider '+suffix, accountName='Browser Account '+suffix
  // 通过 page.getByRole('tab',{name:'Providers',exact:true}).click 完成 browser-collections-live 此阶段的边界操作
  await page.getByRole('tab',{name:'Providers',exact:true}).click();await page.getByRole('button',{name:'New Provider',exact:true}).click()
  // 经 page.getByRole 准备 d，供后续回归核对使用
  let d=page.getByRole('dialog');await d.getByText('Generic Protocol',{exact:true}).click()
  // 通过 d.getByLabel('Name',{exact:true}).fill 完成 browser-collections-live 此阶段的边界操作
  await d.getByLabel('Name',{exact:true}).fill(providerName);await d.getByLabel('Code',{exact:true}).fill('browser-'+suffix);await d.getByLabel('API Base URL',{exact:true}).fill(process.env.BROWSER_UPSTREAM_URL || 'http://127.0.0.1:18081/v1')
  // 经 page.waitForResponse 准备 pending，供后续回归核对使用
  let pending=page.waitForResponse(r=>r.url().endsWith('/providers')&&r.request().method()==='POST')
  // 通过 d.getByRole('button',{name:'Save',exact:true}).click 完成 browser-collections-live 此阶段的边界操作
  await d.getByRole('button',{name:'Save',exact:true}).click();let res=await pending;let body=await res.json();assert.ok(res.ok(),JSON.stringify(body));const provider=body.data
  // 通过 d.waitFor 完成 browser-collections-live 此阶段的边界操作
  await d.waitFor({state:'hidden'});await page.getByRole('tab',{name:'Provider Accounts',exact:true}).click();await page.getByRole('button',{name:'New Account',exact:true}).click()
  // 同步 d 的阶段状态，使后续读取反映本次处理结果
  d=page.getByRole('dialog');const select=async(label,option)=>{const field=d.getByLabel(label,{exact:true});await field.focus();await field.press('ArrowDown');await page.getByRole('option',{name:option,exact:true}).click()}
  // 通过 select 完成 browser-collections-live 此阶段的边界操作
  await select('Provider',providerName);await d.getByLabel('Account Label',{exact:true}).fill(accountName);await select('Availability Mode','Unlimited');await select('Authentication','No Credentials')
  // 同步 pending 的阶段状态，使后续读取反映本次处理结果
  pending=page.waitForResponse(r=>r.url().endsWith('/provider-accounts')&&r.request().method()==='POST');await d.getByRole('button',{name:'Save',exact:true}).click();res=await pending;body=await res.json();assert.ok(res.ok(),JSON.stringify(body));const account=body.data
  // 通过 d.waitFor 完成 browser-collections-live 此阶段的边界操作
  await d.waitFor({state:'hidden'});await page.waitForTimeout(300);await page.screenshot({path:out+'/en-created-supply.png',fullPage:true,animations:'disabled'})
  // 通过 page.goto 完成 browser-collections-live 此阶段的边界操作
  await page.goto(base+`/provider-configuration?enterprise_id=${enterpriseId}&provider_id=${provider.id}&account_id=${account.id}`)
  // 经 page.waitForResponse 准备 discovered，供后续回归核对使用
  const discovered=page.waitForResponse(r=>r.url().endsWith('/provider-models/sync'));await page.getByRole('button',{name:'Discover account models',exact:true}).click();const discoveredResponse=await discovered;assert.ok(discoveredResponse.ok(),await discoveredResponse.text())
  // 通过 page.waitForFunction 完成 browser-collections-live 此阶段的边界操作
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('input')).some(i=>i.value==='sol'))
  // 经 page.locator('input').filter 准备 remoteInput，供后续回归核对使用
  const remoteInput=page.locator('input').filter({visible:true});let found
  // 逐项处理 remoteInput、all，限定本轮处理的输入范围
  for(const el of await remoteInput.all())if(await el.inputValue()==='sol'){found=el;break}
  // 核对 found 满足 browser-collections-live 的回归契约，失败即停止验收
  assert.ok(found,'discovered sol must be present');const modelRow=found.locator('xpath=ancestor::tr');const switches=modelRow.getByRole('switch');if(await switches.nth(1).getAttribute('aria-checked')!=='true')await modelRow.locator('.el-switch').nth(1).click()
  // 根据 modelRow、getByRole、isChecked 区分处理路径，只推进当前适用的逻辑
  if(!(await modelRow.getByRole('checkbox').isChecked()))await modelRow.locator('.el-checkbox').click()
  // 通过 page.getByRole('button',{name:'Preview changes',exact:true}).click 完成 browser-collections-live 此阶段的边界操作
  await page.getByRole('button',{name:'Preview changes',exact:true}).click();const applied=page.waitForResponse(r=>r.url().endsWith('/apply')&&r.request().method()==='POST');await page.getByRole('button',{name:'Apply this preview',exact:true}).click();const applyResponse=await applied;assert.ok(applyResponse.ok(),await applyResponse.text());
  // 通过 page.waitForTimeout 完成 browser-collections-live 此阶段的边界操作
  await page.waitForTimeout(300);await page.screenshot({path:out+'/en-discovered-confirmed.png',fullPage:true,animations:'disabled'})
  // 同步 sourcePattern 的阶段状态，使后续读取反映本次处理结果
  sourcePattern=new RegExp(accountName+'.*sol')
  // Collection selection below identifies the explicitly created provider's default pool.
  poolLabel=new RegExp(providerName)
  // 经 summary.push 累积本轮成员，让后续处理使用完整列表
  summary.push({freshSupplyCreated:true,controlledLoopbackDiscovery:true,provider_id:provider.id,account_id:account.id,discovery:'actual TCP models endpoint'})
 }
 // 通过 page.goto 完成 browser-collections-live 此阶段的边界操作
 await page.goto(base+'/quota-eq-catalogs'); await page.getByRole('button',{name:/Create collection|创建模型集合/}).waitFor()
 // 通过 page.locator('.language-switcher').click 完成 browser-collections-live 此阶段的边界操作
 await page.locator('.language-switcher').click();await page.getByRole('menuitem',{name:'English',exact:true}).click()
 // 保存 c 的阶段状态，供 browser-collections-live 后续判断与输出使用
 const c=JSON.parse(await readFile(root+'/src/locales/en/workspace.json','utf8')).collections
 // 通过 page.getByRole('button',{name:c.create,exact:true}).click 完成 browser-collections-live 此阶段的边界操作
 await page.getByRole('button',{name:c.create,exact:true}).click()
 // 经 page.getByRole 准备 dialog，供后续回归核对使用
 const dialog=page.getByRole('dialog',{name:c.title,exact:true});const displayName='Browser Explicit Sol '+Date.now();await dialog.getByLabel(c.name,{exact:true}).fill(displayName)
 // 经 dialog.getByLabel 准备 aliases，供后续回归核对使用；保存 alias 的阶段状态，供 browser-collections-live 后续判断与输出使用
 const aliases=dialog.getByLabel(c.aliases,{exact:true}), alias='browser-sol-'+Date.now();await aliases.fill(alias);await page.getByRole('option',{name:alias,exact:true}).click();await aliases.press('Escape')
 // 经 dialog.getByLabel 准备 sources，供后续回归核对使用
 const sources=dialog.getByLabel(c.sources,{exact:true});await sources.focus();await sources.press('ArrowDown');await page.getByRole('option',{name:sourcePattern}).first().click();await sources.press('Escape')
 // 经 dialog.getByLabel 准备 currency，供后续回归核对使用
 const currency=dialog.getByLabel(c.currency,{exact:true});await currency.focus();await currency.press('ArrowDown');await page.getByRole('option',{name:'CNY',exact:true}).click();
 // 通过 dialog.getByRole('button',{name:c.addTarget,exact:true}).click 完成 browser-collections-live 此阶段的边界操作
 await dialog.getByRole('button',{name:c.addTarget,exact:true}).click();const poolInput=dialog.getByRole('combobox',{name:c.pool,exact:true});await poolInput.focus();await poolInput.press('ArrowDown');await page.waitForTimeout(300);await page.getByRole('option',{name:poolLabel,exact:true}).click()
 // 通过 dialog.locator('.el-checkbox').filter({hasText:c.enable}).click 完成 browser-collections-live 此阶段的边界操作
 await dialog.locator('.el-checkbox').filter({hasText:c.enable}).click();assert.equal(await dialog.getByRole('checkbox',{name:c.enable,exact:true}).isChecked(),true)
 // 通过 page.waitForTimeout 完成 browser-collections-live 此阶段的边界操作
 await page.waitForTimeout(300);await page.screenshot({path:out+'/en-owner-review.png',fullPage:true,animations:'disabled'})
 // 经 page.waitForResponse 准备 response，供后续回归核对使用
 const response=page.waitForResponse(r=>r.url().endsWith('/model-collections')&&r.request().method()==='POST')
 // 通过 dialog.getByRole('button',{name:c.save,exact:true}).click 完成 browser-collections-live 此阶段的边界操作
 await dialog.getByRole('button',{name:c.save,exact:true}).click();await page.locator('.el-message-box').getByRole('button').last().click()
 // 保存 saved 的阶段状态，供 browser-collections-live 后续判断与输出使用
 const saved=await response; const payload=await saved.json(); assert.equal(saved.status(),200,JSON.stringify(payload));assert.equal(payload.data.status,'active');assert.equal(Number(payload.data.price_plan.prices.cache_read_tokens.price),0)
 // 通过 dialog.waitFor 完成 browser-collections-live 此阶段的边界操作
 await dialog.waitFor({state:'hidden'});await page.getByRole('cell',{name:displayName,exact:true}).waitFor()
 // 通过 page.waitForTimeout 完成 browser-collections-live 此阶段的边界操作
 await page.waitForTimeout(300);await page.screenshot({path:out+'/en-owner-saved.png',fullPage:true,animations:'disabled'})
 // 通过 page.setViewportSize 完成 browser-collections-live 此阶段的边界操作
 await page.setViewportSize({width:390,height:844});await page.locator('.language-switcher').click();const languageSaved=page.waitForResponse(r=>r.url().endsWith('/user/language')&&r.request().method()==='PUT');await page.getByRole('menuitem',{name:'中文',exact:true}).click();await languageSaved;await page.reload();await page.getByRole('cell',{name:displayName,exact:true}).waitFor();await page.waitForTimeout(300);await page.screenshot({path:out+'/zh-owner-mobile.png',fullPage:true,animations:'disabled'})
 // 经 summary.push 累积本轮成员，让后续处理使用完整列表
 summary.push({role:'enterprise_owner',login:true,collection_id:payload.data.id,enabled:true,free_cache:true,explicit_bindings:payload.data.sources.length,explicit_targets:payload.data.route_targets.length,desktop:'en',mobile:'zh-CN'})
 // 通过 console.log 输出此处的诊断或检查结果
 console.log('OWNER_PASS',JSON.stringify(summary))
 // 通过 context.close 完成 browser-collections-live 此阶段的边界操作
 await context.close()
 // 经 browser.newContext 准备 adminContext，供后续回归核对使用
 const adminContext=await browser.newContext({viewport:{width:1440,height:1000}})
 // 通过 adminContext.addInitScript 完成 browser-collections-live 此阶段的边界操作
 await adminContext.addInitScript(()=>localStorage.setItem('language','en'))
 // 经 adminContext.newPage 准备 adminPage，供后续回归核对使用
 const adminPage=await adminContext.newPage();adminPage.on('pageerror',e=>failures.push(e.message))
 // 固定 adminWrites 的成员与顺序，使后续处理有明确输入范围
 const adminWrites=[];adminPage.on('request',r=>{if(r.url().includes('/api/')&&!['GET','HEAD'].includes(r.method())&&!r.url().includes('/auth/login')&&!r.url().includes('/user/language'))adminWrites.push(new URL(r.url()).pathname)})
 // 通过 adminPage.goto 完成 browser-collections-live 此阶段的边界操作
 await adminPage.goto(base+'/login');await adminPage.locator('input[type=text]').fill(process.env.BROWSER_ADMIN_USERNAME || 'collection-platform-admin');await adminPage.locator('input[type=password]').fill(password);await adminPage.locator('.login-button').click();await adminPage.waitForURL(url=>!url.pathname.includes('login'))
 // 通过 adminPage.goto 完成 browser-collections-live 此阶段的边界操作
 await adminPage.goto(base+`/quota-eq-catalogs?enterprise_id=${enterpriseId}`);await adminPage.locator('.language-switcher').click();await adminPage.getByRole('menuitem',{name:'English',exact:true}).click()
 // 通过 adminPage.getByText(c.readOnly,{exact:true}).waitFor 完成 browser-collections-live 此阶段的边界操作
 await adminPage.getByText(c.readOnly,{exact:true}).waitFor();assert.equal(await adminPage.getByRole('button',{name:c.create,exact:true}).count(),0)
 // 通过 adminPage.getByRole('cell',{name:displayName,exact:true}).first().wai… 完成 browser-collections-live 此阶段的边界操作
 await adminPage.getByRole('cell',{name:displayName,exact:true}).first().waitFor();await adminPage.waitForTimeout(300);await adminPage.screenshot({path:out+'/en-admin-readonly.png',fullPage:true,animations:'disabled'})
 // 核对 adminWrites 满足 browser-collections-live 的回归契约，失败即停止验收
 assert.deepEqual(adminWrites,[]);const forbidden=await adminPage.evaluate(async enterprise_id=>{const r=await fetch('/api/v1/model-collections',{method:'POST',headers:{'Content-Type':'application/json','X-Operation-Comment':'Isolated readonly boundary verification',Authorization:'Bearer '+localStorage.getItem('token')},body:JSON.stringify({enterprise_id,display_name:'Forbidden admin write'})});return r.status},enterpriseId);assert.equal(forbidden,403);summary.push({role:'admin',login:true,readOnly:true,enterpriseContext:enterpriseId,businessWrites:0,directWriteStatus:forbidden})
 // 通过 adminContext.close 完成 browser-collections-live 此阶段的边界操作
 await adminContext.close();assert.deepEqual(failures,[]);console.log('ACTUAL_BROWSER_PASS',JSON.stringify(summary))
 // 通过 writeFile 完成 browser-collections-live 此阶段的边界操作
 await writeFile(out+'/actual-browser-result.json',JSON.stringify({summary,failures,calls},null,2))
// 无论受保护步骤成功或失败，均在此完成最终收尾
}finally{await browser.close()}

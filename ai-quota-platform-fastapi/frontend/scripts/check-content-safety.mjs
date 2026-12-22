/** 检查内容安全控制中心的页面、接口、权限和 locale 契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const page = fs.readFileSync('src/views/platform/ContentSafetyOperations.vue', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const credentialSave = page.slice(page.indexOf('async function saveCredential'), page.indexOf('function addDetectionRule'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const api = fs.readFileSync('src/api/contentSafety.js', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const navigation = fs.readFileSync('src/router/navigation.js', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const domainSchemas = fs.readFileSync('src/views/platform/domainManagementSchemas.js', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const recordSchemas = fs.readFileSync('src/views/platform/recordQuerySchemas.js', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const managementApi = fs.readFileSync('../app/domains/management_api.py', 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zh = JSON.parse(fs.readFileSync('src/locales/zh-CN/content_safety.json', 'utf8'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const en = JSON.parse(fs.readFileSync('src/locales/en/content_safety.json', 'utf8'))

// 遍历当前集合，逐项更新页面状态或输出。
for (const path of [
  '/content-safety/workspace',
  '/content-safety/publish',
  '/content-safety/rollback',
  '/content-safety/previews/text',
  '/content-safety/previews/files',
  '/content-safety/events',
  '/content-safety/statistics',
  '/content-safety/providers/',
  '/content-safety/cache-refreshes'
]) assert.ok(api.includes(path), `missing content safety API path: ${path}`)

// 遍历当前集合，逐项更新页面状态或输出。
for (const capability of [
  'saveDraft',
  'publishDraft',
  'rollback',
  'runTextPreview',
  'runFilePreview',
  'loadEvents',
  'loadStatistics',
  'diagnose',
  'saveCredential',
  'refreshCache'
]) assert.ok(page.includes(capability), `missing content safety page capability: ${capability}`)
// 核对 page 满足 check-content-safety 的回归契约，失败即停止验收
assert.match(page, /:error="row\.api_key_error"/, 'credential API key must expose an inline validation error')
// 核对 credentialSave 满足 check-content-safety 的回归契约，失败即停止验收
assert.match(credentialSave, /if \(!apiKey\)/, 'empty credential API keys must be rejected by the frontend')
// 核对 credentialSave、indexOf 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(credentialSave.indexOf('if (!apiKey)') < credentialSave.indexOf('contentSafety.updateProviderCredential'), 'credential validation must run before the API request')

// 当前只提供输入检测；历史输出事件过滤仍可使用。
assert.ok(!page.includes('v-model="workspace.policy.output_validation_enabled"'))
// 核对 page、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(!page.includes('v-model="workspace.policy.stream_validation_mode"'))
// 核对 page、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(!page.includes('<el-radio-button value="output">'))
// 核对 page、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(page.includes("t('contentSafety.outputDeferred')"))
// 核对 page 满足 check-content-safety 的回归契约，失败即停止验收
assert.match(page, /useLicensingCapabilities/)
// 核对 page 满足 check-content-safety 的回归契约，失败即停止验收
assert.match(page, /security\.content_safety/)
// 核对 page 满足 check-content-safety 的回归契约，失败即停止验收
assert.match(page, /<fieldset class="license-editor" :disabled="auth\.isAdmin \|\| !contentSafetyAllowed">/)
// 核对 page 满足 check-content-safety 的回归契约，失败即停止验收
assert.match(page, /licenseGate\.reason\('security\.content_safety'\)/)
// 核对 page、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(page.includes('v-model="eventFilters.stage"'))

// 遍历当前集合，逐项更新页面状态或输出。
for (const component of ['LazyRemoteSelect', 'NumericInput', 'enterpriseLookup', 'lookupLoaders.accountPools', 'lookupLoaders.modelCollections']) {
  // 核对 page、includes、component 满足 check-content-safety 的回归契约，失败即停止验收
  assert.ok(page.includes(component), `missing standardized content safety form control: ${component}`)
}
// 核对 page、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(!page.includes('<el-input-number'), 'content safety page must use shared select and numeric input controls')

// 核对 navigation、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(navigation.includes("path: '/content-safety'"))
// 核对 navigation、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(navigation.includes("name: 'ContentSafetyOperations'"))
// 遍历当前集合，逐项更新页面状态或输出。
for (const legacy of ['content-safety-policies', 'content-detection-rules', 'masking-rules', 'cel-rules', 'content-safety-providers']) {
  // 核对 domainSchemas、includes、legacy 满足 check-content-safety 的回归契约，失败即停止验收
  assert.ok(!domainSchemas.includes(legacy), `legacy domain management entry remains: ${legacy}`)
  // 核对 managementApi、includes、legacy 满足 check-content-safety 的回归契约，失败即停止验收
  assert.ok(!managementApi.includes(`"${legacy}": Resource`), `legacy management API resource remains: ${legacy}`)
}
// 核对 recordSchemas、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(!recordSchemas.includes('content-validation-events'))
// 核对 managementApi、includes 满足 check-content-safety 的回归契约，失败即停止验收
assert.ok(!managementApi.includes('"content-validation-events": RecordQuerySpec'))
// 核对 Object、keys、zh、contentSafety、sort 满足 check-content-safety 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.contentSafety).sort(), Object.keys(en.contentSafety).sort())
// 核对 Object、keys、zh、contentSafety、tabs 满足 check-content-safety 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.contentSafety.tabs).sort(), Object.keys(en.contentSafety.tabs).sort())
// 核对 Object、keys、zh、contentSafety、fields 满足 check-content-safety 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.contentSafety.fields).sort(), Object.keys(en.contentSafety.fields).sort())
// 核对 Object、keys、zh、contentSafety、columns 满足 check-content-safety 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.contentSafety.columns).sort(), Object.keys(en.contentSafety.columns).sort())
// 核对 Object、keys、zh、contentSafety、audit 满足 check-content-safety 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh.contentSafety.audit).sort(), Object.keys(en.contentSafety.audit).sort())

// 通过 console.log 输出此处的诊断或检查结果
console.log('Content safety control center, API, locale, and legacy cleanup checks passed.')

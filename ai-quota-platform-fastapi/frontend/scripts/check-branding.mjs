/** 检查企业品牌运行时配置、资源和双语文案契约。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import path from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'

// 初始化或更新当前状态，供后续渲染和交互使用。
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
/** 读取品牌检查需要比对的前端源码文件。 */
const read = (relative) => fs.readFileSync(path.join(root, relative), 'utf8')

// 初始化或更新当前状态，供后续渲染和交互使用。
const api = read('src/api/branding.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const store = read('src/stores/branding.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const login = read('src/views/core/Login.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const sidebar = read('src/layouts/Sidebar.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const app = read('src/App.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const router = read('src/router/index.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const editor = read('src/components/BrandEditor.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const platform = read('src/views/platform/DomainManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const organization = read('src/views/governance/OrganizationManagement.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const zh = JSON.parse(read('src/locales/zh-CN/brand.json')).brand
// 初始化或更新当前状态，供后续渲染和交互使用。
const en = JSON.parse(read('src/locales/en/brand.json')).brand

// 遍历当前集合，逐项更新页面状态或输出。
for (const endpoint of [
  '/public/branding', '/branding/current', '/enterprise/branding',
  '/platform/branding', '/brand-domains'
]) assert.ok(api.includes(endpoint), `missing branding API: ${endpoint}`)

// 遍历当前集合，逐项更新页面状态或输出。
for (const token of ['loadAnonymousBrand', 'loadAuthenticatedBrand', 'loadSsoBrand', 'updateFavicon', 'applyCssVariables']) {
  // 根据当前状态选择对应的界面或交互分支。
  if (token === 'applyCssVariables') assert.match(store, /style\.setProperty/)
  // 根据当前状态选择对应的界面或交互分支。
  else assert.ok(store.includes(token), `branding store missing ${token}`)
}

// 核对 login 满足 check-branding 的回归契约，失败即停止验收
assert.match(login, /brand\.logo_url/)
// 核对 login 满足 check-branding 的回归契约，失败即停止验收
assert.match(login, /login_background_url/)
// 核对 login 满足 check-branding 的回归契约，失败即停止验收
assert.match(login, /brand\.copyright_text/)
// 核对 sidebar 满足 check-branding 的回归契约，失败即停止验收
assert.match(sidebar, /brand\.display_name/)
// 核对 app 满足 check-branding 的回归契约，失败即停止验收
assert.match(app, /useBrandingStore/)
// 核对 router 满足 check-branding 的回归契约，失败即停止验收
assert.match(router, /login\/:brand_slug/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /saveDraft/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /publish/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /rollback/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /restoreDefault/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /branding\.customization/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /useLicensingCapabilities/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /:disabled="!brandingAllowed"/)
// 核对 editor 满足 check-branding 的回归契约，失败即停止验收
assert.match(editor, /verifier_proof/)
// 核对 platform 满足 check-branding 的回归契约，失败即停止验收
assert.match(platform, /BrandEditor/)
// 核对 platform 满足 check-branding 的回归契约，失败即停止验收
assert.match(platform, /integrations\.sso/)
// 核对 platform 满足 check-branding 的回归契约，失败即停止验收
assert.match(platform, /integrations\.oa_offboarding/)
// 核对 platform 满足 check-branding 的回归契约，失败即停止验收
assert.match(platform, /resourceWriteAllowed/)
// 核对 platform 满足 check-branding 的回归契约，失败即停止验收
assert.match(platform, /editingResourceSnapshot/)
// 核对 platform 满足 check-branding 的回归契约，失败即停止验收
assert.match(platform, /deactivateOnly/)
// 核对 organization 满足 check-branding 的回归契约，失败即停止验收
assert.match(organization, /BrandEditor/)
// 核对 router、includes 满足 check-branding 的回归契约，失败即停止验收
assert.ok(!router.includes('/brand-settings'), 'legacy brand settings route must not return')
// 核对 api、includes 满足 check-branding 的回归契约，失败即停止验收
assert.ok(!api.includes("'/enterprise/brand'"), 'legacy enterprise brand API must not return')
// 核对 zh、logoHint、includes 满足 check-branding 的回归契约，失败即停止验收
assert.ok(zh.logoHint.includes('禁止 SVG'), 'Chinese upload hint must explicitly reject SVG')
// 核对 en、logoHint 满足 check-branding 的回归契约，失败即停止验收
assert.match(en.logoHint, /SVG is rejected/)
// 核对 Object、keys、zh、sort 满足 check-branding 的回归契约，失败即停止验收
assert.deepEqual(Object.keys(zh).sort(), Object.keys(en).sort(), 'brand locale keys must remain symmetric')

// 通过 console.log 输出此处的诊断或检查结果
console.log('Branding smoke passed: runtime application, embedded editors, safe assets, slug/SSO resolution, and symmetric locales.')

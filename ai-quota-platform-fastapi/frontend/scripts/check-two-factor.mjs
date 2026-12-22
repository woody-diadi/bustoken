/** Execute real auth-store and Vue setup code at the two-factor security boundaries. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse } from '@vue/compiler-sfc'
// 复用 pinia 的正式接口，避免在本模块复制其实现
import { createPinia, defineStore, setActivePinia } from 'pinia'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, effectScope, nextTick, reactive, ref } from 'vue'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const read = name => readFileSync(new URL(name, import.meta.url), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const storage = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const localStorage = { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key) }
// 初始化或更新当前状态，供后续渲染和交互使用。
let loginResult = { code: 200, data: { two_factor_required: true, challenge_token: 'temporary-test-challenge' } }
// 初始化或更新当前状态，供后续渲染和交互使用。
const dependencies = {
  localStorage, defineStore, ref, computed,
  request: { post: async () => loginResult },
  creatableRoleValues: () => [],
  useBrandingStore: () => ({ loadAuthenticatedBrand: async () => {}, resetToAnonymous: () => {} }),
  syncLanguageFromServer: async () => {}, getErrorMessage: error => error.message,
  rememberEnterpriseNames: () => {}, sessionMatchesAccessToken: () => true
}
// 初始化或更新当前状态，供后续渲染和交互使用。
let source = read('../src/stores/auth.js')
// 遍历当前集合，逐项更新页面状态或输出。
for (const node of babelParse(source, { sourceType: 'module' }).program.body.filter(node => node.type === 'ImportDeclaration').toReversed()) {
  // 同步 source 的阶段状态，使后续读取反映本次处理结果
  source = source.slice(0, node.start) + source.slice(node.end)
}
// 同步 source 的阶段状态，使后续读取反映本次处理结果
source = source.replace('export const useAuthStore', 'const useAuthStore')
// 通过 setActivePinia 完成 check-two-factor 此阶段的边界操作
setActivePinia(createPinia())
// 初始化或更新当前状态，供后续渲染和交互使用。
const authStore = new Function(...Object.keys(dependencies), `${source}\nreturn useAuthStore()`)(...Object.values(dependencies))
// 通过 authStore.login 完成 check-two-factor 此阶段的边界操作
await authStore.login({ username: 'employee', password: 'test-password' })
// 核对 authStore、isLoggedIn 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(authStore.isLoggedIn, false)
// 核对 storage、size 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(storage.size, 0, 'the challenge must never be stored as a login session')
// 通过 authStore.completeLogin 完成 check-two-factor 此阶段的边界操作
await authStore.completeLogin(loginResult.data)
// 核对 storage、size 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(storage.size, 0, 'SSO callers cannot persist a challenge as a session')
// 同步 loginResult 的阶段状态，使后续读取反映本次处理结果
loginResult = { code: 200, data: { token: 'test-access', refresh_token: 'test-refresh', user: { id: 1, role: 'employee' } } }
// 通过 authStore.login 完成 check-two-factor 此阶段的边界操作
await authStore.login({ username: 'employee', password: 'test-password' })
// 核对 authStore、isLoggedIn 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(authStore.isLoggedIn, true)
// 核对 storage、get 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(storage.get('token'), 'test-access')
// 通过 authStore.clearAuthState 完成 check-two-factor 此阶段的边界操作
authStore.clearAuthState()
// 核对 storage、size 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(storage.size, 0)

// 初始化或更新当前状态，供后续渲染和交互使用。
const t = key => key
// 初始化或更新当前状态，供后续渲染和交互使用。
const notices = []
// 初始化或更新当前状态，供后续渲染和交互使用。
let verifyCalls = 0
// 初始化或更新当前状态，供后续渲染和交互使用。
let rejectCode = true
// 初始化或更新当前状态，供后续渲染和交互使用。
const loginSource = read('../src/components/TwoFactorLogin.vue')
// 通过 validateComponent 完成 check-two-factor 此阶段的边界操作
validateComponent(loginSource, 'TwoFactorLogin.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loginComponent = compileSetup(loginSource, 'TwoFactorLogin.vue', {
  useI18n: () => ({ t }), useAuthStore: () => authStore,
  verifyTwoFactor: async () => { verifyCalls++; if (rejectCode) throw new Error('bad code'); return loginResult }
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const loginView = loginComponent.setup({ challengeToken: 'test-challenge' }, { expose: () => {}, emit: event => notices.push(event) })
// 同步 loginView.code.value 的阶段状态，使后续读取反映本次处理结果
loginView.code.value = '12345'
// 通过 loginView.verify 完成 check-two-factor 此阶段的边界操作
await loginView.verify()
// 核对 verifyCalls 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(verifyCalls, 0)
// 同步 loginView.code.value 的阶段状态，使后续读取反映本次处理结果
loginView.code.value = '001234'
// 通过 loginView.verify 完成 check-two-factor 此阶段的边界操作
await loginView.verify()
// 核对 authStore、isLoggedIn 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(authStore.isLoggedIn, false)
// 核对 loginView、code、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(loginView.code.value, '')
// 核对 notices 满足 check-two-factor 的回归契约，失败即停止验收
assert.deepEqual(notices, [])
// 同步 rejectCode 的阶段状态，使后续读取反映本次处理结果
rejectCode = false
// 同步 loginView.code.value 的阶段状态，使后续读取反映本次处理结果
loginView.code.value = '001234'
// 通过 loginView.verify 完成 check-two-factor 此阶段的边界操作
await loginView.verify()
// 核对 authStore、isLoggedIn 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(authStore.isLoggedIn, true)
// 核对 notices 满足 check-two-factor 的回归契约，失败即停止验收
assert.deepEqual(notices, ['complete'])

// 初始化或更新当前状态，供后续渲染和交互使用。
const resetSource = read('../src/components/ResetTwoFactorButton.vue')
// 通过 validateComponent 完成 check-two-factor 此阶段的边界操作
validateComponent(resetSource, 'ResetTwoFactorButton.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const actor = reactive({ id: 1, role: 'department_admin', enterprise_id: 1, department_id: 11 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const resetComponent = compileSetup(resetSource, 'ResetTwoFactorButton.vue', {
  useI18n: () => ({ t }), useAuthStore: () => ({ user: actor }), useRouter: () => ({}),
  ElMessage: {}, ElMessageBox: {}, resetUserTwoFactor: async () => {}
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const target = reactive({ id: 2, role: 'employee', enterprise_id: 1, department_id: 11 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const resetView = resetComponent.setup({ user: target }, { expose: () => {}, emit: () => {} })
// 核对 resetView、canReset、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(resetView.canReset.value, true)
// 同步 target.department_id 的阶段状态，使后续读取反映本次处理结果
target.department_id = 12
// 核对 resetView、canReset、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(resetView.canReset.value, false)
// 同步 actor.role 的阶段状态，使后续读取反映本次处理结果
actor.role = 'enterprise_owner'
// 核对 resetView、canReset、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(resetView.canReset.value, true)
// 同步 target.enterprise_id 的阶段状态，使后续读取反映本次处理结果
target.enterprise_id = 2
// 核对 resetView、canReset、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(resetView.canReset.value, false)
// 同步 actor.role 的阶段状态，使后续读取反映本次处理结果
actor.role = 'admin'
// 核对 resetView、canReset、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(resetView.canReset.value, true)

// 初始化或更新当前状态，供后续渲染和交互使用。
const settingsSource = read('../src/components/TwoFactorSettingsDialog.vue')
// 通过 validateComponent 完成 check-two-factor 此阶段的边界操作
validateComponent(settingsSource, 'TwoFactorSettingsDialog.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const visible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
let resolveSetup
// 初始化或更新当前状态，供后续渲染和交互使用。
const settingsComponent = compileSetup(settingsSource, 'TwoFactorSettingsDialog.vue', {
  _useModel: () => visible,
  useI18n: () => ({ t }), useAuthStore: () => authStore, useRouter: () => ({ replace: async () => {} }),
  ElMessage: { success: () => {} }, ElMessageBox: { confirm: async () => {} },
  getTwoFactorStatus: async () => ({ data: { enabled: false } }),
  setupTwoFactor: () => new Promise(resolve => { resolveSetup = resolve }),
  enableTwoFactor: async () => ({}), disableTwoFactor: async () => ({})
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const scope = effectScope()
// 初始化或更新当前状态，供后续渲染和交互使用。
const settingsView = scope.run(() => settingsComponent.setup({ modelValue: false }, { expose: () => {}, emit: () => {} }))
// 同步 visible.value 的阶段状态，使后续读取反映本次处理结果
visible.value = true
// 通过 nextTick 完成 check-two-factor 此阶段的边界操作
await nextTick(); await nextTick()
// 核对 settingsView、ready、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(settingsView.ready.value, true)
// 同步 settingsView.password.value 的阶段状态，使后续读取反映本次处理结果
settingsView.password.value = 'test-only-password'
// 初始化或更新当前状态，供后续渲染和交互使用。
const pending = settingsView.submit()
// 同步 visible.value 的阶段状态，使后续读取反映本次处理结果
visible.value = false
// 通过 nextTick 完成 check-two-factor 此阶段的边界操作
await nextTick()
// 核对 settingsView、password、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(settingsView.password.value, '')
// 核对 settingsView、enrollment、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(settingsView.enrollment.value, null)
// 同步 visible.value 的阶段状态，使后续读取反映本次处理结果
visible.value = true
// 通过 nextTick 完成 check-two-factor 此阶段的边界操作
await nextTick(); await nextTick()
// 同步 settingsView.password.value 的阶段状态，使后续读取反映本次处理结果
settingsView.password.value = 'new-dialog-password'
// 通过 resolveSetup 完成 check-two-factor 此阶段的边界操作
resolveSetup({ data: { secret: 'stale-test-secret', qr_code: 'data:image/png;base64,test' } })
// 在 check-two-factor 此阶段完成表达式求值，保留其声明的副作用
await pending
// 核对 settingsView、enrollment、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(settingsView.enrollment.value, null, 'a response from the closed dialog cannot display secrets after reopening')
// 核对 settingsView、password、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(settingsView.password.value, 'new-dialog-password')
// 通过 scope.stop 完成 check-two-factor 此阶段的边界操作
scope.stop()
// Enrollment advice is role-independent, optional and hidden for already protected accounts.
const recommendationSource = read('../src/components/TwoFactorRecommendation.vue')
// 通过 validateComponent 完成 check-two-factor 此阶段的边界操作
validateComponent(recommendationSource, 'TwoFactorRecommendation.vue')
// 将 recommendationUser 纳入响应式状态，使界面跟随其变化更新
const recommendationUser = reactive({ id: 1, role: 'admin', two_factor_enabled: false })
// 固定 recommendationEvents 的成员与顺序，使后续处理有明确输入范围
const recommendationEvents = []
// 经 compileSetup 准备 recommendationComponent，供后续回归核对使用
const recommendationComponent = compileSetup(recommendationSource, 'TwoFactorRecommendation.vue', {
  computed, useI18n: () => ({ t }), useAuthStore: () => ({ user: recommendationUser })
})
// Checking or dismissing advice must never clear an otherwise authenticated administrator session.
const recommendationView = recommendationComponent.setup({}, { expose: () => {}, emit: event => recommendationEvents.push(event) })
// 核对 recommendationView、visible、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(recommendationView.visible.value, true)
// 通过 recommendationView.emit 完成 check-two-factor 此阶段的边界操作
recommendationView.emit('setup')
// 核对 recommendationEvents 满足 check-two-factor 的回归契约，失败即停止验收
assert.deepEqual(recommendationEvents, ['setup'])
// 核对 authStore、isLoggedIn 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(authStore.isLoggedIn, true)
// Other roles receive the same advice; enabling 2FA removes it without introducing a role exception.
recommendationUser.role = 'employee'
// 核对 recommendationView、visible、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(recommendationView.visible.value, true)
// 同步 recommendationUser.two_factor_enabled 的阶段状态，使后续读取反映本次处理结果
recommendationUser.two_factor_enabled = true
// 核对 recommendationView、visible、value 满足 check-two-factor 的回归契约，失败即停止验收
assert.equal(recommendationView.visible.value, false)
// 通过 console.log 输出此处的诊断或检查结果
console.log('2FA store and component checks passed: challenge isolation, OTP submission, reset scope and secret cleanup.')

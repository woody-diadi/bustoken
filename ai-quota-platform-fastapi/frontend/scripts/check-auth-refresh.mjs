/** Exercise the production Axios interceptors against real reactive Pinia stores. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 axios 的正式接口，避免在本模块复制其实现
import axios from 'axios'
// Use the production download decoder when evaluating the production interceptor.
import { decodeDownloadError } from '../src/utils/downloadError.js'
// 复用 pinia 的正式接口，避免在本模块复制其实现
import { createPinia, defineStore, getActivePinia, setActivePinia } from 'pinia'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, createApp, ref } from 'vue'

// Replace module wiring only; the refresh/retry/single-flight implementation stays unchanged.
const code = readFileSync(new URL('../src/utils/request.js', import.meta.url), 'utf8')
  .replace(/^import .+$/gm, '').replace('export default request', 'return request')

/** Build an isolated, genuinely reactive application session without mounting a DOM. */
function createSession(mounted) {
  // Each scenario gets an isolated session and real setup-store refs/computed values.
  const pinia = createPinia()
  // Supply the same application injection context as the browser without mounting a DOM.
  const app = createApp({})
  // 通过 app.use 完成 check-auth-refresh 此阶段的边界操作
  app.use(pinia)
  // 通过 setActivePinia 完成 check-auth-refresh 此阶段的边界操作
  setActivePinia(pinia)
  // 固定 user 的成员与顺序，使后续处理有明确输入范围
  const user = { id: 7, username: 'before' }
  // 经 Map 准备 values，供后续回归核对使用
  const values = new Map([['token', 'old-access'], ['refreshToken', 'old-refresh'], ['user', JSON.stringify(user)]])
  // 固定 localStorage 的成员与顺序，使后续处理有明确输入范围
  const localStorage = { getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key) }
  // 经 defineStore 准备 useAuth，供后续回归核对使用
  const useAuth = defineStore('auth', () => {
    // Match the production setup-store's state shape and verify ref unwrapping stays reactive.
    const token = ref(localStorage.getItem('token'))
    // 将 refreshToken 纳入响应式状态，使界面跟随其变化更新
    const refreshToken = ref(localStorage.getItem('refreshToken'))
    // 将 user 纳入响应式状态，使界面跟随其变化更新
    const user = ref(JSON.parse(localStorage.getItem('user')))
    // 将 token、refreshToken、user、session、computed 交还调用方，结束本次处理路径
    return { token, refreshToken, user, session: computed(() => `${token.value}:${user.value.username}`) }
  })
  // 保存 auth 的阶段状态，供 check-auth-refresh 后续判断与输出使用
  const auth = mounted ? useAuth() : null
  // Return the observable session to the actual request interceptor test below.
  return { app, user, values, localStorage, auth, useAuth }
}

/** Stub the network boundary while preserving the production refresh and retry logic. */
function createAdapter({ rotate, updatedUser, refreshedUser }, calls) {
  // Only expired resource requests and the dedicated refresh endpoint are simulated.
  return async config => {
    // The refresh waits one turn so simultaneous 401 responses must share a single promise.
    if (config.url === '/auth/refresh') {
      // 推进 calls.refresh 的累计状态，将本轮处理计入后续判断
      calls.refresh++
      // 核对 JSON、parse、config、data 满足 check-auth-refresh 的回归契约，失败即停止验收
      assert.deepEqual(JSON.parse(config.data), { refresh_token: 'old-refresh' })
      // 通过 Promise 完成 check-auth-refresh 此阶段的边界操作
      await new Promise(resolve => setTimeout(resolve, 0))
      // 将 config、status、headers、data、code 交还调用方，结束本次处理路径
      return { config, status: 200, headers: {}, data: { code: 200, data: {
        token: 'new-access', ...(rotate ? { refresh_token: 'new-refresh' } : {}),
        ...(updatedUser ? { user: refreshedUser } : {}),
      } } }
    }
    // Only retried requests with the refreshed bearer token may succeed.
    if (config.headers.Authorization === 'Bearer new-access') {
      // 推进 calls.retry 的累计状态，将本轮处理计入后续判断
      calls.retry++
      // 将 config、status、headers、data、code 交还调用方，结束本次处理路径
      return { config, status: 200, headers: {}, data: { code: 200, data: config.url } }
    }
    // 将此路径的失败交给调用方处理，避免按成功状态继续推进
    throw new axios.AxiosError('expired', 'ERR_BAD_REQUEST', config, null,
      { config, status: 401, data: {}, headers: {} })
  }
}

/** Verify concurrent callers, optional rotated fields and mounted/later-created stores. */
async function scenario({ mounted = true, rotate = true, updatedUser = true, validIdentity = true } = {}) {
  // Wire real Axios and Pinia to independent network/storage boundaries for each case.
  const { app, user, values, localStorage, auth, useAuth } = createSession(mounted)
  // 保存 refreshedUser 的阶段状态，供 check-auth-refresh 后续判断与输出使用
  const refreshedUser = updatedUser ? { ...user, username: 'after' } : user
  // 固定 calls 的成员与顺序，使后续处理有明确输入范围
  const calls = { refresh: 0, retry: 0, errors: [], routes: [] }
  // 经 createAdapter 准备 adapter，供后续回归核对使用
  const adapter = createAdapter({ rotate, updatedUser, refreshedUser }, calls)
  // 经 new Function('axios', 'getActivePinia', 'ElMessage', '… 准备 request，供后续回归核对使用
  const request = new Function('axios', 'getActivePinia', 'ElMessage', 'router', 'i18n',
    'sessionMatchesAccessToken', 'localStorage', 'decodeDownloadError', code)(
    { create: options => axios.create({ ...options, adapter }), isCancel: axios.isCancel }, () => app.runWithContext(getActivePinia),
    { error: value => calls.errors.push(value) },
    { currentRoute: { value: { path: '/overview' } }, push: value => calls.routes.push(value) },
    { global: { t: key => key } }, () => validIdentity, localStorage, decodeDownloadError,
  )
  // 经 Promise.allSettled 准备 results，供后续回归核对使用
  const results = await Promise.allSettled([request.get('/one'), request.get('/two')])
  // 核对 calls、refresh 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(calls.refresh, 1, 'Concurrent 401 responses must perform one refresh')
  // 根据 validIdentity 区分处理路径，只推进当前适用的逻辑
  if (!validIdentity) {
    // Invalid refreshed identities must never reach a retried authenticated request or persisted session.
    assert(results.every(result => result.status === 'rejected'))
    // 核对 calls、retry 满足 check-auth-refresh 的回归契约，失败即停止验收
    assert.equal(calls.retry, 0)
    // 核对 values、size 满足 check-auth-refresh 的回归契约，失败即停止验收
    assert.equal(values.size, 0)
    // 通过 assert 完成 check-auth-refresh 此阶段的边界操作
    assert(calls.routes.every(route => route === '/login'))
    // 在此路径提前结束，避免继续执行后续不适用步骤
    return
  }
  // Both mounted views and stores created after refresh see the same persisted session.
  assert.deepEqual(results.map(result => result.value.data), ['/one', '/two'])
  // 核对 calls、retry 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(calls.retry, 2)
  // 核对 calls、errors 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.deepEqual(calls.errors, [])
  // 核对 calls、routes 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.deepEqual(calls.routes, [])
  // 保存 current 的阶段状态，供 check-auth-refresh 后续判断与输出使用
  const current = auth || useAuth()
  // 核对 current、token 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(current.token, 'new-access')
  // 核对 current、refreshToken 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(current.refreshToken, rotate ? 'new-refresh' : 'old-refresh')
  // 核对 current、user 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.deepEqual(current.user, refreshedUser)
  // 核对 current、session 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(current.session, `new-access:${refreshedUser.username}`)
  // 核对 values、get 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(values.get('token'), current.token)
  // 核对 values、get 满足 check-auth-refresh 的回归契约，失败即停止验收
  assert.equal(values.get('refreshToken'), current.refreshToken)
}

// Cover mounted/later-created stores, optional rotated fields and identity rejection.
for (const mounted of [true, false]) {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const rotate of [true, false]) await scenario({ mounted, rotate, updatedUser: rotate })
}
// 通过 scenario 完成 check-auth-refresh 此阶段的边界操作
await scenario({ validIdentity: false })
// 通过 setActivePinia 完成 check-auth-refresh 此阶段的边界操作
setActivePinia(undefined)
// 通过 console.log 输出此处的诊断或检查结果
console.log('5 auth refresh scenarios passed: single-flight retries, reactive state, persistence and identity rejection.')

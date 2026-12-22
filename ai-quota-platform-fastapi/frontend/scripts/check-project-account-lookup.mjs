/** F08: execute the real project drawer lookup and governance adapter across pagination boundaries. */
// Vue state, scope resolution, pagination normalization and request serialization stay production code.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, reactive, ref } from 'vue'
// 复用 ../src/api/client.js 的正式接口，避免在本模块复制其实现
import { data, idempotencyConfig, normalizePage } from '../src/api/client.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { validateComponent } from './helpers/vue.mjs'

// Extract actual handlers, avoiding a duplicate implementation that could agree with the same bug.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 经 read 准备 source，供后续回归核对使用
const source = read('../src/views/governance/OrganizationManagement.vue')
// 通过 validateComponent 完成 check-project-account-lookup 此阶段的边界操作
validateComponent(source, 'OrganizationManagement.vue')
// 保存 script 的阶段状态，供 check-project-account-lookup 后续判断与输出使用
const script = parse(source).descriptor.scriptSetup.content
// 固定 names 的成员与顺序，使后续处理有明确输入范围
const names = ['findProjectAccount', 'openProject']
// 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 nodes，供后续回归核对使用
const nodes = babelParse(script, { sourceType: 'module' }).program.body.filter(node => node.type === 'FunctionDeclaration' && names.includes(node.id.name))
// 核对 nodes、length 满足 check-project-account-lookup 的回归契约，失败即停止验收
assert.equal(nodes.length, names.length)
// 经 nodes.map(node => script.slice(node.start, node.end)).… 准备 code，供后续回归核对使用
const code = nodes.map(node => script.slice(node.start, node.end)).join('\n')
// 经 read('../src/api/governance.js').replace(/^import .*$/… 准备 apiCode，供后续回归核对使用
const apiCode = read('../src/api/governance.js').replace(/^import .*$/gm, '').replace('export const governance', 'const governance')
// 经 read('../src/composables/useEnterpriseScope.js').repla… 准备 scopeCode，供后续回归核对使用
const scopeCode = read('../src/composables/useEnterpriseScope.js').replace(/^import .*$/gm, '').replace('export function', 'function')
// 经 new Function('ref', 'computed', 'ElMessage', `${scopeC… 准备 useEnterpriseScope，供后续回归核对使用
const useEnterpriseScope = new Function('ref', 'computed', 'ElMessage', `${scopeCode}\nreturn useEnterpriseScope`)(ref, computed, {})
// 保存 checked 的阶段状态，供 check-project-account-lookup 后续判断与输出使用
let checked = 0

/** Keep a paginated server substitute independent of the lookup implementation. */
function harness(accounts, { admin = false, enterpriseId = 1 } = {}) {
  // Rows and account order simulate the backend's ascending account-id order.
  const requests = []
  // 固定 auth 的成员与顺序，使后续处理有明确输入范围
  const auth = { isAdmin: admin, enterpriseId: 1 }
  // 经 useEnterpriseScope 准备 scope，供后续回归核对使用
  const scope = useEnterpriseScope(auth, key => key)
  // 同步 scope.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
  scope.enterpriseId.value = enterpriseId
  // 固定 effects 的成员与顺序，使后续处理有明确输入范围
  const effects = { lookup: params => {
    // 经 accounts.filter 准备 filtered，供后续回归核对使用
    const filtered = accounts.filter(row => row.enterprise_id === (params.enterprise_id ?? auth.enterpriseId)
      && (!Object.hasOwn(params, 'project_id') || row.project_id === params.project_id))
    // 保存 start 的阶段状态，供 check-project-account-lookup 后续判断与输出使用
    const start = (params.page - 1) * params.per_page
    // 将 items、filtered、slice、start、params 交还调用方，结束本次处理路径
    return { items: filtered.slice(start, start + params.per_page), total: filtered.length }
  } }
  // 固定 request 的成员与顺序，使后续处理有明确输入范围
  const request = { get: async (path, config) => {
    // Capture the exact adapter output, as JSON query arguments rather than shared mutable references.
    const params = JSON.parse(JSON.stringify(config?.params || {}))
    // 经 requests.push 累积本轮成员，让后续处理使用完整列表
    requests.push({ method: 'GET', path, params })
    // 根据 path 区分处理路径，只推进当前适用的逻辑
    if (path === '/quota-accounts') return { data: await effects.lookup(params) }
    // 根据 path、endsWith 区分处理路径，只推进当前适用的逻辑
    if (path.endsWith('/balance')) return { data: { balance: { available_quota_eq: '12.5' } } }
    // 将 data、items、total 交还调用方，结束本次处理路径
    return { data: { items: [], total: 0 } }
  } }
  // 经 new Function('request', 'data', 'idempotencyConfig', `… 准备 governance，供后续回归核对使用
  const governance = new Function('request', 'data', 'idempotencyConfig', `${apiCode}\nreturn governance`)(request, data, idempotencyConfig)
  // 固定 state 的成员与顺序，使后续处理有明确输入范围
  const state = {
    governance, normalizePage, scopeQuery: scope.scopeQuery,
    selectedProject: ref({ id: 1, enterprise_id: 1 }), projectDrawer: ref(false),
    projectAccount: ref(null), projectBalance: ref(null), fundingSource: ref(null), fundingSourceBalance: ref(null),
    projectAllocationDialog: ref(false), projectCreditDialog: ref(false), projectDebitDialog: ref(false), projectDepartmentDialog: ref(false),
    allocationPagination: reactive({ page: 1, pageSize: 20, total: 0 }), allocations: ref([]), allocationsLoading: ref(false),
    canManageProject: () => true, findFundingSource: async () => null, loadAllocationAccounts: async () => {}
  }
  // 经 new Function(...Object.keys(state), `${code}\nreturn {… 准备 page，供后续回归核对使用
  const page = new Function(...Object.keys(state), `${code}\nreturn {${names.join(',')}}`)(...Object.values(state))
  // 将 page、state、requests、effects 交还调用方，结束本次处理路径
  return { page, state, requests, effects }
}

// Target positions include the exact first-page edge and two different later pages.
for (const total of [1, 99, 100, 101, 205]) {
  // 经 Array.from 准备 accounts，供后续回归核对使用
  const accounts = Array.from({ length: total }, (_, index) => ({ id: index + 1000, project_id: index + 1, enterprise_id: 1 }))
  // 逐项处理 admin、enterpriseId，限定本轮处理的输入范围
  for (const options of [{}, { admin: true }, { admin: true, enterpriseId: null }]) {
    // 经 harness 准备 { page, state, requests }，供后续回归核对使用
    const { page, state, requests } = harness(accounts, options)
    // 逐项处理 Set、total，限定本轮处理的输入范围
    for (const projectId of new Set([1, total])) {
      // 通过 page.openProject 完成 check-project-account-lookup 此阶段的边界操作
      await page.openProject({ id: projectId, enterprise_id: 1 })
      // 核对 state、projectAccount、value、id 满足 check-project-account-lookup 的回归契约，失败即停止验收
      assert.equal(state.projectAccount.value.id, accounts[projectId - 1].id)
      // 核对 state、projectBalance、value、available_quota_eq 满足 check-project-account-lookup 的回归契约，失败即停止验收
      assert.equal(state.projectBalance.value.available_quota_eq, '12.5')
      // 核对 state、allocationsLoading、value 满足 check-project-account-lookup 的回归契约，失败即停止验收
      assert.equal(state.allocationsLoading.value, false)
      // 经 requests.filter(request => request.path === '/quota-ac… 准备 lookup，供后续回归核对使用
      const lookup = requests.filter(request => request.path === '/quota-accounts').at(-1)
      // 核对 lookup、params 满足 check-project-account-lookup 的回归契约，失败即停止验收
      assert.deepEqual(lookup.params, { ...(options.admin ? { enterprise_id: 1 } : {}), scope_type: 'project', project_id: projectId, page: 1, per_page: 100 })
      // 核对 requests、some、request、path、accounts 满足 check-project-account-lookup 的回归契约，失败即停止验收
      assert.ok(requests.some(request => request.path === `/quota-accounts/${accounts[projectId - 1].id}/balance`))
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    }
    // 核对 requests、filter、request、path、length 满足 check-project-account-lookup 的回归契约，失败即停止验收
    assert.equal(requests.filter(request => request.path === '/quota-accounts').length, total === 1 ? 1 : 2)
  }
}

// Invalid identities cannot silently omit a query filter or coerce to another project.
for (const projectId of [undefined, null, '', ' ', '1', true, false, 0, -1, 1.5, NaN, Infinity, -Infinity, Number.MAX_SAFE_INTEGER + 1, [], {}, 1n]) {
  // 经 harness 准备 { page, requests }，供后续回归核对使用
  const { page, requests } = harness([])
  // 核对 page、findProjectAccount、projectId 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(await page.findProjectAccount(projectId), null)
  // 核对 requests、length 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(requests.length, 0)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Maximum safe integer is valid; precision-losing integers are rejected above.
{
  // 固定 row 的成员与顺序，使后续处理有明确输入范围
  const row = { id: 700, project_id: Number.MAX_SAFE_INTEGER, enterprise_id: 1 }
  // 经 harness 准备 { page }，供后续回归核对使用
  const { page } = harness([row])
  // 核对 page、findProjectAccount、row、project_id 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.deepEqual(await page.findProjectAccount(row.project_id), row)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// A genuinely absent or invisible account must not produce a balance request or reuse old drawer data.
for (const mode of ['missing', 'invisible', 'forbidden']) {
  // 经 harness 准备 { page, state, requests, effects }，供后续回归核对使用
  const { page, state, requests, effects } = harness([])
  // 同步 state.projectAccount.value 的阶段状态，使后续读取反映本次处理结果
  state.projectAccount.value = { id: 999 }
  // 同步 state.projectBalance.value 的阶段状态，使后续读取反映本次处理结果
  state.projectBalance.value = { available_quota_eq: '999' }
  // 根据 mode 区分处理路径，只推进当前适用的逻辑
  if (mode === 'forbidden') effects.lookup = async () => { throw new Error('HTTP 403') }
  // 通过 page.openProject 完成 check-project-account-lookup 此阶段的边界操作
  await page.openProject({ id: 101, enterprise_id: 1 })
  // 核对 state、projectAccount、value 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(state.projectAccount.value, null)
  // 核对 state、projectBalance、value 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(state.projectBalance.value, null)
  // 核对 state、allocationsLoading、value 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(state.allocationsLoading.value, false)
  // 核对 requests、some、request、path、endsWith 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.ok(!requests.some(request => request.path.endsWith('/balance')))
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// A server returning only another project's account cannot supply the drawer with the wrong balance.
{
  // 经 harness 准备 { page, effects, requests }，供后续回归核对使用
  const { page, effects, requests } = harness([])
  // 同步 effects.lookup 的阶段状态，使后续读取反映本次处理结果
  effects.lookup = () => ({ items: [{ id: 999, project_id: 999, enterprise_id: 1 }], total: 1 })
  // 核对 page、findProjectAccount 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(await page.findProjectAccount(101), null)
  // 核对 requests、length 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(requests.length, 1)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Export one actual request with caller-supplied real database IDs for isolated HTTP acceptance.
if (process.argv.includes('--wire-json')) {
  // 经 Number 准备 projectId，供后续回归核对使用
  const projectId = Number(process.argv.find(value => value.startsWith('--project-id='))?.split('=')[1] ?? 101)
  // 经 harness 准备 { page, requests }，供后续回归核对使用
  const { page, requests } = harness([], { admin: true })
  // 通过 page.findProjectAccount 完成 check-project-account-lookup 此阶段的边界操作
  await page.findProjectAccount(projectId)
  // 核对 requests、length 满足 check-project-account-lookup 的回归契约，失败即停止验收
  assert.equal(requests.length, 1)
  // 通过 console.log 输出此处的诊断或检查结果
  console.log(JSON.stringify({ checked, request: requests[0] }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
} else console.log(`Project account lookup checks passed: ${checked} scenarios`)

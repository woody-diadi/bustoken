/** Execute the real money form functions, Pinia recovery state and API header construction. */
// Only network/storage/UI notices are replaced; JSON wire requests can also feed real MySQL tests.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync, writeFileSync } from 'node:fs'
// 复用 node:vm 的正式接口，避免在本模块复制其实现
import { createContext, runInContext } from 'node:vm'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 pinia 的正式接口，避免在本模块复制其实现
import { createPinia, defineStore, setActivePinia } from 'pinia'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, reactive, ref } from 'vue'
// 复用 ../src/api/client.js 的正式接口，避免在本模块复制其实现
import { data, idempotencyConfig, normalizeDecimalInput, parseScaled } from '../src/api/client.js'
// 复用 ../src/utils/idempotency.js 的正式接口，避免在本模块复制其实现
import { createIdempotencyKey } from '../src/utils/idempotency.js'
// 复用 ../src/utils/operationReasons.js 的正式接口，避免在本模块复制其实现
import { operationReasonPayload as buildOperationReasonPayload } from '../src/utils/operationReasons.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// Eight form variants cover both adjustment directions, first department funding and all six methods.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 固定 cases 的成员与顺序，使后续处理有明确输入范围
const cases = [
  ['QuotaGovernance', 'submitAllocate', 'allocateForm', 'allocateDialog', 'allocateQuota', 'budget_distribution'],
  ['QuotaGovernance', 'submitAdjust', 'adjustForm', 'adjustDialog', 'adjustQuota', 'approved_top_up'],
  ['QuotaGovernance', 'submitReclaim', 'reclaimForm', 'reclaimDialog', 'reclaimQuota', 'unused_quota_recovery'],
  ['OrganizationManagement', 'allocateProject', 'projectAllocationForm', 'projectAllocationDialog', 'allocateProjectQuota', 'project_initial_funding'],
  ['OrganizationManagement', 'adjustProject', 'projectCreditForm', 'projectCreditDialog', 'adjustProjectQuota', 'project_budget_increase', 'credit'],
  ['OrganizationManagement', 'adjustProject', 'projectDebitForm', 'projectDebitDialog', 'adjustProjectQuota', 'project_budget_reduction', 'debit'],
  ['OrganizationManagement', 'allocateDepartment', 'projectDepartmentForm', 'projectDepartmentDialog', 'allocateProjectDepartment', 'department_initial_funding'],
  ['OrganizationManagement', 'allocateDepartment', 'projectDepartmentForm', 'projectDepartmentDialog', 'allocateProjectDepartment', 'department_initial_funding', undefined, 11]
]
// 固定 wireCases 的成员与顺序，使后续处理有明确输入范围
const wireCases = []
// 保存 checked 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
let checked = 0

/** Run an ordinary module with real imported logic and explicit external replacements. */
function moduleValue(source, exported, bindings) {
  // AST ranges remove only imports; all production state transitions and function bodies are retained.
  const imports = babelParse(source, { sourceType: 'module' }).program.body.filter(node => node.type === 'ImportDeclaration')
  // 逐项处理 imports、toReversed，限定本轮处理的输入范围
  for (const node of imports.toReversed()) source = source.slice(0, node.start) + source.slice(node.end)
  // 经 createContext 准备 context，供后续回归核对使用
  const context = createContext(bindings)
  // 通过 runInContext 完成 check-quota-mutation-retries 此阶段的边界操作
  runInContext(source.replace(`export const ${exported}`, `const ${exported}`) + `\nglobalThis.result = ${exported}`, context)
  // 将 context、result 交还调用方，结束本次处理路径
  return context.result
}

/** Evaluate selected page handlers with the actual decimal/reason validation and shared store. */
function pageFunctions(source, names, bindings) {
  // 保存 script 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
  const script = parse(source).descriptor.scriptSetup.content
  // 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 nodes，供后续回归核对使用
  const nodes = babelParse(script, { sourceType: 'module' }).program.body
    .filter(node => node.type === 'FunctionDeclaration' && names.includes(node.id.name))
  // 核对 nodes、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(nodes.length, names.length)
  // 经 nodes.map(node => script.slice(node.start, node.end)).… 准备 code，供后续回归核对使用
  const code = nodes.map(node => script.slice(node.start, node.end)).join('\n')
  // 将 Function、Object、keys、bindings、code 交还调用方，结束本次处理路径
  return new Function(...Object.keys(bindings), `${code}\nreturn {${names.join(',')}}`)(...Object.values(bindings))
}

/** Supply an observable server that can lose a response either before or after posting. */
function harness(locale = 'zh-CN', saved = new Map()) {
  // Exact identity and enterprise changes remain reactive, just as in the running application.
  const auth = reactive({ user: { id: 101 }, enterpriseId: 1 })
  // 固定 messages 的成员与顺序，使后续处理有明确输入范围
  const messages = []
  // 经 JSON.parse 准备 common，供后续回归核对使用
  const common = JSON.parse(read(`../src/locales/${locale}/common.json`))
  // 经 JSON.parse 准备 runtime，供后续回归核对使用
  const runtime = JSON.parse(read(`../src/locales/${locale}/runtime.json`))
  // 为 t 固定可复用的处理边界，调用时再执行函数体
  const t = key => {
    // 经 key.split('.').reduce 准备 value，供后续回归核对使用
    const value = key.split('.').reduce((item, part) => item?.[part], { ...common, ...runtime })
    // 核对 value 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', `missing ${locale} translation: ${key}`)
    // 将 value 交还调用方，结束本次处理路径
    return value
  }
  // 固定 ElMessage 的成员与顺序，使后续处理有明确输入范围
  const ElMessage = { warning: message => messages.push(message), success: message => messages.push(message) }
  // 固定 transport 的成员与顺序，使后续处理有明确输入范围
  const transport = { calls: [], posted: new Map(), lose: true, before: false, wait: null }
  // 固定 request 的成员与顺序，使后续处理有明确输入范围
  const request = { post: async (url, body, config) => {
    // Capture the actual API module's URL, body and Idempotency-Key, not a reimplementation.
    const wire = JSON.parse(JSON.stringify({ url, body, headers: config.headers }))
    // 经 transport.calls.push 累积本轮成员，让后续处理使用完整列表
    transport.calls.push(wire)
    // 根据 transport、wait 区分处理路径，只推进当前适用的逻辑
    if (transport.wait) await transport.wait
    // 根据 transport、before 区分处理路径，只推进当前适用的逻辑
    if (transport.before) { transport.before = false; throw new Error('No request reached the server') }
    // 保存 key 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
    const key = wire.headers['Idempotency-Key']
    // 根据 transport、posted、has、key 区分处理路径，只推进当前适用的逻辑
    if (!transport.posted.has(key)) transport.posted.set(key, wire)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else assert.deepEqual(transport.posted.get(key), wire, 'same key changed request')
    // 根据 transport、lose 区分处理路径，只推进当前适用的逻辑
    if (transport.lose) { transport.lose = false; throw new Error('Committed response lost') }
    // 将 code、data、id、transport、posted 交还调用方，结束本次处理路径
    return { code: 201, data: { id: transport.posted.size } }
  } }
  // 经 moduleValue 准备 governance，供后续回归核对使用
  const governance = moduleValue(read('../src/api/governance.js'), 'governance', { request, data, idempotencyConfig })
  // 固定 storage 的成员与顺序，使后续处理有明确输入范围
  const storage = {
    getItem: key => saved.get(key) ?? null,
    setItem: (key, value) => saved.set(key, value),
    removeItem: key => saved.delete(key)
  }
  // 经 moduleValue 准备 useStore，供后续回归核对使用
  const useStore = moduleValue(read('../src/stores/quotaMutation.js'), 'useQuotaMutationStore', {
    defineStore, computed, reactive, ElMessage, governance, useAuthStore: () => auth,
    useI18n: () => ({ t }), createIdempotencyKey, sessionStorage: storage
  })
  // 通过 setActivePinia 完成 check-quota-mutation-retries 此阶段的边界操作
  setActivePinia(createPinia())
  // 将 auth、messages、t、ElMessage、governance 交还调用方，结束本次处理路径
  return { auth, messages, t, ElMessage, governance, store: useStore(), useStore, storage, saved, transport }
}

/** Prepare all real submit/open handlers so closing and reopening exercises production resets. */
function page(h, sample) {
  // 保存 [name, submit, form, dialog, , reason, direction = 'cr… 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
  const [name, submit, form, dialog, , reason, direction = 'credit'] = sample
  // 固定 state 的成员与顺序，使后续处理有明确输入范围
  const state = {
    t: h.t, ElMessage: h.ElMessage, governance: h.governance, quotaMutation: h.store,
    normalizeDecimalInput, parseScaled, buildOperationReasonPayload, submitting: ref(false),
    withEnterprise: body => ({ ...body, enterprise_id: state.enterpriseId.value }), enterpriseId: ref(1),
    accountLabel: id => id ? `Account ${id}` : '—', departmentName: id => `Department ${id}`,
    selectedProject: ref({ id: 20, name: 'Demo project' }), projectAccount: ref({ id: 4003, parent_quota_account_id: 4002 }),
    projectBalance: ref({ available_quota_eq: '100' }), fundingSource: ref({ id: 4002 }),
    fundingSourceBalance: ref({ available_quota_eq: '100' }), allocateSourceBalance: ref({ available_quota_eq: '100' }),
    reclaimSourceAccount: ref({ id: 4006, parent_quota_account_id: 4001 }),
    loadAccounts: async () => {}, loadTransactions: async () => {}, openProject: async () => {}
  }
  // 逐项处理 cases，限定本轮处理的输入范围
  for (const entry of cases) {
    // 同步 state[entry[2]] 的阶段状态，使后续读取反映本次处理结果
    state[entry[2]] = reactive({ sourceId: 4001, targetId: 4006, accountId: 4001, department_id: 10,
      amount: '10', direction: 'credit', operationReasonCode: entry[5], note: '', notePolicy: 'optional' })
    // 同步 state[entry[3]] 的阶段状态，使后续读取反映本次处理结果
    state[entry[3]] = ref(false)
  }
  // 同步 state.reclaimForm.sourceId 的阶段状态，使后续读取反映本次处理结果
  state.reclaimForm.sourceId = 4006
  // 同步 state[form].operationReasonCode 的阶段状态，使后续读取反映本次处理结果
  state[form].operationReasonCode = reason
  // 同步 state[form].department_id 的阶段状态，使后续读取反映本次处理结果
  state[form].department_id = sample[7] || 10
  // 同步 state[dialog].value 的阶段状态，使后续读取反映本次处理结果
  state[dialog].value = true
  // 保存 names 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
  const names = name === 'QuotaGovernance'
    ? ['submitAllocate', 'submitAdjust', 'submitReclaim', 'finishQuotaMutation', 'validatedAmount', 'operationReasonPayload', 'isPositiveDecimal', 'openAllocateDialog', 'openAdjustDialog', 'openReclaimDialog']
    : ['allocateProject', 'adjustProject', 'allocateDepartment', 'finishQuotaMutation', 'validatedAmount', 'operationReasonPayload', 'resetReasonForm', 'openProjectOperation']
  // Bind refresh through a wrapper so a test can fail only the post-success GET.
  const functions = pageFunctions(read(`../src/views/governance/${name}.vue`), names,
    { ...state, loadAccounts: () => state.loadAccounts(), openProject: () => state.openProject() })
  // 将 state、functions、submit、direction、form 交还调用方，结束本次处理路径
  return { state, functions, submit: () => functions[submit](direction), form: state[form], dialog: state[dialog] }
}

// Confirm all touched templates and their setup metadata compile before executing behavior scenarios.
for (const name of ['views/governance/QuotaGovernance', 'views/governance/OrganizationManagement', 'components/governance/QuotaMutationRecovery']) {
  // 通过 validateComponent 完成 check-quota-mutation-retries 此阶段的边界操作
  validateComponent(read(`../src/${name}.vue`), name)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Every actual submit handler must recover a committed/lost response and preserve its wire request.
for (const locale of ['zh-CN', 'en']) for (const sample of cases) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness(locale)
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, sample)
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 1)
  // 核对 p、dialog、value 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(p.dialog.value, true)
  // 核对 p、state、submitting、value 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(p.state.submitting.value, false)
  // 经 JSON.parse 准备 original，供后续回归核对使用
  const original = JSON.parse(JSON.stringify(h.store.pending))
  // 核对 original、key 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.ok(original.key)
  // Changed form/tenant/project must not become a second operation or alter the recovery snapshot.
  p.form.amount = '20'
  // 同步 p.state.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
  p.state.enterpriseId.value = 2
  // 同步 p.state.selectedProject.value 的阶段状态，使后续读取反映本次处理结果
  p.state.selectedProject.value = { id: 21, name: 'Another project' }
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 1)
  // 核对 JSON、stringify、h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(JSON.stringify(h.store.pending), JSON.stringify(original))
  // Reopening resets only the visible form, never the persisted original request.
  p.dialog.value = false
  // 根据 sample 区分处理路径，只推进当前适用的逻辑
  if (sample[0] === 'QuotaGovernance') {
    // 保存 open 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
    const open = { submitAllocate: 'openAllocateDialog', submitAdjust: 'openAdjustDialog', submitReclaim: 'openReclaimDialog' }[sample[1]]
    // 通过 p.functions[open] 完成 check-quota-mutation-retries 此阶段的边界操作
    p.functions[open]()
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else p.functions.openProjectOperation(sample[1] === 'allocateProject' ? 'allocation' : sample[1] === 'allocateDepartment' ? 'department' : sample[6])
  // 核对 h、store、pending、key 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending.key, original.key)
  // 经 h.store.retry 准备 completed，供后续回归核对使用
  const completed = await h.store.retry()
  // 核对 completed 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.ok(completed)
  // 通过 p.functions.finishQuotaMutation 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.functions.finishQuotaMutation(completed)
  // 核对 h、transport、calls 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.deepEqual(h.transport.calls[0], h.transport.calls[1])
  // 核对 h、transport、posted、size 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.posted.size, 1)
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending, null)
  // 核对 h、saved、size 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.saved.size, 0)
  // 核对 p、dialog、value 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(p.dialog.value, sample[0] === 'OrganizationManagement', 'a different project draft stays open')
  // 根据 locale 区分处理路径，只推进当前适用的逻辑
  if (locale === 'zh-CN') wireCases.push({ name: sample[1] + (sample[6] || '') + (sample[7] || ''), requests: h.transport.calls })
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 4
}

// Unchanged form confirmation itself reuses the key, including failures before any server write.
for (const sample of cases) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, sample)
  // 同步 h.transport.before 的阶段状态，使后续读取反映本次处理结果
  h.transport.before = true
  // 同步 h.transport.lose 的阶段状态，使后续读取反映本次处理结果
  h.transport.lose = false
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、posted、size 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.posted.size, 0)
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、calls 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.deepEqual(h.transport.calls[0], h.transport.calls[1])
  // 核对 h、transport、posted、size 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.posted.size, 1)
  // A later, explicitly reopened operation may use exactly the same amount with a fresh key.
  p.dialog.value = true
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、posted、size 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.posted.size, 2)
  // 核对 h、transport、calls、headers 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.notEqual(h.transport.calls[1].headers['Idempotency-Key'], h.transport.calls[2].headers['Idempotency-Key'])
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 2
}

// Simultaneous clicks cannot dispatch a second request while the first is waiting.
for (const sample of cases) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, sample)
  // 预留 release 的阶段状态，由实际命中的处理路径决定其内容
  let release
  // 同步 h.transport.wait 的阶段状态，使后续读取反映本次处理结果
  h.transport.wait = new Promise(resolve => { release = resolve })
  // 经 p.submit 准备 first，供后续回归核对使用
  const first = p.submit()
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 通过 h.store.retry 完成 check-quota-mutation-retries 此阶段的边界操作
  await h.store.retry()
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 1)
  // 通过 release 完成 check-quota-mutation-retries 此阶段的边界操作
  release()
  // 在 check-quota-mutation-retries 此阶段完成表达式求值，保留其声明的副作用
  await first
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Real validators reject empty/nonfinite amounts before creating a recovery record or calling the API.
for (const sample of cases) for (const amount of [null, '', 'NaN', 'Infinity', '-1', '0']) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, sample)
  // 同步 p.form.amount 的阶段状态，使后续读取反映本次处理结果
  p.form.amount = amount
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 0)
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending, null)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Reload, login changes and failed GETs exercise lifecycle behavior beyond the original button click.
{
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // 保存 original 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
  const original = h.transport.calls[0]
  // 经 harness 准备 restored，供后续回归核对使用
  const restored = harness('en', h.saved)
  // 同步 restored.transport.lose 的阶段状态，使后续读取反映本次处理结果
  restored.transport.lose = false
  // 通过 restored.store.retry 完成 check-quota-mutation-retries 此阶段的边界操作
  await restored.store.retry()
  // 核对 restored、transport、calls 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.deepEqual(restored.transport.calls[0], original)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}
{
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, cases[1])
  // 预留 release 的阶段状态，由实际命中的处理路径决定其内容
  let release
  // 同步 h.transport.wait 的阶段状态，使后续读取反映本次处理结果
  h.transport.wait = new Promise(resolve => { release = resolve })
  // 同步 h.transport.lose 的阶段状态，使后续读取反映本次处理结果
  h.transport.lose = false
  // 经 p.submit 准备 first，供后续回归核对使用
  const first = p.submit()
  // 同步 h.auth.user 的阶段状态，使后续读取反映本次处理结果
  h.auth.user = { id: 102 }
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending, null)
  // 通过 release 完成 check-quota-mutation-retries 此阶段的边界操作
  release()
  // 在 check-quota-mutation-retries 此阶段完成表达式求值，保留其声明的副作用
  await first
  // 核对 p、dialog、value 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(p.dialog.value, true, 'old login response must not finish new login UI')
  // 核对 h、messages、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.messages.length, 0)
  // 同步 h.auth.user 的阶段状态，使后续读取反映本次处理结果
  h.auth.user = { id: 101 }
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending, null)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}
// 逐项处理 cases，限定本轮处理的输入范围
for (const sample of [cases[1], cases[3]]) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, sample)
  // 同步 h.transport.lose 的阶段状态，使后续读取反映本次处理结果
  h.transport.lose = false
  // 同步 p.state.loadAccounts 的阶段状态，使后续读取反映本次处理结果
  p.state.loadAccounts = p.state.openProject = async () => { throw new Error('GET failed after POST succeeded') }
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending, null)
  // 核对 p、dialog、value 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(p.dialog.value, false)
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 1)
  // 核对 h、messages、includes、t 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.ok(h.messages.includes(h.t('common.quotaMutation.refreshFailed')))
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Malformed/unavailable storage must not silently regenerate a key; explicit reconciliation is guarded.
for (const raw of ['null', '[]', '{', '{"version":0}', '{"version":1,"action":"allocateQuota"}']) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness('zh-CN', new Map([['quota-mutation:v1:101:1', raw]]))
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // 核对 h、store、recoveryError 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.recoveryError, true)
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 0)
  // 核对 h、store、acknowledge 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.acknowledge('stale confirmation'), false)
  // 核对 h、store、acknowledge、recoveryToken 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.acknowledge(h.store.recoveryToken), true)
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 1)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}
{
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 同步 h.storage.setItem 的阶段状态，使后续读取反映本次处理结果
  h.storage.setItem = () => { throw new Error('Storage unavailable') }
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // 核对 h、store、recoveryError 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.recoveryError, true)
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 0)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}
{
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness()
  // 经 page 准备 p，供后续回归核对使用
  const p = page(h, cases[1])
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 保存 token 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
  const token = h.store.recoveryToken
  // 同步 h.auth.user 的阶段状态，使后续读取反映本次处理结果
  h.auth.user = { id: 102 }
  // 核对 h、store、acknowledge、token 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.acknowledge(token), false)
  // 同步 h.auth.user 的阶段状态，使后续读取反映本次处理结果
  h.auth.user = { id: 101 }
  // 同步 h.storage.removeItem 的阶段状态，使后续读取反映本次处理结果
  h.storage.removeItem = () => { throw new Error('Storage unavailable') }
  // 通过 h.store.retry 完成 check-quota-mutation-retries 此阶段的边界操作
  await h.store.retry()
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.ok(h.store.pending)
  // 核对 h、store、recoveryError 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.recoveryError, true)
  // 核对 h、transport、posted、size 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.posted.size, 1)
  // 通过 p.submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await p.submit()
  // 核对 h、transport、calls、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.transport.calls.length, 2)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// The actual recovery component keeps a cancelled confirmation and emits completion only after success.
for (const locale of ['zh-CN', 'en']) {
  // 经 harness 准备 h，供后续回归核对使用
  const h = harness(locale)
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // 固定 events 的成员与顺序，使后续处理有明确输入范围
  const events = []
  // 保存 rejectConfirmation 的阶段状态，供 check-quota-mutation-retries 后续判断与输出使用
  let rejectConfirmation = true
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(read('../src/components/governance/QuotaMutationRecovery.vue'), 'QuotaMutationRecovery', {
    ElMessageBox: { confirm: async () => { if (rejectConfirmation) throw new Error('cancel') } },
    useI18n: () => ({ t: h.t }), useQuotaMutationStore: () => h.store
  })
  // 经 component.setup 准备 controls，供后续回归核对使用
  const controls = component.setup({}, { expose() {}, emit: (...args) => events.push(args) })
  // 通过 controls.acknowledge 完成 check-quota-mutation-retries 此阶段的边界操作
  await controls.acknowledge()
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.ok(h.store.pending)
  // 通过 controls.retry 完成 check-quota-mutation-retries 此阶段的边界操作
  await controls.retry()
  // 核对 events、length 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(events.length, 1)
  // 核对 events 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(events[0][0], 'completed')
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // Restore a failed transport so explicit reconciliation, rather than success, clears this record.
  h.transport.lose = true
  // 通过 page(h, cases[1]).submit 完成 check-quota-mutation-retries 此阶段的边界操作
  await page(h, cases[1]).submit()
  // 同步 rejectConfirmation 的阶段状态，使后续读取反映本次处理结果
  rejectConfirmation = false
  // 通过 controls.acknowledge 完成 check-quota-mutation-retries 此阶段的边界操作
  await controls.acknowledge()
  // 核对 h、store、pending 满足 check-quota-mutation-retries 的回归契约，失败即停止验收
  assert.equal(h.store.pending, null)
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 3
}

// Integration tests request a temporary artifact; ordinary smoke runs produce no workspace output.
const outputIndex = process.argv.indexOf('--wire-output')
// 根据 outputIndex 区分处理路径，只推进当前适用的逻辑
if (outputIndex !== -1) writeFileSync(process.argv[outputIndex + 1], JSON.stringify(wireCases, null, 2))
// 通过 console.log 输出此处的诊断或检查结果
console.log(`quota mutation retry checks passed: ${checked} scenarios`)

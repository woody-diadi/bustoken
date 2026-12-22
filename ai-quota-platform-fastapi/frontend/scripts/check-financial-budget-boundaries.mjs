/** F12: run actual budget save and scope-change handlers with exact wire payload capture. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { reactive, ref } from 'vue'
// 复用 ../src/utils/financialBudgetInput.js 的正式接口，避免在本模块复制其实现
import { financialBudgetPayload } from '../src/utils/financialBudgetInput.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { validateComponent } from './helpers/vue.mjs'

// Compile the entire template, then execute unchanged production handlers with explicit API boundaries.
const source = readFileSync(new URL('../src/views/costing/CostManagement.vue', import.meta.url), 'utf8')
// 通过 validateComponent 完成 check-financial-budget-boundaries 此阶段的边界操作
validateComponent(source, 'CostManagement.vue')
// 保存 script 的阶段状态，供 check-financial-budget-boundaries 后续判断与输出使用
const script = parse(source).descriptor.scriptSetup.content
// 固定 names 的成员与顺序，使后续处理有明确输入范围
const names = ['saveBudget', 'onBudgetScopeChange', 'openBudgetDialog']
// 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 declarations，供后续回归核对使用
const declarations = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
  node.type === 'FunctionDeclaration' && names.includes(node.id.name))
// 核对 declarations、length 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
assert.equal(declarations.length, names.length)
// 经 declarations.map(node => script.slice(node.start, node… 准备 code，供后续回归核对使用
const code = declarations.map(node => script.slice(node.start, node.end)).join('\n')
// 核对 source 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
assert.match(source, /v-model="budgetForm.scope_type" @change="onBudgetScopeChange"/)
// 为 baseline 固定可复用的处理边界，调用时再执行函数体
const baseline = () => ({ scope_type: 'enterprise', department_id: null, project_id: null,
  period_start: new Date('2026-10-01T08:00:00+08:00'), period_end: new Date('2026-10-02T00:00:00Z'),
  planned_amount: '10', warning_ratio: '0.8' })

/** Observe real save side effects and bilingual feedback without contacting any server. */
function setup(language, patch = {}, failRequest = false) {
  // 经 JSON.parse 准备 messages，供后续回归核对使用
  const messages = JSON.parse(readFileSync(new URL('../src/locales/' + language + '/runtime.json', import.meta.url), 'utf8'))
  // 为 c 固定可复用的处理边界，调用时再执行函数体
  const c = key => {
    // 经 key.split('.').reduce 准备 value，供后续回归核对使用
    const value = key.split('.').reduce((object, part) => object?.[part], messages.costManagement)
    // 核对 value 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', language + '/' + key)
    // 将 value 交还调用方，结束本次处理路径
    return value
  }
  // API writes capture serialized JSON; rejection must keep the user's draft and dialog intact.
  const writes = [], errors = [], successes = []
  // 保存 reloads 的阶段状态，供 check-financial-budget-boundaries 后续判断与输出使用
  let reloads = 0
  // 固定 bindings 的成员与顺序，使后续处理有明确输入范围
  const bindings = { budgetForm: reactive({ ...baseline(), ...patch }), saving: ref(false), budgetDialog: ref(true),
    c, financialBudgetPayload, scopeBody: body => ({ ...body, enterprise_id: 1 }),
    costing: { createFinancialBudgetPeriod: async body => {
      // 经 writes.push 累积本轮成员，让后续处理使用完整列表
      writes.push(JSON.parse(JSON.stringify(body)))
      // 根据 failRequest 区分处理路径，只推进当前适用的逻辑
      if (failRequest) throw new Error('server rejected')
    } }, loadBudgets: async () => { reloads++ },
    ElMessage: { success: message => successes.push(message) }, fail: error => errors.push(error.message) }
  // 经 new Function(...Object.keys(bindings), code + '\nretur… 准备 handlers，供后续回归核对使用
  const handlers = new Function(...Object.keys(bindings), code + '\nreturn { saveBudget, onBudgetScopeChange, openBudgetDialog }')(
    ...Object.values(bindings))
  // 将 bindings、handlers、writes、errors、successes 交还调用方，结束本次处理路径
  return { ...bindings, ...handlers, writes, errors, successes, reloads: () => reloads }
}

// Invalid variants cover both interval endpoints, exact ratio precision and each possible scope association.
const invalid = [
  [{ period_end: new Date('2026-10-01T00:00:00Z') }, 'budgetIntervalInvalid'],
  [{ period_end: new Date('2026-09-30T00:00:00Z') }, 'budgetIntervalInvalid'],
  [{ scope_type: 'department' }, 'budgetDepartmentRequired'], [{ scope_type: 'project' }, 'budgetProjectRequired'],
  [{ scope_type: null }, 'budgetScopeInvalid'], [{ scope_type: 'unknown' }, 'budgetScopeInvalid'],
  [{ department_id: 10 }, 'budgetScopeInvalid'], [{ project_id: 20 }, 'budgetScopeInvalid'],
  [{ scope_type: 'department', department_id: 10, project_id: 20 }, 'budgetScopeInvalid'],
  [{ scope_type: 'project', department_id: 10, project_id: 20 }, 'budgetScopeInvalid']
]
// 逐项处理 ，限定本轮处理的输入范围
for (const field of ['period_start', 'period_end']) {
  // 逐项处理 undefined、Date、NaN，限定本轮处理的输入范围
  for (const value of [null, undefined, '', 0, true, false, [], {}, '2026-10-01', new Date(NaN),
    new Date('0999-01-01T00:00:00Z'), new Date('+010000-01-01T00:00:00Z')]) {
    // 经 invalid.push 累积本轮成员，让后续处理使用完整列表
    invalid.push([{ [field]: value }, 'budgetDatetimeInvalid'])
  }
}
// 逐项处理 undefined，限定本轮处理的输入范围
for (const value of [null, undefined, '', '0', '0.000000', '2', '-0.1', '1.0000001', 'NaN', 'Infinity', '1e-6', true, false, 1, [], {}]) {
  // 经 invalid.push 累积本轮成员，让后续处理使用完整列表
  invalid.push([{ warning_ratio: value }, 'budgetRatioInvalid'])
}
// 逐项处理 ，限定本轮处理的输入范围
for (const value of ['0.0000001', '0.1234567', '0.0000010000001']) invalid.push([{ warning_ratio: value }, 'budgetRatioPrecision'])
// 逐项处理 ，限定本轮处理的输入范围
for (const [scope, field, message] of [['department', 'department_id', 'budgetDepartmentRequired'], ['project', 'project_id', 'budgetProjectRequired']]) {
  // 逐项处理 undefined、Number、MAX_SAFE_INTEGER，限定本轮处理的输入范围
  for (const value of [undefined, null, 0, -1, true, false, '1', 1.5, Number.MAX_SAFE_INTEGER + 1, [], {}]) {
    // 经 invalid.push 累积本轮成员，让后续处理使用完整列表
    invalid.push([{ scope_type: scope, [field]: value }, message])
  }
}
// 逐项处理 undefined，限定本轮处理的输入范围
for (const value of [null, undefined, '', '-1', true, false, [], {}]) invalid.push([{ planned_amount: value }, 'budgetAmountInvalid'])
// 保存 checked 的阶段状态，供 check-financial-budget-boundaries 后续判断与输出使用
let checked = 0
// 固定 requests 的成员与顺序，使后续处理有明确输入范围
const requests = []
// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 逐项处理 invalid，限定本轮处理的输入范围
  for (const [patch, message] of invalid) {
    // 经 setup 准备 state，供后续回归核对使用
    const state = setup(language, patch)
    // 固定 before 的成员与顺序，使后续处理有明确输入范围
    const before = { ...state.budgetForm }
    // 通过 state.saveBudget 完成 check-financial-budget-boundaries 此阶段的边界操作
    await state.saveBudget()
    // 核对 state、writes 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.deepEqual(state.writes, [], language + '/' + message)
    // 核对 state、errors 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.deepEqual(state.errors, [state.c('messages.' + message)])
    // 核对 state、budgetDialog、value 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.equal(state.budgetDialog.value, true)
    // 核对 state、saving、value 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.equal(state.saving.value, false)
    // 核对 state、reloads 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.equal(state.reloads(), 0)
    // 核对 state、budgetForm 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
    assert.deepEqual({ ...state.budgetForm }, before)
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++
  }
  // 逐项处理 entries，限定本轮处理的输入范围
  for (const [index, ratio] of ['0.000001', '0.123456', '0.8', '1', '01.0000000', '0.8000000'].entries()) {
    // 逐项处理 department_id、project_id，限定本轮处理的输入范围
    for (const [scope, subject] of [['enterprise', {}], ['department', { department_id: 10 }], ['project', { project_id: 20 }]]) {
      // 同一范围的各比例用例使用不同期间，真实 MySQL 回放保留原有唯一约束。
      const start = new Date(Date.UTC(2026, 9, index + 1)), end = new Date(Date.UTC(2026, 9, index + 2))
      // 经 setup 准备 state，供后续回归核对使用
      const state = setup(language, { scope_type: scope, ...subject, warning_ratio: ratio, planned_amount: '0',
        period_start: start, period_end: end })
      // 通过 state.saveBudget 完成 check-financial-budget-boundaries 此阶段的边界操作
      await state.saveBudget()
      // 核对 state、writes、length 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes.length, 1)
      // 核对 state、writes、warning_ratio 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes[0].warning_ratio, ratio)
      // 核对 state、writes、planned_amount 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes[0].planned_amount, '0')
      // 核对 state、writes、period_start 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes[0].period_start, start.toISOString())
      // 核对 state、writes、period_end 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes[0].period_end, end.toISOString())
      // 核对 state、writes、department_id 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes[0].department_id, subject.department_id ?? null)
      // 核对 state、writes、project_id 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.writes[0].project_id, subject.project_id ?? null)
      // 核对 state、errors 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.deepEqual(state.errors, [])
      // 核对 state、budgetDialog、value 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.budgetDialog.value, false)
      // 核对 state、reloads 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
      assert.equal(state.reloads(), 1)
      // 根据 language 区分处理路径，只推进当前适用的逻辑
      if (language === 'zh-CN') requests.push(state.writes[0])
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    }
  }
  // Switching enterprise/department/project requires a fresh selection and never preserves a hidden old ID.
  const switched = setup(language, { scope_type: 'department', department_id: 10 })
  // 同步 switched.budgetForm.scope_type 的阶段状态，使后续读取反映本次处理结果
  switched.budgetForm.scope_type = 'project'
  // 通过 switched.onBudgetScopeChange 完成 check-financial-budget-boundaries 此阶段的边界操作
  switched.onBudgetScopeChange()
  // 核对 switched、budgetForm、department_id 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.budgetForm.department_id, null)
  // 核对 switched、budgetForm、project_id 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.budgetForm.project_id, null)
  // 通过 switched.saveBudget 完成 check-financial-budget-boundaries 此阶段的边界操作
  await switched.saveBudget()
  // 核对 switched、writes、length 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.writes.length, 0)
  // 同步 switched.budgetForm.project_id 的阶段状态，使后续读取反映本次处理结果
  switched.budgetForm.project_id = 20
  // 通过 switched.saveBudget 完成 check-financial-budget-boundaries 此阶段的边界操作
  await switched.saveBudget()
  // 核对 switched、writes、length 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.writes.length, 1)
  // 同步 switched.budgetForm.scope_type 的阶段状态，使后续读取反映本次处理结果
  switched.budgetForm.scope_type = 'enterprise'
  // 通过 switched.onBudgetScopeChange 完成 check-financial-budget-boundaries 此阶段的边界操作
  switched.onBudgetScopeChange()
  // 通过 switched.saveBudget 完成 check-financial-budget-boundaries 此阶段的边界操作
  await switched.saveBudget()
  // 核对 switched、writes、length 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.writes.length, 2)
  // 核对 switched、writes、project_id 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.writes[1].project_id, null)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
  // Failed saves retain the draft; reopening a fresh draft clears old IDs and restores the documented default.
  const rejected = setup(language, {}, true)
  // 通过 rejected.saveBudget 完成 check-financial-budget-boundaries 此阶段的边界操作
  await rejected.saveBudget()
  // 核对 rejected、budgetDialog、value 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(rejected.budgetDialog.value, true)
  // 核对 rejected、saving、value 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(rejected.saving.value, false)
  // 核对 rejected、reloads 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(rejected.reloads(), 0)
  // 核对 rejected、errors 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.deepEqual(rejected.errors, ['server rejected'])
  // 通过 switched.openBudgetDialog 完成 check-financial-budget-boundaries 此阶段的边界操作
  switched.openBudgetDialog()
  // 核对 switched、budgetForm、scope_type 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.budgetForm.scope_type, 'enterprise')
  // 核对 switched、budgetForm、project_id 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.budgetForm.project_id, null)
  // 核对 switched、budgetForm、warning_ratio 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.budgetForm.warning_ratio, '0.8')
  // 核对 switched、budgetForm、period_end 满足 check-financial-budget-boundaries 的回归契约，失败即停止验收
  assert.equal(switched.budgetForm.period_end, null)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// The MySQL acceptance replays these exact frontend bodies rather than inventing a separate payload shape.
if (process.argv.includes('--wire-json')) console.log(JSON.stringify({ checked, requests }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else console.log('Financial budget boundary checks passed: ' + checked + ' scenarios')

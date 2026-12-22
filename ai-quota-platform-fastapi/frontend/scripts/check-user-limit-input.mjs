/** Verify user-form limits with actual Vue handlers, translations and async-validator. */
// Execute production handlers with captured requests; no user records or services are touched.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { effectScope, ref } from 'vue'
// 复用 async-validator 的正式接口，避免在本模块复制其实现
import asyncValidator from 'async-validator'
// 复用 ../src/utils/errors.js 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../src/utils/errors.js'
// 复用 ../src/utils/formEvents.js 的正式接口，避免在本模块复制其实现
import { createEnterSubmitHandler } from '../src/utils/formEvents.js'
// 复用 ../src/utils/rateLimitInput.js 的正式接口，避免在本模块复制其实现
import { validRateLimitInput } from '../src/utils/rateLimitInput.js'
// 复用 ../src/utils/roles.js 的正式接口，避免在本模块复制其实现
import { assignableRoleValues } from '../src/utils/roles.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup, validateComponent } from './helpers/vue.mjs'

// Compile both real components and extract complete declarations, never copies of their logic.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 经 read 准备 pageSource，供后续回归核对使用
const pageSource = read('../src/views/platform/UserManagement.vue')
// 经 read 准备 dialogSource，供后续回归核对使用
const dialogSource = read('../src/views/platform/UserDialog.vue')
// 通过 validateComponent 完成 check-user-limit-input 此阶段的边界操作
validateComponent(pageSource, 'UserManagement.vue')
// 通过 validateComponent 完成 check-user-limit-input 此阶段的边界操作
validateComponent(dialogSource, 'UserDialog.vue')
// 保存 script 的阶段状态，供 check-user-limit-input 后续判断与输出使用
const script = parse(pageSource).descriptor.scriptSetup.content
// 固定 names 的成员与顺序，使后续处理有明确输入范围
const names = ['needsDepartmentRole', 'normalizeProfileText', 'userRules', 'prepareSubmitData', 'submitUser']
// 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 declarations，供后续回归核对使用
const declarations = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
  node.type === 'VariableDeclaration' && node.declarations.some(item => names.includes(item.id.name)))
// 核对 declarations、length 满足 check-user-limit-input 的回归契约，失败即停止验收
assert.equal(declarations.length, names.length)
// 经 declarations.map(node => script.slice(node.start, node… 准备 pageCode，供后续回归核对使用
const pageCode = declarations.map(node => script.slice(node.start, node.end)).join('\n')
// 保存 Schema 的阶段状态，供 check-user-limit-input 后续判断与输出使用
const Schema = asyncValidator.default || asyncValidator

/** Instantiate actual submission code with a valid user and observable external effects. */
function setup(language, editing, canEdit = true) {
  // Resolve real bilingual field/error copy so missing translations fail the regression.
  const messages = Object.assign({}, ...['users', 'rate_limits', 'common'].map(name =>
    JSON.parse(read(`../src/locales/${language}/${name}.json`))))
  // 为 t 固定可复用的处理边界，调用时再执行函数体
  const t = (key, params = {}) => {
    // 经 key.split('.').reduce 准备 value，供后续回归核对使用
    const value = key.split('.').reduce((current, part) => current?.[part], messages)
    // 核对 value 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', `${language}: missing ${key}`)
    // 将 value、replace、_、name、String 交还调用方，结束本次处理路径
    return value.replace(/\{(\w+)\}/g, (_, name) => String(params[name]))
  }
  // Only successful writes update the saved fixture; rejected input must leave its limits intact.
  const saved = { id: 7, requests_per_minute: 60, max_concurrency: 5 }
  // 固定 writes 的成员与顺序，使后续处理有明确输入范围；固定 errors 的成员与顺序，使后续处理有明确输入范围；固定 successes 的成员与顺序，使后续处理有明确输入范围
  const writes = [], errors = [], successes = []
  // 保存 reloads 的阶段状态，供 check-user-limit-input 后续判断与输出使用
  let reloads = 0
  // 为 send 固定可复用的处理边界，调用时再执行函数体
  const send = async (method, path, body) => {
    // 经 writes.push 累积本轮成员，让后续处理使用完整列表
    writes.push({ method, path, body })
    // 通过 Object.assign 完成 check-user-limit-input 此阶段的边界操作
    Object.assign(saved, body)
    // 将 code 交还调用方，结束本次处理路径
    return { code: 200 }
  }
  // Vue refs preserve the actual loading/dialog state transitions in submitUser.
  const bindings = {
    t, validRateLimitInput, getErrorMessage: errorMessage,
    authStore: { isAdmin: true, isEnterpriseOwner: false },
    userForm: ref({ ...saved, username: 'limit-user', role: 'employee', is_active: true }),
    isEdit: ref(editing), canEditLimits: ref(canEdit), submitting: ref(false), dialogVisible: ref(true),
    request: { post: (path, body) => send('post', path, body), put: (path, body) => send('put', path, body) },
    ElMessage: { error: value => errors.push(value), success: value => successes.push(value) },
    fetchUsers: async () => { reloads++ }
  }
  // 经 new Function(...Object.keys(bindings), `${pageCode}\nr… 准备 page，供后续回归核对使用
  const page = new Function(...Object.keys(bindings), `${pageCode}\nreturn {${names.join(',')}}`)(
    ...Object.values(bindings))
  // 将 page、bindings、saved、writes、errors 交还调用方，结束本次处理路径
  return { ...page, ...bindings, saved, writes, errors, successes, reloads: () => reloads }
}

/** Connect the actual dialog's save event to the real parent submission handler. */
function setupDialog(state) {
  // The form validator uses the same rules that the parent passes to Element Plus.
  const component = compileSetup(dialogSource, 'UserDialog.vue', {
    LazyRemoteSelect: {}, NumericInput: {}, RoleSelect: {}, useI18n: () => ({ t: state.t }),
    createEnterSubmitHandler, assignableRoleValues
  })
  // 经 effectScope 准备 scope，供后续回归核对使用
  const scope = effectScope()
  // 固定 pending 的成员与顺序，使后续处理有明确输入范围
  const pending = []
  // 经 scope.run 准备 view，供后续回归核对使用
  const view = scope.run(() => component.setup({
    userForm: state.userForm.value, authStore: state.authStore, userRules: state.userRules,
    modelValue: true, isEdit: true, canEditLimits: true
  }, {
    // 定义方法 expose，由调用方按声明参数触发
    expose() {},
    // 定义方法 emit，由调用方按声明参数触发
    emit(name, value) {
      // The child updates its parent's snapshot before emitting the save event.
      if (name === 'update:userForm') state.userForm.value = value
      // 根据 name 区分处理路径，只推进当前适用的逻辑
      if (name === 'saved') pending.push(state.submitUser())
    }
  }))
  // 经 Object.fromEntries 准备 rules，供后续回归核对使用
  const rules = Object.fromEntries(['requests_per_minute', 'max_concurrency'].map(field =>
    [field, state.userRules[field]]))
  // 同步 view.userFormRef.value 的阶段状态，使后续读取反映本次处理结果
  view.userFormRef.value = { validate: () => new Schema(rules).validate(view.localForm.value) }
  // 将 view、pending、close、scope、stop 交还调用方，结束本次处理路径
  return { view, pending, close: () => scope.stop() }
}

// Exercise both fields, both languages and create/update; rejection must occur before numeric coercion.
let checked = 0
// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const editing of [false, true]) {
    // 逐项处理 ，限定本轮处理的输入范围
    for (const [field, maximum] of [['requests_per_minute', 1000000], ['max_concurrency', 100000]]) {
      // Include explicit zero, both bounds, whitespace, non-finite numbers and integer-only restrictions.
      const invalid = [null, undefined, '', ' \t ', -1, '-1', 1.5, '1.5', NaN, Infinity, -Infinity,
        '1e2', 'abc', false, maximum + 1, String(maximum + 1)]
      // 固定 valid 的成员与顺序，使后续处理有明确输入范围
      const valid = [0, '0', 1, '1', 60, ' 24 ', maximum, String(maximum)]
      // 逐项处理 invalid、valid，限定本轮处理的输入范围
      for (const [accepted, values] of [[false, invalid], [true, valid]]) {
        // 逐项处理 values，限定本轮处理的输入范围
        for (const value of values) {
          // 经 setup 准备 state，供后续回归核对使用
          const state = setup(language, editing)
          // 同步 state.userForm.value[field] 的阶段状态，使后续读取反映本次处理结果
          state.userForm.value[field] = value
          // 经 Schema 准备 schema，供后续回归核对使用
          const schema = new Schema({ [field]: state.userRules[field] })
          // 保存 description 的阶段状态，供 check-user-limit-input 后续判断与输出使用
          const description = `${language}/${editing}/${field}/${String(value)}`
          // Both pages share this predicate; actual form rules must agree on every submitted value.
          assert.equal(validRateLimitInput(value, maximum), accepted, description)
          // 根据 accepted 区分处理路径，只推进当前适用的逻辑
          if (accepted) await schema.validate(state.userForm.value)
          // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
          else await assert.rejects(schema.validate(state.userForm.value), description)
          // 通过 state.submitUser 完成 check-user-limit-input 此阶段的边界操作
          await state.submitUser()
          // 核对 state、submitting、value 满足 check-user-limit-input 的回归契约，失败即停止验收
          assert.equal(state.submitting.value, false, description)
          // 根据 accepted 区分处理路径，只推进当前适用的逻辑
          if (accepted) {
            // Explicit zeros and integers reach the API as numbers, with the sibling field preserved.
            assert.equal(state.writes.length, 1, description)
            // 核对 state、writes、method 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.writes[0].method, editing ? 'put' : 'post')
            // 核对 state、writes、path 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.writes[0].path, editing ? '/users/7' : '/users')
            // 核对 state、writes、body、field 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.writes[0].body[field], Number(value))
            // 保存 sibling 的阶段状态，供 check-user-limit-input 后续判断与输出使用
            const sibling = field === 'requests_per_minute' ? 'max_concurrency' : 'requests_per_minute'
            // 核对 state、writes、body、sibling 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.writes[0].body[sibling], sibling === 'max_concurrency' ? 5 : 60)
            // 核对 state、errors 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.deepEqual(state.errors, [])
            // 核对 state、dialogVisible、value 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.dialogVisible.value, false)
            // 核对 state、reloads 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.reloads(), 1)
          // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
          } else {
            // Bypassing the dialog cannot disable existing limits or erase the user's invalid draft.
            assert.deepEqual(state.writes, [], description)
            // 核对 state、saved 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.deepEqual(state.saved, { id: 7, requests_per_minute: 60, max_concurrency: 5 })
            // 核对 state、errors、length 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.errors.length, 1)
            // 核对 state、errors 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.errors[0], state.userRules[field][0].message())
            // 核对 state、userForm、value、field 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.userForm.value[field], value)
            // 核对 state、dialogVisible、value 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.dialogVisible.value, true)
            // 核对 state、reloads 满足 check-user-limit-input 的回归契约，失败即停止验收
            assert.equal(state.reloads(), 0)
          }
          // 推进 checked 的累计状态，将本轮处理计入后续判断
          checked++
        }
      }
    }
    // Two empty fields cannot turn into two zeroes in one request.
    const empty = setup(language, editing)
    // 通过 Object.assign 完成 check-user-limit-input 此阶段的边界操作
    Object.assign(empty.userForm.value, { requests_per_minute: null, max_concurrency: '' })
    // 通过 empty.submitUser 完成 check-user-limit-input 此阶段的边界操作
    await empty.submitUser()
    // 核对 empty、writes 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.deepEqual(empty.writes, [])
    // 核对 empty、errors、length 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(empty.errors.length, 1)
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++
    // Hidden limits must remain omitted instead of blocking an otherwise permitted user edit.
    const hidden = setup(language, editing, false)
    // 通过 Object.assign 完成 check-user-limit-input 此阶段的边界操作
    Object.assign(hidden.userForm.value, { requests_per_minute: null, max_concurrency: null })
    // 通过 hidden.submitUser 完成 check-user-limit-input 此阶段的边界操作
    await hidden.submitUser()
    // 核对 hidden、writes、length 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(hidden.writes.length, 1)
    // 核对 Object、hasOwn、hidden、writes、body 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(Object.hasOwn(hidden.writes[0].body, 'requests_per_minute'), false)
    // 核对 Object、hasOwn、hidden、writes、body 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(Object.hasOwn(hidden.writes[0].body, 'max_concurrency'), false)
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++
  }
  // Validate the child-to-parent save flow, including correction after a rejected empty field.
  const state = setup(language, true)
  // 经 setupDialog 准备 dialog，供后续回归核对使用
  const dialog = setupDialog(state)
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 同步 dialog.view.localForm.value.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
    dialog.view.localForm.value.requests_per_minute = ''
    // 通过 dialog.view.handleSave 完成 check-user-limit-input 此阶段的边界操作
    await dialog.view.handleSave()
    // 核对 dialog、pending 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.deepEqual(dialog.pending, [])
    // 核对 state、writes 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.deepEqual(state.writes, [])
    // 核对 state、saved、requests_per_minute 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(state.saved.requests_per_minute, 60)
    // 同步 dialog.view.localForm.value.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
    dialog.view.localForm.value.requests_per_minute = '0'
    // 通过 dialog.view.handleSave 完成 check-user-limit-input 此阶段的边界操作
    await dialog.view.handleSave()
    // 通过 Promise.all 完成 check-user-limit-input 此阶段的边界操作
    await Promise.all(dialog.pending)
    // 核对 state、writes、length 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(state.writes.length, 1)
    // 核对 state、saved、requests_per_minute 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(state.saved.requests_per_minute, 0)
    // 核对 state、saved、max_concurrency 满足 check-user-limit-input 的回归契约，失败即停止验收
    assert.equal(state.saved.max_concurrency, 5)
    // 同步 checked 的阶段状态，使后续读取反映本次处理结果
    checked += 2
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // Dispose the actual dialog watchers so each language remains an independent scenario.
    dialog.close()
  }
}
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${checked} user limit scenarios passed: bilingual form rules, guarded requests and dialog save flow.`)

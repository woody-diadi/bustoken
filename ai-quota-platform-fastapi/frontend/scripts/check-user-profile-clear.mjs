/** F05: execute real dialog validation and submission through JSON serialization. */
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

// Extract production declarations; assertions describe the contract independently of the implementation.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 经 read 准备 source，供后续回归核对使用
const source = read('../src/views/platform/UserManagement.vue')
// 经 read 准备 dialogSource，供后续回归核对使用
const dialogSource = read('../src/views/platform/UserDialog.vue')
// 通过 validateComponent 完成 check-user-profile-clear 此阶段的边界操作
validateComponent(source, 'UserManagement.vue')
// 通过 validateComponent 完成 check-user-profile-clear 此阶段的边界操作
validateComponent(dialogSource, 'UserDialog.vue')
// 保存 script 的阶段状态，供 check-user-profile-clear 后续判断与输出使用
const script = parse(source).descriptor.scriptSetup.content
// 固定 names 的成员与顺序，使后续处理有明确输入范围
const names = ['needsDepartmentRole', 'normalizeProfileText', 'userRules', 'prepareSubmitData', 'submitUser']
// 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 declarations，供后续回归核对使用
const declarations = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
  node.type === 'VariableDeclaration' && node.declarations.some(item => names.includes(item.id.name)))
// 经 declarations.map(node => script.slice(node.start, node… 准备 pageCode，供后续回归核对使用
const pageCode = declarations.map(node => script.slice(node.start, node.end)).join('\n')
// 保存 Schema 的阶段状态，供 check-user-profile-clear 后续判断与输出使用
const Schema = asyncValidator.default || asyncValidator
// 固定 initial 的成员与顺序，使后续处理有明确输入范围
const initial = { email: 'old@example.test', employee_no: 'EMP-OLD', position: 'Engineer' }
// 固定 fresh 的成员与顺序，使后续处理有明确输入范围
const fresh = { email: 'new@example.test', employee_no: 'EMP-NEW', position: 'Senior Engineer' }

/** Connect the real child save event to the real parent handler and capture serialized HTTP bodies. */
function setup(language, editing) {
  // Both language packs participate in the same validation and success flow.
  const messages = Object.assign({}, ...['users', 'rate_limits', 'common'].map(name =>
    JSON.parse(read(`../src/locales/${language}/${name}.json`))))
  // 为 t 固定可复用的处理边界，调用时再执行函数体
  const t = (key, params = {}) => {
    // 经 key.split('.').reduce 准备 value，供后续回归核对使用
    const value = key.split('.').reduce((current, part) => current?.[part], messages)
    // 核对 value 满足 check-user-profile-clear 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', `missing ${language}/${key}`)
    // 将 value、replace、_、name、String 交还调用方，结束本次处理路径
    return value.replace(/\{(\w+)\}/g, (_, name) => String(params[name]))
  }
  // 固定 writes 的成员与顺序，使后续处理有明确输入范围；固定 errors 的成员与顺序，使后续处理有明确输入范围；固定 successes 的成员与顺序，使后续处理有明确输入范围；固定 pending 的成员与顺序，使后…
  const writes = [], errors = [], successes = [], pending = []
  // 保存 reloads 的阶段状态，供 check-user-profile-clear 后续判断与输出使用
  let reloads = 0
  // 为 send 固定可复用的处理边界，调用时再执行函数体
  const send = async (method, path, body) => {
    // JSON round-tripping is essential: undefined disappears before the backend receives the request.
    writes.push({ method, path, body: JSON.parse(JSON.stringify(body)) })
    // 将 code 交还调用方，结束本次处理路径
    return { code: 200 }
  }
  // 固定 bindings 的成员与顺序，使后续处理有明确输入范围
  const bindings = {
    t, validRateLimitInput, getErrorMessage: errorMessage,
    authStore: { isAdmin: false, isEnterpriseOwner: true },
    userForm: ref({ ...initial, id: 103, username: 'f05-user', password: editing ? '' : 'f05-test-password',
      role: 'employee', department_id: 10, is_active: true, requests_per_minute: 60, max_concurrency: 5 }),
    isEdit: ref(editing), canEditLimits: ref(true), submitting: ref(false), dialogVisible: ref(true),
    request: { post: (path, body) => send('post', path, body), put: (path, body) => send('put', path, body) },
    ElMessage: { error: value => errors.push(value), success: value => successes.push(value) },
    fetchUsers: async () => { reloads++ }
  }
  // 经 new Function(...Object.keys(bindings), `${pageCode}\nr… 准备 page，供后续回归核对使用
  const page = new Function(...Object.keys(bindings), `${pageCode}\nreturn { userRules, submitUser }`)(
    ...Object.values(bindings))
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(dialogSource, 'UserDialog.vue', {
    LazyRemoteSelect: {}, NumericInput: {}, RoleSelect: {}, useI18n: () => ({ t }),
    createEnterSubmitHandler, assignableRoleValues
  })
  // 经 effectScope 准备 scope，供后续回归核对使用
  const scope = effectScope()
  // 经 scope.run 准备 view，供后续回归核对使用
  const view = scope.run(() => component.setup({
    userForm: bindings.userForm.value, authStore: bindings.authStore, userRules: page.userRules,
    modelValue: true, isEdit: editing, canEditLimits: true
  }, {
    // 定义方法 expose，由调用方按声明参数触发
    expose() {},
    // 定义方法 emit，由调用方按声明参数触发
    emit(name, value) {
      // The production dialog emits the edited snapshot before requesting the save.
      if (name === 'update:userForm') bindings.userForm.value = value
      // 根据 name 区分处理路径，只推进当前适用的逻辑
      if (name === 'saved') pending.push(page.submitUser())
    }
  }))
  // 经 Object.fromEntries 准备 rules，供后续回归核对使用
  const rules = Object.fromEntries(['email', 'requests_per_minute', 'max_concurrency'].map(field =>
    [field, page.userRules[field]]))
  // 同步 view.userFormRef.value 的阶段状态，使后续读取反映本次处理结果
  view.userFormRef.value = { validate: () => new Schema(rules).validate(view.localForm.value) }
  // 将 bindings、view、writes、errors、successes 交还调用方，结束本次处理路径
  return { ...bindings, view, writes, errors, successes, reloads: () => reloads, close: () => scope.stop(),
    save: async () => { await view.handleSave(); await Promise.all(pending) } }
}

// Missing values keep omission semantics; explicit blank/null values must survive as JSON null.
let checked = 0
// 固定 requests 的成员与顺序，使后续处理有明确输入范围
const requests = {}
// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const editing of [false, true]) {
    // 逐项处理 Object、keys、initial，限定本轮处理的输入范围
    for (const field of Object.keys(initial)) {
      // 固定 cases 的成员与顺序，使后续处理有明确输入范围
      const cases = [
        ['omitted', undefined, undefined], ['undefined', undefined, undefined], ['null', null, null],
        ['empty', '', null], ['whitespace', ' \t\n\u3000 ', null],
        ['unchanged', initial[field], initial[field]], ['new', ` ${fresh[field]} `, fresh[field]]
      ]
      // 逐项处理 cases，限定本轮处理的输入范围
      for (const [name, value, expected] of cases) {
        // 经 setup 准备 state，供后续回归核对使用
        const state = setup(language, editing)
        // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
        try {
          // Edit the actual child form, preserving all sibling fields and existing numeric limits.
          if (name === 'omitted') delete state.view.localForm.value[field]
          // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
          else state.view.localForm.value[field] = value
          // 通过 state.save 完成 check-user-profile-clear 此阶段的边界操作
          await state.save()
          // 保存 label 的阶段状态，供 check-user-profile-clear 后续判断与输出使用
          const label = `${language}/${editing}/${field}/${name}`
          // 核对 state、writes、length 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(state.writes.length, 1, label)
          // 保存 write 的阶段状态，供 check-user-profile-clear 后续判断与输出使用
          const write = state.writes[0]
          // 核对 write、method 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(write.method, editing ? 'put' : 'post', label)
          // 核对 write、path 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(write.path, editing ? '/users/103' : '/users', label)
          // 核对 Object、hasOwn、write、body、field 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(Object.hasOwn(write.body, field), expected !== undefined, label)
          // 核对 write、body、field 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(write.body[field], expected, label)
          // 逐项处理 Object、keys、initial、filter、key，限定本轮处理的输入范围
          for (const sibling of Object.keys(initial).filter(key => key !== field)) {
            // 核对 write、body、sibling 满足 check-user-profile-clear 的回归契约，失败即停止验收
            assert.equal(write.body[sibling], initial[sibling], label)
          }
          // 核对 write、body、requests_per_minute 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(write.body.requests_per_minute, 60)
          // 核对 write、body、max_concurrency 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(write.body.max_concurrency, 5)
          // 核对 Object、hasOwn、write、body 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(Object.hasOwn(write.body, 'password'), !editing)
          // 核对 state、errors 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.deepEqual(state.errors, [])
          // 核对 state、successes、length 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(state.successes.length, 1)
          // 核对 state、reloads 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(state.reloads(), 1)
          // 核对 state、dialogVisible、value 满足 check-user-profile-clear 的回归契约，失败即停止验收
          assert.equal(state.dialogVisible.value, false)
          // 推进 checked 的累计状态，将本轮处理计入后续判断
          checked++
        // 无论受保护步骤成功或失败，均在此完成最终收尾
        } finally { state.close() }
      }
    }
    // Whitespace handling must not weaken validation for genuinely malformed email addresses.
    const invalid = setup(language, editing)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 同步 invalid.view.localForm.value.email 的阶段状态，使后续读取反映本次处理结果
      invalid.view.localForm.value.email = ' not-an-email '
      // 通过 invalid.save 完成 check-user-profile-clear 此阶段的边界操作
      await invalid.save()
      // 核对 invalid、writes 满足 check-user-profile-clear 的回归契约，失败即停止验收
      assert.deepEqual(invalid.writes, [])
      // 核对 invalid、dialogVisible、value 满足 check-user-profile-clear 的回归契约，失败即停止验收
      assert.equal(invalid.dialogVisible.value, true)
      // 核对 invalid、reloads 满足 check-user-profile-clear 的回归契约，失败即停止验收
      assert.equal(invalid.reloads(), 0)
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { invalid.close() }
    // Retain real create/update request bodies for the MySQL round-trip acceptance test.
    const blank = setup(language, editing)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 通过 Object.assign 完成 check-user-profile-clear 此阶段的边界操作
      Object.assign(blank.view.localForm.value, { email: '', employee_no: ' \t ', position: null })
      // 通过 blank.save 完成 check-user-profile-clear 此阶段的边界操作
      await blank.save()
      // 核对 blank、writes、length 满足 check-user-profile-clear 的回归契约，失败即停止验收
      assert.equal(blank.writes.length, 1)
      // 逐项处理 Object、keys、initial，限定本轮处理的输入范围
      for (const field of Object.keys(initial)) assert.equal(blank.writes[0].body[field], null)
      // 同步 requests[editing ? 'update' : 'create'] 的阶段状态，使后续读取反映本次处理结果
      requests[editing ? 'update' : 'create'] = blank.writes[0]
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { blank.close() }
  }
}

// Structured stdout allows isolated backend acceptance to reuse the exact frontend-generated JSON.
if (process.argv.includes('--wire-json')) console.log(JSON.stringify({ checked, requests }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else console.log(`User profile clear checks passed: ${checked} scenarios`)

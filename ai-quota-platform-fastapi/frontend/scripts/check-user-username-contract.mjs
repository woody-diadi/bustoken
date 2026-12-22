/** F11: verify actual dialog rules, save events and JSON against the username contract. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { createSSRApp, effectScope, h, nextTick, reactive, ref } from 'vue'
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
import { compileComponent, compileSetup, validateComponent } from './helpers/vue.mjs'

// Execute production declarations; expected acceptance is specified independently below.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 经 read 准备 source，供后续回归核对使用
const source = read('../src/views/platform/UserManagement.vue')
// 经 read 准备 dialogSource，供后续回归核对使用
const dialogSource = read('../src/views/platform/UserDialog.vue')
// 通过 validateComponent 完成 check-user-username-contract 此阶段的边界操作
validateComponent(source, 'UserManagement.vue')
// 通过 validateComponent 完成 check-user-username-contract 此阶段的边界操作
validateComponent(dialogSource, 'UserDialog.vue')
// 保存 script 的阶段状态，供 check-user-username-contract 后续判断与输出使用
const script = parse(source).descriptor.scriptSetup.content
// 固定 names 的成员与顺序，使后续处理有明确输入范围
const names = ['needsDepartmentRole', 'normalizeProfileText', 'userRules', 'prepareSubmitData', 'submitUser']
// 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 declarations，供后续回归核对使用
const declarations = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
  node.type === 'VariableDeclaration' && node.declarations.some(item => names.includes(item.id.name)))
// 经 declarations.map(node => script.slice(node.start, node… 准备 pageCode，供后续回归核对使用
const pageCode = declarations.map(node => script.slice(node.start, node.end)).join('\n')
// 保存 Schema 的阶段状态，供 check-user-username-contract 后续判断与输出使用
const Schema = asyncValidator.default || asyncValidator
// 固定 passthrough 的成员与顺序，使后续处理有明确输入范围
const passthrough = { inheritAttrs: false, setup: (_, { slots }) => () => h('div', slots.default?.()) }

/** Prepare the actual parent handler with observable transport and bilingual messages. */
function createPage(language, editing, username) {
  // Load every namespace used by the rendered dialog; missing translations fail immediately.
  const messages = Object.assign({}, ...['users', 'rate_limits', 'common'].map(name =>
    JSON.parse(read(`../src/locales/${language}/${name}.json`))))
  // 为 t 固定可复用的处理边界，调用时再执行函数体
  const t = (key, params = {}) => {
    // 经 key.split('.').reduce 准备 value，供后续回归核对使用
    const value = key.split('.').reduce((current, part) => current?.[part], messages)
    // 核对 value 满足 check-user-username-contract 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', `missing ${language}/${key}`)
    // 将 value、replace、_、name、String 交还调用方，结束本次处理路径
    return value.replace(/\{(\w+)\}/g, (_, name) => String(params[name]))
  }
  // Retain the wire body, including omission semantics, rather than only checking a rule object.
  const writes = [], errors = [], successes = []
  // 为 send 固定可复用的处理边界，调用时再执行函数体
  const send = async (method, path, body) => {
    // 经 writes.push 累积本轮成员，让后续处理使用完整列表
    writes.push({ method, path, body: JSON.parse(JSON.stringify(body)) })
    // 将 code 交还调用方，结束本次处理路径
    return { code: 200 }
  }
  // 固定 bindings 的成员与顺序，使后续处理有明确输入范围
  const bindings = {
    t, validRateLimitInput, getErrorMessage: errorMessage,
    authStore: { isAdmin: true, isEnterpriseOwner: false },
    userForm: ref({ id: 103, username, password: 'f11-test-password', email: 'f11@example.test',
      employee_no: '', position: 'Engineer', role: 'employee', enterprise_id: 1, department_id: 10,
      is_active: true, requests_per_minute: 60, max_concurrency: 5 }),
    isEdit: ref(editing), canEditLimits: ref(true), submitting: ref(false), dialogVisible: ref(true),
    request: { post: (path, body) => send('post', path, body), put: (path, body) => send('put', path, body) },
    ElMessage: { error: value => errors.push(value), success: value => successes.push(value) },
    fetchUsers: async () => {}
  }
  // 经 new Function(...Object.keys(bindings), `${pageCode}\nr… 准备 page，供后续回归核对使用
  const page = new Function(...Object.keys(bindings), `${pageCode}\nreturn { userRules, submitUser }`)(
    ...Object.values(bindings))
  // 将 bindings、page、writes、errors、successes 交还调用方，结束本次处理路径
  return { ...bindings, page, writes, errors, successes }
}

/** Capture rules and registered fields from the compiled production template, not a test copy. */
async function renderedForm(state) {
  // 固定 captured 的成员与顺序，使后续处理有明确输入范围
  const captured = { fields: [], inputs: [] }
  // 经 compileComponent 准备 component，供后续回归核对使用
  const component = compileComponent(dialogSource, 'UserDialog.vue', { bindings: state.dependencies })
  // 经 createSSRApp 准备 app，供后续回归核对使用
  const app = createSSRApp(component, { ...state.props, userForm: state.view.localForm.value })
  // Presentation stubs preserve slots; validation below uses the same async-validator as Element Plus.
  for (const name of ['ElDialog', 'ElOption', 'ElSwitch', 'ElButton']) app.component(name, passthrough)
  // 通过 app.component 完成 check-user-username-contract 此阶段的边界操作
  app.component('ElForm', { inheritAttrs: false, props: ['rules', 'model'], setup(props, { slots }) {
    // 同步 captured.rules 的阶段状态，使后续读取反映本次处理结果
    captured.rules = props.rules
    // 同步 captured.model 的阶段状态，使后续读取反映本次处理结果
    captured.model = props.model
    // 将 h、slots、default 交还调用方，结束本次处理路径
    return () => h('form', slots.default?.())
  } })
  // 通过 app.component 完成 check-user-username-contract 此阶段的边界操作
  app.component('ElFormItem', { inheritAttrs: false, props: ['prop'], setup(props, { slots }) {
    // 根据 props、prop 区分处理路径，只推进当前适用的逻辑
    if (props.prop) captured.fields.push(props.prop)
    // 将 h、slots、default 交还调用方，结束本次处理路径
    return () => h('label', slots.default?.())
  } })
  // 通过 app.component 完成 check-user-username-contract 此阶段的边界操作
  app.component('ElInput', { inheritAttrs: false, props: ['modelValue', 'disabled', 'maxlength'], setup(props) {
    // 经 captured.inputs.push 累积本轮成员，让后续处理使用完整列表
    captured.inputs.push({ ...props })
    // 将 h 交还调用方，结束本次处理路径
    return () => h('input')
  } })
  // 通过 renderToString 完成 check-user-username-contract 此阶段的边界操作
  await renderToString(app)
  // 将 captured 交还调用方，结束本次处理路径
  return captured
}

/** Connect the compiled child's save action to the parent and preserve reactive mode changes. */
function setup(language, editing, username) {
  // 经 createPage 准备 state，供后续回归核对使用
  const state = createPage(language, editing, username)
  // 固定 dependencies 的成员与顺序，使后续处理有明确输入范围
  const dependencies = { LazyRemoteSelect: passthrough, RoleSelect: passthrough,
    useI18n: () => ({ t: state.t }), createEnterSubmitHandler, assignableRoleValues }
  // 将 props 纳入响应式状态，使界面跟随其变化更新
  const props = reactive({ userForm: state.userForm.value, authStore: state.authStore,
    userRules: state.page.userRules, isEdit: editing, modelValue: true, canEditLimits: true,
    enterpriseList: [], departmentList: [], customRoleOptions: [], showDepartmentSelect: true })
  // 固定 pending 的成员与顺序，使后续处理有明确输入范围；固定 validationErrors 的成员与顺序，使后续处理有明确输入范围；经 effectScope 准备 scope，供后续回归核对使用
  const pending = [], validationErrors = [], scope = effectScope()
  // 经 scope.run 准备 view，供后续回归核对使用
  const view = scope.run(() => compileSetup(dialogSource, 'UserDialog.vue', dependencies).setup(props, {
    // 定义方法 expose，由调用方按声明参数触发
    expose() {}, emit(name, value) {
      // 根据 name 区分处理路径，只推进当前适用的逻辑
      if (name === 'update:userForm') state.userForm.value = value
      // 根据 name 区分处理路径，只推进当前适用的逻辑
      if (name === 'saved') pending.push(state.page.submitUser())
    }
  }))
  // Rendering catches a missing :rules binding; setup rules additionally verify cached mode transitions.
  Object.assign(state, { props, dependencies, view, validationErrors })
  // 同步 view.userFormRef.value 的阶段状态，使后续读取反映本次处理结果
  view.userFormRef.value = { validate: async () => {
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 经 renderedForm 准备 form，供后续回归核对使用
      const form = await renderedForm(state)
      // 核对 form、rules 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.deepEqual(form.rules, view.formRules.value)
      // 核对 Boolean、form、inputs、disabled 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(Boolean(form.inputs[0].disabled), props.isEdit)
      // 核对 form、inputs、maxlength 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(form.inputs[0].maxlength, undefined, 'native maxlength must not truncate emoji')
      // Element Plus removes trigger metadata before passing each rule to async-validator.
      const rules = Object.fromEntries(form.fields.filter(field => form.rules[field]?.length)
        .map(field => [field, form.rules[field].map(({ trigger, ...rule }) => rule)]))
      // 通过 new Schema(rules).validate 完成 check-user-username-contract 此阶段的边界操作
      await new Schema(rules).validate(view.localForm.value)
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // The production handler swallows validation rejection; test infrastructure errors must remain visible.
      if (Array.isArray(error.errors)) validationErrors.push(...error.errors)
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else state.unexpectedError = error
      // 将此路径的失败交给调用方处理，避免按成功状态继续推进
      throw error
    }
  } }
  // 将 state、close、scope、stop、save 交还调用方，结束本次处理路径
  return { ...state, close: () => scope.stop(), save: async () => {
    // 通过 view.handleSave 完成 check-user-username-contract 此阶段的边界操作
    await view.handleSave()
    // 通过 Promise.all 完成 check-user-username-contract 此阶段的边界操作
    await Promise.all(pending)
    // 根据 state、unexpectedError 区分处理路径，只推进当前适用的逻辑
    if (state.unexpectedError) throw state.unexpectedError
  } }
}

// Null, missing and wrong JSON types must fail without coercion, trimming or a write request.
const cases = [
  ['missing', undefined, false], ['null', null, false], ['empty', '', false],
  ['number', 1, false], ['boolean', true, false], ['array', ['a'], false], ['object', {}, false],
  ['space', ' ', true], ['padded', ' a ', true],
  ['combining-50', 'e\u0301'.repeat(25), true], ['combining-51', 'e\u0301'.repeat(25) + 'a', false]
]
// 逐项处理 ，限定本轮处理的输入范围
for (const [kind, character] of [['ascii', 'a'], ['chinese', '名'], ['emoji', '😀']]) {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const length of [1, 2, 3, 49, 50, 51, 64, 65]) {
    // 经 cases.push 累积本轮成员，让后续处理使用完整列表
    cases.push([`${kind}-${length}`, character.repeat(length), length <= 50])
  }
}
// 保存 checked 的阶段状态，供 check-user-username-contract 后续判断与输出使用
let checked = 0
// 固定 contract 的成员与顺序，使后续处理有明确输入范围；固定 requests 的成员与顺序，使后续处理有明确输入范围
const contract = [], requests = []
// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 逐项处理 cases，限定本轮处理的输入范围
  for (const [name, username, accepted] of cases) {
    // 经 setup 准备 state，供后续回归核对使用
    const state = setup(language, false, username)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 通过 state.save 完成 check-user-username-contract 此阶段的边界操作
      await state.save()
      // 核对 state、writes、length 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes.length, accepted ? 1 : 0, JSON.stringify({ language, name, errors: state.validationErrors }))
      // 核对 state、dialogVisible、value 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.dialogVisible.value, !accepted)
      // 核对 state、submitting、value 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.submitting.value, false)
      // 核对 state、errors 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.deepEqual(state.errors, [])
      // 根据 accepted 区分处理路径，只推进当前适用的逻辑
      if (accepted) {
        // 核对 state、writes、method 满足 check-user-username-contract 的回归契约，失败即停止验收
        assert.equal(state.writes[0].method, 'post')
        // 核对 state、writes、path 满足 check-user-username-contract 的回归契约，失败即停止验收
        assert.equal(state.writes[0].path, '/users')
        // 核对 state、writes、body、username 满足 check-user-username-contract 的回归契约，失败即停止验收
        assert.equal(state.writes[0].body.username, username)
        // 根据 language 区分处理路径，只推进当前适用的逻辑
        if (language === 'zh-CN') requests.push(state.writes[0])
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else {
        // 核对 state、validationErrors、some、error、field 满足 check-user-username-contract 的回归契约，失败即停止验收
        assert.ok(state.validationErrors.some(error => error.field === 'username'))
        // 核对 state、successes、length 满足 check-user-username-contract 的回归契约，失败即停止验收
        assert.equal(state.successes.length, 0)
        // 根据 username、length 区分处理路径，只推进当前适用的逻辑
        if (typeof username === 'string' && username.length > 0) {
          // 保存 expected 的阶段状态，供 check-user-username-contract 后续判断与输出使用
          const expected = language === 'zh-CN' ? '用户名长度在 1 到 50 个字符' : 'Username must be 1 to 50 characters'
          // 核对 state、validationErrors、message 满足 check-user-username-contract 的回归契约，失败即停止验收
          assert.equal(state.validationErrors[0].message, expected)
        }
      }
      // 根据 language 区分处理路径，只推进当前适用的逻辑
      if (language === 'zh-CN') contract.push({ name, username, accepted })
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { state.close() }
  }
  // Disabled legacy names, including those above today's creation limit, cannot block profile edits.
  for (const username of ['a', 'ab', 'a'.repeat(50), 'a'.repeat(64), '😀'.repeat(64)]) {
    // 经 setup 准备 state，供后续回归核对使用
    const state = setup(language, true, username)
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 同步 state.view.localForm.value.position 的阶段状态，使后续读取反映本次处理结果
      state.view.localForm.value.position = 'Updated profile'
      // 同步 state.view.localForm.value.password 的阶段状态，使后续读取反映本次处理结果
      state.view.localForm.value.password = ''
      // 通过 state.save 完成 check-user-username-contract 此阶段的边界操作
      await state.save()
      // 核对 state、writes、length 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes.length, 1)
      // 核对 state、writes、method 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes[0].method, 'put')
      // 核对 state、writes、path 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes[0].path, '/users/103')
      // 核对 state、writes、body、position 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes[0].body.position, 'Updated profile')
      // 核对 state、writes、body、username 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes[0].body.username, username)
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { state.close() }
  }
  // Switching the same dialog back to create restores its rules without mutating shared parent rules.
  const switched = setup(language, true, 'a'.repeat(64))
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 switched.save 完成 check-user-username-contract 此阶段的边界操作
    await switched.save()
    // 同步 switched.props.isEdit 的阶段状态，使后续读取反映本次处理结果
    switched.props.isEdit = false
    // 同步 switched.isEdit.value 的阶段状态，使后续读取反映本次处理结果
    switched.isEdit.value = false
    // 同步 switched.dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
    switched.dialogVisible.value = true
    // 通过 nextTick 完成 check-user-username-contract 此阶段的边界操作
    await nextTick()
    // 通过 switched.save 完成 check-user-username-contract 此阶段的边界操作
    await switched.save()
    // 核对 switched、writes、length 满足 check-user-username-contract 的回归契约，失败即停止验收
    assert.equal(switched.writes.length, 1, 'reused create dialog must reject the legacy long name')
    // 核对 switched、dialogVisible、value 满足 check-user-username-contract 的回归契约，失败即停止验收
    assert.equal(switched.dialogVisible.value, true)
    // 同步 switched.view.localForm.value.username 的阶段状态，使后续读取反映本次处理结果
    switched.view.localForm.value.username = 'ab'
    // 通过 switched.save 完成 check-user-username-contract 此阶段的边界操作
    await switched.save()
    // 核对 switched、writes、length 满足 check-user-username-contract 的回归契约，失败即停止验收
    assert.equal(switched.writes.length, 2)
    // 核对 switched、writes、method 满足 check-user-username-contract 的回归契约，失败即停止验收
    assert.equal(switched.writes[1].method, 'post')
    // 核对 switched、writes、body、username 满足 check-user-username-contract 的回归契约，失败即停止验收
    assert.equal(switched.writes[1].body.username, 'ab')
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { switched.close() }
  // Skipping immutable username validation must not disable editable email or rate-limit rules.
  for (const [field, value] of [['email', 'invalid-email'], ['requests_per_minute', null], ['max_concurrency', -1]]) {
    // 经 setup 准备 state，供后续回归核对使用
    const state = setup(language, true, 'a'.repeat(64))
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try {
      // 同步 state.view.localForm.value[field] 的阶段状态，使后续读取反映本次处理结果
      state.view.localForm.value[field] = value
      // 通过 state.save 完成 check-user-username-contract 此阶段的边界操作
      await state.save()
      // 核对 state、writes、length 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.writes.length, 0)
      // 核对 state、validationErrors、some、error、field 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.ok(state.validationErrors.some(error => error.field === field))
      // 核对 state、dialogVisible、value 满足 check-user-username-contract 的回归契约，失败即停止验收
      assert.equal(state.dialogVisible.value, true)
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    // 无论受保护步骤成功或失败，均在此完成最终收尾
    } finally { state.close() }
  }
}

// Backend contract checks can reuse these exact decisions and serialized creation payloads.
if (process.argv.includes('--wire-json')) console.log(JSON.stringify({ checked, contract, requests }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else console.log(`User username contract checks passed: ${checked} scenarios`)

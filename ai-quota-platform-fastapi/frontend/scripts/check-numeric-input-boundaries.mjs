/** F10: execute the real input component and reject semantic changes before a form can submit. */
// Vue state and handlers are real; translation and API transport are explicit test boundaries.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync, existsSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { reactive, nextTick, effectScope, h } from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElInput } from 'element-plus'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, compileSetup, createLocalizedApp, validateComponent } from './helpers/vue.mjs'

// Load the production validator once it exists; the initial regression must fail in the old handler.
const utilityUrl = new URL('../src/utils/numericInput.js', import.meta.url)
// 保存 numeric 的阶段状态，供 check-numeric-input-boundaries 后续判断与输出使用
const numeric = existsSync(utilityUrl) ? await import(utilityUrl) : {}
// 经 readFileSync 准备 source，供后续回归核对使用
const source = readFileSync('src/components/common/NumericInput.vue', 'utf8')
// 通过 validateComponent 完成 check-numeric-input-boundaries 此阶段的边界操作
validateComponent(source, 'NumericInput.vue')
// 为 t 固定可复用的处理边界，调用时再执行函数体
const t = (key, params = {}) => `${key}:${JSON.stringify(params)}`
// 经 compileSetup 准备 component，供后续回归核对使用
const component = compileSetup(source, 'NumericInput.vue', { ...numeric, useI18n: () => ({ t }) })
// 保存 checked 的阶段状态，供 check-numeric-input-boundaries 后续判断与输出使用
let checked = 0

/** Keep v-model feedback and reactive prop changes, including a blur before the next Vue render. */
function input(options = {}) {
  // 将 props 纳入响应式状态，使界面跟随其变化更新
  const props = reactive({ modelValue: 12, min: 0, max: undefined, precision: 0, required: false, ...options })
  // 固定 events 的成员与顺序，使后续处理有明确输入范围
  const events = []
  // 经 effectScope 准备 scope，供后续回归核对使用
  const scope = effectScope()
  // 经 scope.run 准备 state，供后续回归核对使用
  const state = scope.run(() => component.setup(props, { expose() {}, emit(name, value) {
    // 经 events.push 累积本轮成员，让后续处理使用完整列表
    events.push({ name, value })
    // 根据 name 区分处理路径，只推进当前适用的逻辑
    if (name === 'update:modelValue') props.modelValue = value
  } }))
  // 将 props、state、events、stop、scope 交还调用方，结束本次处理路径
  return { props, state, events, stop: () => scope.stop() }
}

// These pasted values must remain visible and invalid instead of becoming plausible saved numbers.
for (const raw of ['-5', '1e3', '1E3', '1.9', 'abc123', '1..2', '--1', 'NaN', 'Infinity', '0x10']) {
  // 经 input 准备 field，供后续回归核对使用
  const field = input()
  // 通过 field.state.handleFocus 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleFocus({})
  // 通过 field.state.handleInput 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleInput(raw)
  // 通过 field.state.handleBlur 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleBlur({})
  // 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
  await nextTick()
  // 核对 field、state、textValue、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.state.textValue.value, raw, `display was rewritten: ${raw}`)
  // 核对 field、props、modelValue 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.props.modelValue, raw, `model was rewritten: ${raw}`)
  // 核对 field、state、errorMessage、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.ok(field.state.errorMessage.value, `missing error: ${raw}`)
  // 通过 field.stop 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.stop()
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Validate integer, decimal, required and optional boundaries without coercing types.
const cases = [
  [0, {}, true], ['0', {}, true], ['+5', {}, true], ['0005', {}, true], [' 5 ', {}, true],
  ['-5', { min: -5 }, true], ['-6', { min: -5 }, false],
  ['100', { min: 100, max: 120000 }, true], ['120000', { min: 100, max: 120000 }, true],
  ['99', { min: 100, max: 120000 }, false], ['120001', { min: 100, max: 120000 }, false],
  ['1.9', {}, false], ['1.0', {}, false], ['1.', {}, false],
  ['.5', { precision: 2 }, true], ['1.', { precision: 2 }, true], ['0.70', { precision: 2 }, true],
  ['0.701', { precision: 2 }, false], ['2.01', { precision: 2, max: 2 }, false],
  [1e-7, { precision: 7 }, true], ['0.0000001', { precision: 7 }, true], ['1e-7', { precision: 7 }, false],
  ['9007199254740991', {}, true], ['9007199254740992', {}, false], ['9007199254740993', {}, false],
  ['1.0000000000000001', { precision: 20 }, false],
  [null, {}, true], [undefined, {}, true], ['', {}, true], ['   ', {}, true],
  [null, { required: true }, false], ['', { required: true }, false], ['   ', { required: true }, false],
  [true, {}, false], [false, {}, false], [[], {}, false], [[1], {}, false], [{}, {}, false],
  [NaN, {}, false], [Infinity, {}, false], [-Infinity, {}, false], [1n, {}, false],
]
// 逐项处理 cases，限定本轮处理的输入范围
for (const [value, constraints, valid] of cases) {
  // 核对 numeric、numericInputError、value、constraints 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(numeric.numericInputError(value, constraints) === null, valid, String(value))
  // 固定 warnings 的成员与顺序，使后续处理有明确输入范围
  const warnings = []
  // 核对 numeric、validateNumericFields、value、constraints、t 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(numeric.validateNumericFields([{ value, ...constraints }], t, message => warnings.push(message)), valid)
  // 核对 warnings、length 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(warnings.length, valid ? 0 : 1)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Immediate blur must agree with input; decimals stay editable instead of being truncated or clamped.
for (const [raw, options, expected] of [
  ['+5', {}, 5], [' 005 ', {}, 5], ['0', { min: 0 }, 0], ['-5', { min: -5 }, -5],
  ['.5', { precision: 2 }, 0.5], ['0.70', { precision: 2 }, 0.7], ['1.', { precision: 2 }, 1],
  ['0.701', { precision: 2 }, '0.701'], ['101', { max: 100 }, '101'],
  ['', {}, null], [' ', {}, null], ['', { required: true }, null], ['-', { min: -5 }, '-'],
]) {
  // 经 input 准备 field，供后续回归核对使用
  const field = input(options)
  // 通过 field.state.handleFocus 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleFocus({})
  // 通过 field.state.handleInput 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleInput(raw)
  // 核对 field、props、modelValue 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.props.modelValue, expected)
  // 通过 field.state.handleBlur 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleBlur({})
  // 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
  await nextTick()
  // 核对 field、props、modelValue 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.props.modelValue, expected)
  // 核对 Boolean、field、state、errorMessage、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(Boolean(field.state.errorMessage.value), Boolean(numeric.numericInputError(expected, options)))
  // 通过 field.stop 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.stop()
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// v-model feedback preserves partial edits; resets and record changes replace them while focused.
const editing = input({ precision: 2, max: 100 })
// 通过 editing.state.handleFocus 完成 check-numeric-input-boundaries 此阶段的边界操作
editing.state.handleFocus({})
// 逐项处理 ，限定本轮处理的输入范围
for (const raw of ['1', '1.', '1.2', '1.23', '1.234', '1.23', 'abc', '2']) {
  // 通过 editing.state.handleInput 完成 check-numeric-input-boundaries 此阶段的边界操作
  editing.state.handleInput(raw)
  // 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
  await nextTick()
  // 核对 editing、state、textValue、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(editing.state.textValue.value, raw)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}
// 通过 editing.state.handleInput 完成 check-numeric-input-boundaries 此阶段的边界操作
editing.state.handleInput('abc')
// 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
await nextTick()
// 同步 editing.props.modelValue 的阶段状态，使后续读取反映本次处理结果
editing.props.modelValue = 15
// 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
await nextTick()
// 核对 editing、state、textValue、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
assert.equal(editing.state.textValue.value, '15.00')
// 核对 editing、state、errorMessage、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
assert.equal(editing.state.errorMessage.value, '')
// 同步 editing.props.max 的阶段状态，使后续读取反映本次处理结果
editing.props.max = 10
// 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
await nextTick()
// 核对 editing、state、errorMessage、value、includes 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
assert.ok(editing.state.errorMessage.value.includes('maximum'))
// 核对 editing、props、modelValue 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
assert.equal(editing.props.modelValue, 15)
// 同步 editing.props.modelValue 的阶段状态，使后续读取反映本次处理结果
editing.props.modelValue = null
// 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
await nextTick()
// 核对 editing、state、textValue、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
assert.equal(editing.state.textValue.value, '')
// 通过 editing.stop 完成 check-numeric-input-boundaries 此阶段的边界操作
editing.stop()
// 同步 checked 的阶段状态，使后续读取反映本次处理结果
checked += 3

// Padding high-precision fields must not manufacture floating-point digits or turn a valid small value invalid.
for (const [value, precision] of [[0.1, 100], [0.1, 18], [1.23e-7, 12], [-1.23e-7, 12]]) {
  // 经 input 准备 field，供后续回归核对使用
  const field = input({ modelValue: value, precision, min: undefined })
  // 核对 field、state、errorMessage、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.state.errorMessage.value, '')
  // 核对 Number、field、state、textValue、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(Number(field.state.textValue.value), value)
  // 通过 field.state.handleBlur 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.state.handleBlur({})
  // 通过 nextTick 完成 check-numeric-input-boundaries 此阶段的边界操作
  await nextTick()
  // 核对 field、props、modelValue 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.props.modelValue, value)
  // 核对 field、state、errorMessage、value 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.equal(field.state.errorMessage.value, '')
  // 通过 field.stop 完成 check-numeric-input-boundaries 此阶段的边界操作
  field.stop()
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Render the actual component and Element Plus input, showing original text and translated errors.
const rendered = compileComponent(source, 'NumericInput.vue', { bindings: numeric })
// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // 经 JSON.parse 准备 messages，供后续回归核对使用
  const messages = JSON.parse(readFileSync('src/locales/' + language + '/common.json', 'utf8'))
  // 经 createLocalizedApp 准备 app，供后续回归核对使用
  const app = createLocalizedApp(rendered, { modelValue: '1e3', min: 0 }, language, messages)
  // ElInput populates its native value after mount; inspect its real props while retaining its SSR render.
  const shown = []
  // 通过 app.component 完成 check-numeric-input-boundaries 此阶段的边界操作
  app.component('ElInput', {
    inheritAttrs: false, props: ['modelValue'],
    // 定义方法 setup，由调用方按声明参数触发
    setup(props, { attrs }) {
      // 经 shown.push 累积本轮成员，让后续处理使用完整列表
      shown.push(props.modelValue)
      // 将 h、ElInput、attrs、modelValue、props 交还调用方，结束本次处理路径
      return () => h(ElInput, { ...attrs, modelValue: props.modelValue })
    }
  })
  // 经 renderToString 准备 html，供后续回归核对使用
  const html = await renderToString(app)
  // 核对 shown 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.deepEqual(shown, ['1e3'])
  // 核对 html、includes 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.ok(html.includes('aria-invalid="true"'))
  // 核对 html、includes、messages、common、numericInput 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.ok(html.includes(messages.common.numericInput.format))
  // 核对 html、includes 满足 check-numeric-input-boundaries 的回归契约，失败即停止验收
  assert.ok(!html.includes('common.numericInput.'))
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// 通过 console.log 输出此处的诊断或检查结果
console.log('Numeric input boundary checks passed: ' + checked + ' scenarios')

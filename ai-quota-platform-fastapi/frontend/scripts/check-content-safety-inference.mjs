/** 渲染真实推理参数控件，验证双语、上下限、小数精度与 v-model 更新。 */
import assert from 'node:assert/strict'
// 组件继续执行真实数字校验，SSR 只替换 Element Plus 的宿主输入。
import * as numericInput from '../src/utils/numericInput.js'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, createLocalizedApp, validateComponent } from './helpers/vue.mjs'


// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/platform/ContentSafetyOperations.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = fs.readFileSync(filename, 'utf8')
// 通过 validateComponent 完成 check-content-safety-inference 此阶段的边界操作
validateComponent(page, filename, 'operations')

// 初始化或更新当前状态，供后续渲染和交互使用。
const forms = [...page.matchAll(/<el-form-item[^>]*><NumericInput v-model="workspace.policy.llm_[\s\S]*?<\/el-form-item>/g)].map(match => match[0])
// 核对 forms、length 满足 check-content-safety-inference 的回归契约，失败即停止验收
assert.equal(forms.length, 3)
// 初始化或更新当前状态，供后续渲染和交互使用。
const hint = page.match(/<p[^>]*>\{\{ t\('contentSafety.inferenceParametersHelp'\) \}\}<\/p>/)[0]
// 初始化或更新当前状态，供后续渲染和交互使用。
const Parameters = compileComponent(`<template>${forms.join('')}${hint}</template><script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from 'vue-i18n'
defineProps(['workspace'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>`, 'InferenceParameters.vue')
// 初始化或更新当前状态，供后续渲染和交互使用。
const NumericInput = compileComponent(fs.readFileSync('src/components/common/NumericInput.vue', 'utf8'), 'NumericInput.vue', { bindings: numericInput })
// 初始化或更新当前状态，供后续渲染和交互使用。
let checked = 0
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = JSON.parse(fs.readFileSync(`src/locales/${locale}/content_safety.json`, 'utf8'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const workspace = { policy: { llm_timeout_ms: 60000, llm_temperature: 0.7, llm_max_tokens: 512 } }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const inputs = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const app = createLocalizedApp(Parameters, { workspace }, locale, messages)
  // 通过 app.component 完成 check-content-safety-inference 此阶段的边界操作
  app.component('ElFormItem', { props: ['label'], setup: (props, { slots }) => () => Vue.h('label', [props.label, slots.default?.()]) })
  // 通过 app.component 完成 check-content-safety-inference 此阶段的边界操作
  app.component('NumericInput', NumericInput)
  // 通过 app.component 完成 check-content-safety-inference 此阶段的边界操作
  app.component('ElInput', {
    props: ['modelValue'],
    // 定义方法 setup，由调用方按声明参数触发
    setup(props, { attrs }) {
      // 经 inputs.push 累积本轮成员，让后续处理使用完整列表
      inputs.push({ props, attrs })
      // 结束当前分支并向调用方传递结果或错误。
      return () => Vue.h('input', { value: props.modelValue, inputmode: attrs.inputmode })
    },
  })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const html = await renderToString(app)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const key of ['timeout', 'temperature', 'maxOutputTokens']) assert.ok(html.includes(messages.contentSafety.fields[key]))
  // 核对 html、includes、messages、contentSafety、inferenceParametersHelp 满足 check-content-safety-inference 的回归契约，失败即停止验收
  assert.ok(html.includes(messages.contentSafety.inferenceParametersHelp))
  // 核对 html、includes 满足 check-content-safety-inference 的回归契约，失败即停止验收
  assert.ok(!html.includes('contentSafety.'))
  // 核对 inputs、map、input、props、modelValue 满足 check-content-safety-inference 的回归契约，失败即停止验收
  assert.deepEqual(inputs.map(input => input.props.modelValue), ['60000', '0.70', '512'])
  // 核对 inputs、attrs、inputmode 满足 check-content-safety-inference 的回归契约，失败即停止验收
  assert.equal(inputs[1].attrs.inputmode, 'decimal')
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const [index, value, field] of [[0, '120000', 'llm_timeout_ms'], [1, '0.35', 'llm_temperature'], [2, '2048', 'llm_max_tokens']]) {
    // 通过 inputs[index].attrs.onInput 完成 check-content-safety-inference 此阶段的边界操作
    inputs[index].attrs.onInput(value)
    // 通过 inputs[index].attrs.onBlur 完成 check-content-safety-inference 此阶段的边界操作
    inputs[index].attrs.onBlur({})
    // 核对 workspace、policy、field 满足 check-content-safety-inference 的回归契约，失败即停止验收
    assert.equal(workspace.policy[field], Number(value))
  }
  // 通过 inputs[1].attrs.onInput 完成 check-content-safety-inference 此阶段的边界操作
  inputs[1].attrs.onInput('0')
  // 通过 inputs[1].attrs.onBlur 完成 check-content-safety-inference 此阶段的边界操作
  inputs[1].attrs.onBlur({})
  // 核对 workspace、policy、llm_temperature 满足 check-content-safety-inference 的回归契约，失败即停止验收
  assert.equal(workspace.policy.llm_temperature, 0)
  // 同步 checked 的阶段状态，使后续读取反映本次处理结果
  checked += 1
}
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${checked} bilingual inference parameter renders and real NumericInput interactions passed.`)

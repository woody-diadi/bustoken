/** 编译真实模板并渲染动作来源及规则选项，验证继承、历史未知与 CEL 脱敏限制。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 Vue 自带的解析器，按语法边界提取真实声明，避免注释和排版影响检查。
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileComponent, createLocalizedApp, validateComponent } from './helpers/vue.mjs'


// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/platform/ContentSafetyRuleAction.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const Evidence = compileComponent(fs.readFileSync(filename, 'utf8'), filename, { id: 'action' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageName = 'src/views/platform/ContentSafetyOperations.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = fs.readFileSync(pageName, 'utf8')
// 通过 validateComponent 完成 check-content-safety-default-action 此阶段的边界操作
validateComponent(page, pageName, 'operations')

// 初始化或更新当前状态，供后续渲染和交互使用。
const selectors = [...page.matchAll(/<el-select v-model="row.action">[\s\S]*?<\/el-select>/g)].map(match => match[0])
// 核对 selectors、length 满足 check-content-safety-default-action 的回归契约，失败即停止验收
assert.equal(selectors.length, 2)
// 只读取 setup 中的顶层常量，避免模板、注释或局部同名变量冒充动作定义。
const { descriptor, errors } = parse(page, { filename: pageName })
// 核对 errors 满足 check-content-safety-default-action 的回归契约，失败即停止验收
assert.deepEqual(errors, [])
// 保存 setup 的阶段状态，供 check-content-safety-default-action 后续判断与输出使用
const setup = descriptor.scriptSetup?.content
// 核对 setup 满足 check-content-safety-default-action 的回归契约，失败即停止验收
assert.ok(setup, `${pageName}: missing <script setup>`)
// 经 babelParse(setup, { sourceType: 'module' }).program.bo… 准备 declarations，供后续回归核对使用
const declarations = babelParse(setup, { sourceType: 'module' }).program.body
  .filter(node => node.type === 'VariableDeclaration' && node.kind === 'const')
  .flatMap(node => node.declarations)
// 按依赖顺序保留真实初始化表达式；声明缺失时明确失败，不能跳过规则选项验证。
const actionDeclarations = ['actions', 'detectionActions', 'ruleActions'].map(name => {
  // 经 declarations.find 准备 declaration，供后续回归核对使用
  const declaration = declarations.find(node => node.id.type === 'Identifier' && node.id.name === name)
  // 核对 declaration 满足 check-content-safety-default-action 的回归契约，失败即停止验收
  assert.ok(declaration, `${pageName}: missing action declaration ${name}`)
  // 使用语法节点的源码范围，兼容多行数组、注释及同一 const 中的多个声明。
  return `const ${setup.slice(declaration.start, declaration.end)}`
}).join('\n')
// 初始化或更新当前状态，供后续渲染和交互使用。
const RuleSelect = selectors.map((template, index) => compileComponent(
  `<template>${template}</template><script setup>
    // 引入当前页面所需依赖，保持模块边界清晰。
    import { useI18n } from 'vue-i18n'
    defineProps(['row', 'workspace'])
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const { t } = useI18n()
    ${actionDeclarations}
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const actionLabel = (value) => t('contentSafety.actions.' + value)
  </script>`, `rule-select-${index}.vue`, { id: 'action' },
))
// 初始化或更新当前状态，供后续渲染和交互使用。
let rendered = 0
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = JSON.parse(fs.readFileSync(`src/locales/${locale}/content_safety.json`, 'utf8'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const labels = messages.contentSafety
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const render = async (Component, props) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const app = createLocalizedApp(Component, props, locale, messages)
    // 通过 app.component 完成 check-content-safety-default-action 此阶段的边界操作
    app.component('ElSelect', { setup: (_, { slots }) => () => Vue.h('select', slots.default?.()) })
    // 通过 app.component 完成 check-content-safety-default-action 此阶段的边界操作
    app.component('ElOption', {
      props: ['value', 'label', 'disabled'],
      setup: props => () => Vue.h('option', { value: props.value, disabled: props.disabled }, props.label),
    })
    // 同步 rendered 的阶段状态，使后续读取反映本次处理结果
    rendered += 1
    // 结束当前分支并向调用方传递结果或错误。
    return renderToString(app)
  }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const action of ['allow', 'block', 'mask', 'warn', 'log']) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const html = await render(Evidence, { finding: {
      action: 'inherit', effective_action: action, action_source: 'policy_default', policy_default_action: action,
    } })
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const label of [labels.actions.inherit, labels.actions[action], labels.actionSources.policy_default, labels.ruleEvidence.policyDefaultAction]) {
      // 核对 html、includes、label 满足 check-content-safety-default-action 的回归契约，失败即停止验收
      assert.ok(html.includes(label), `${locale}: missing ${label}`)
    }
    // 核对 html、includes 满足 check-content-safety-default-action 的回归契约，失败即停止验收
    assert.ok(!html.includes('contentSafety.'))
  }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const source of ['rule', 'failure_mode', 'invalid_configuration', 'unknown']) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const finding = source === 'unknown' ? { action: 'log' } : { action: 'log', effective_action: 'block', action_source: source }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const html = await render(Evidence, { finding })
    // 核对 html、includes、labels、actionSources、source 满足 check-content-safety-default-action 的回归契约，失败即停止验收
    assert.ok(html.includes(labels.actionSources[source]))
    // 根据当前状态选择对应的界面或交互分支。
    if (source === 'unknown') assert.ok(!html.includes(labels.actionSources.rule))
  }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const defaultAction of ['block', 'warn']) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const Component of RuleSelect) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const html = await render(Component, { row: { action: 'inherit' }, workspace: { policy: { default_action: defaultAction } } })
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const inherited = html.match(/<option value="inherit"[^>]*>/)[0]
      // 核对 html、includes 满足 check-content-safety-default-action 的回归契约，失败即停止验收
      assert.ok(!html.includes('value="mask"'))
      // 核对 inherited、includes 满足 check-content-safety-default-action 的回归契约，失败即停止验收
      assert.ok(!inherited.includes('disabled'))
      // 核对 html、includes、labels、actions、inherit 满足 check-content-safety-default-action 的回归契约，失败即停止验收
      assert.ok(html.includes(labels.actions.inherit))
    }
  }
  // 核对 labels、defaultActionHelp、celActionHelp 满足 check-content-safety-default-action 的回归契约，失败即停止验收
  assert.ok(labels.defaultActionHelp && labels.celActionHelp)
}
// 核对 page、includes 满足 check-content-safety-default-action 的回归契约，失败即停止验收
assert.ok(page.includes('<ContentSafetyRuleAction :finding="finding"'))
// 核对 page、includes 满足 check-content-safety-default-action 的回归契约，失败即停止验收
assert.ok(page.includes("t('contentSafety.defaultActionHelp')"))
// 核对 page、includes 满足 check-content-safety-default-action 的回归契约，失败即停止验收
assert.ok(page.includes("t('contentSafety.celActionHelp')"))
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${rendered} bilingual action and selector renders, plus complete operations template compilation passed.`)

/** Shared SFC compilation and SSR setup for executable component regressions. */
import assert from 'node:assert/strict'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { createI18n, useI18n } from 'vue-i18n'

/** Compile the real SFC; supplied bindings keep component-specific stubs explicit. */
export function compileComponent(source, filename, { id = filename, bindings = {} } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { descriptor, errors } = parse(source, { filename })
  // 核对 errors 满足 vue 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const compiled = compileScript(descriptor, { id, inlineTemplate: true })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  // 真实组件可导入共享校验器；所有非 Vue 依赖都必须显式提供，缺失即失败。
  let code = compiled.content
  // 固定 dependencies 的成员与顺序，使后续处理有明确输入范围
  const dependencies = { useI18n, ...bindings }
  // 经 babelParse(code, { sourceType: 'module' }).program.bod… 准备 imports，供后续回归核对使用
  const imports = babelParse(code, { sourceType: 'module' }).program.body.filter(node => node.type === 'ImportDeclaration')
  // 逐项处理 imports、toReversed，限定本轮处理的输入范围
  for (const node of imports.toReversed()) {
    // 逐项处理 node、specifiers，限定本轮处理的输入范围
    for (const specifier of node.specifiers) {
      // 保存 name 的阶段状态，供 vue 后续判断与输出使用
      const name = specifier.local.name
      // 根据 node、source、value 区分处理路径，只推进当前适用的逻辑
      if (node.source.value === 'vue') dependencies[name] ??= Vue[specifier.imported.name]
      // 核对 Object、hasOwn、dependencies、name 满足 vue 的回归契约，失败即停止验收
      assert.ok(Object.hasOwn(dependencies, name), filename + ': missing imported dependency ' + name)
    }
    // 同步 code 的阶段状态，使后续读取反映本次处理结果
    code = code.slice(0, node.start) + code.slice(node.end)
  }
  // 同步 code 的阶段状态，使后续读取反映本次处理结果
  code = code.replace('export default', 'return')
  // 返回保留实际模板和脚本的组件，仅替换显式声明的外部依赖。
  return new Function(...Object.keys(dependencies), code)(...Object.values(dependencies))
}

/** Verify an entire template with setup binding metadata, without executing its API calls. */
export function validateComponent(source, filename, id = filename) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { descriptor, errors } = parse(source, { filename })
  // 核对 errors 满足 vue 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const script = compileScript(descriptor, { id })
  // 核对 compileTemplate、source、descriptor、template、content 满足 vue 的回归契约，失败即停止验收
  assert.deepEqual(compileTemplate({
    source: descriptor.template.content, filename, id,
    compilerOptions: { bindingMetadata: script.bindings }
  }).errors, [])
}

/** Initialize a bilingual SSR app while leaving assertions and component stubs to callers. */
export function createLocalizedApp(component, props, locale, messages) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const app = Vue.createSSRApp(component, props)
  // 通过 app.use 完成 vue 此阶段的边界操作
  app.use(createI18n({ legacy: false, locale, messages: { [locale]: messages } }))
  // 结束当前分支并向调用方传递结果或错误。
  return app
}

/** Execute compiled setup with explicit imported dependencies and real Vue reactivity. */
export function compileSetup(source, filename, bindings = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { descriptor, errors } = parse(source, { filename })
  // 核对 errors 满足 vue 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const compiled = compileScript(descriptor, { id: filename })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let code = compiled.content
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const dependencies = { ...bindings }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const imports = babelParse(code, { sourceType: 'module' }).program.body.filter(node => node.type === 'ImportDeclaration')
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const node of imports.toReversed()) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const specifier of node.specifiers) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const name = specifier.local.name
      // 根据当前状态选择对应的界面或交互分支。
      if (node.source.value === 'vue') dependencies[name] ??= Vue[specifier.imported.name]
      // 核对 Object、hasOwn、dependencies、name 满足 vue 的回归契约，失败即停止验收
      assert.ok(Object.hasOwn(dependencies, name), `${filename}: missing imported dependency ${name}`)
    }
    // 同步 code 的阶段状态，使后续读取反映本次处理结果
    code = code.slice(0, node.start) + code.slice(node.end)
  }
  // 同步 code 的阶段状态，使后续读取反映本次处理结果
  code = code.replace('export default', 'return')
  // 结束当前分支并向调用方传递结果或错误。
  return new Function(...Object.keys(dependencies), code)(...Object.values(dependencies))
}

/** Inspect literals and templates for untranslated copy without treating comments as UI. */
export function withoutComponentComments(source, filename) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { descriptor, errors } = parse(source, { filename })
  // 核对 errors 满足 vue 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const template = (descriptor.template?.content || '').replace(/<!--[\s\S]*?-->/g, '')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let script = descriptor.scriptSetup?.content || descriptor.script?.content || ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { comments } = babelParse(script, { sourceType: 'module' })
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const comment of comments.toReversed()) script = script.slice(0, comment.start) + script.slice(comment.end)
  // 结束当前分支并向调用方传递结果或错误。
  return template + script
}

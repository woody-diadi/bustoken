/** 编译并渲染 BUG-24 统计页面，验证双语、服务身份、分母和未知耗时。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import fs from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as Vue from 'vue'
// 复用 @vue/server-renderer 的正式接口，避免在本模块复制其实现
import { renderToString } from '@vue/server-renderer'
// 复用 vue-i18n 的正式接口，避免在本模块复制其实现
import { createI18n, useI18n } from 'vue-i18n'

// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = 'src/views/platform/ContentSafetyProviderStatistics.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const { descriptor, errors } = parse(fs.readFileSync(filename, 'utf8'), { filename })
// 核对 errors 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
assert.deepEqual(errors, [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const compiled = compileScript(descriptor, { id: 'provider-statistics', inlineTemplate: true })
// 初始化或更新当前状态，供后续渲染和交互使用。
const code = compiled.content
  .replace(/import \{([^}]+)\} from ["']vue["'];?/g, (_, bindings) => `const {${bindings.replace(/\bas\b/g, ':')}} = Vue;`)
  .replace(/import \{ useI18n \} from [^\n]+/g, '')
  .replace('export default', 'return')
// 初始化或更新当前状态，供后续渲染和交互使用。
const Component = new Function('Vue', 'useI18n', code)(Vue, useI18n)
// 初始化或更新当前状态，供后续渲染和交互使用。
const rowKey = Symbol('statistics-row')
// 初始化或更新当前状态，供后续渲染和交互使用。
const Row = {
  props: ['row'],
  // 定义方法 setup，由调用方按声明参数触发
  setup(props, { slots }) {
    // 通过 Vue.provide 完成 check-content-safety-provider-statistics 此阶段的边界操作
    Vue.provide(rowKey, props.row)
    // 结束当前分支并向调用方传递结果或错误。
    return () => Vue.h('tr', slots.default?.())
  },
}
// 初始化或更新当前状态，供后续渲染和交互使用。
let rendered = 0
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = JSON.parse(fs.readFileSync(`src/locales/${locale}/content_safety.json`, 'utf8'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const labels = messages.contentSafety.statistics
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const state of ['empty', 'identified', 'unattributed', 'both']) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const identified = ['identified', 'both'].includes(state)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const unattributed = ['unattributed', 'both'].includes(state)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const providers = identified ? [
      { source: 'cloud', provider_id: 7, provider: 'cloud-A', requests: 4, failures: 1, failure_rate: 0.25, avg_latency_ms: 20 },
      { source: 'local_llm', account_pool_id: 3, provider_model_id: 4, requests: 2, failures: 0, failure_rate: 0, avg_latency_ms: null },
      { source: 'cloud', provider_id: 8, provider: null, requests: 1, failures: 1, failure_rate: 1, avg_latency_ms: 0 },
    ] : []
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const app = Vue.createSSRApp(Component, { providers, unattributedFailures: { cloud: unattributed ? 5 : 0, local_llm: unattributed ? 2 : 0 } })
    // 通过 app.use 完成 check-content-safety-provider-statistics 此阶段的边界操作
    app.use(createI18n({ legacy: false, locale, messages: { [locale]: messages } }))
    // 通过 app.component 完成 check-content-safety-provider-statistics 此阶段的边界操作
    app.component('ElCard', { props: ['header'], setup: (props, { slots }) => () => Vue.h('section', [props.header, slots.default?.()]) })
    // 通过 app.component 完成 check-content-safety-provider-statistics 此阶段的边界操作
    app.component('ElTable', {
      props: ['data'],
      setup: (props, { slots }) => () => Vue.h('table', props.data.map(row => Vue.h(Row, { row }, { default: slots.default }))),
    })
    // 通过 app.component 完成 check-content-safety-provider-statistics 此阶段的边界操作
    app.component('ElTableColumn', {
      props: ['prop', 'label'],
      // 定义方法 setup，由调用方按声明参数触发
      setup(props, { slots }) {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const row = Vue.inject(rowKey)
        // 结束当前分支并向调用方传递结果或错误。
        return () => Vue.h('td', [props.label, slots.default ? slots.default({ row }) : row[props.prop]])
      },
    })
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const html = (await renderToString(app)).replaceAll('&#39;', "'")
    // 核对 html、includes、labels、providerNote 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
    assert.ok(html.includes(labels.providerNote))
    // 核对 html、includes 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
    assert.equal(html.includes('role="status"'), unattributed)
    // 根据当前状态选择对应的界面或交互分支。
    if (unattributed) assert.ok(html.includes(labels.unattributedFailures.replace('{cloud}', '5').replace('{local}', '2')))
    // 根据当前状态选择对应的界面或交互分支。
    if (identified) {
      // 遍历当前集合，逐项更新页面状态或输出。
      for (const value of ['cloud-A (#7)', '#8', '20 ms', '0 ms', '25.00%', '0.00%', '100.00%', labels.unknownLatency,
        labels.providerRequests, labels.providerFailures, labels.providerLatency,
        labels.localProvider.replace('{pool}', '3').replace('{model}', '4'), messages.contentSafety.sources.local_llm]) {
        // 核对 html、includes、value 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
        assert.ok(html.includes(value), `${locale}: missing ${value}`)
      }
    }
    // 核对 html、includes 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
    assert.ok(!html.includes('contentSafety.') && !html.includes('NaN'))
    // 同步 rendered 的阶段状态，使后续读取反映本次处理结果
    rendered += 1
  }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageName = 'src/views/platform/ContentSafetyOperations.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const page = fs.readFileSync(pageName, 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const parent = parse(page, { filename: pageName }).descriptor
// 初始化或更新当前状态，供后续渲染和交互使用。
const script = compileScript(parent, { id: 'operations' })
// 核对 compileTemplate、source、parent、template、content 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
assert.deepEqual(compileTemplate({ source: parent.template.content, filename: pageName, id: 'operations', compilerOptions: { bindingMetadata: script.bindings } }).errors, [])
// 核对 page、includes 满足 check-content-safety-provider-statistics 的回归契约，失败即停止验收
assert.ok(page.includes(':providers="statistics.providers" :unattributed-failures="statistics.provider_unattributed_failures"'))
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${rendered} bilingual provider-statistics renders and complete parent template compilation passed.`)

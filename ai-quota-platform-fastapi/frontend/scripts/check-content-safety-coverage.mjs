/** 实际编译并渲染 BUG-07 执行摘要，验证中英文状态、跳过原因及服务身份可见性。 */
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
const filename = 'src/views/platform/ContentSafetyCoverage.vue'
// 初始化或更新当前状态，供后续渲染和交互使用。
const source = fs.readFileSync(filename, 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const { descriptor, errors } = parse(source, { filename })
// 核对 errors 满足 check-content-safety-coverage 的回归契约，失败即停止验收
assert.deepEqual(errors, [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const compiled = compileScript(descriptor, { id: 'coverage', inlineTemplate: true })
// 初始化或更新当前状态，供后续渲染和交互使用。
const code = compiled.content
  .replace(/import \{([^}]+)\} from ["']vue["'];?/g, (_, bindings) => `const {${bindings.replace(/\bas\b/g, ':')}} = Vue;`)
  .replace(/import \{ useI18n \} from [^\n]+/g, '')
  .replace('export default', 'return')
// 初始化或更新当前状态，供后续渲染和交互使用。
const Component = new Function('Vue', 'useI18n', code)(Vue, useI18n)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reasons = [
  'content_too_large', 'invalid_content_limit',
  'output_validation_deferred',
  'policy_missing', 'policy_disabled', 'stage_disabled', 'disabled', 'no_rules', 'no_providers',
  'no_detectors', 'blocked', 'previous_error', 'not_reached', 'stream_too_large', 'stream_interrupted',
]
// 初始化或更新当前状态，供后续渲染和交互使用。
let rendered = 0
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = JSON.parse(fs.readFileSync(`src/locales/${locale}/content_safety.json`, 'utf8'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const labels = messages.contentSafety.coverage
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const outcomes = ['passed', 'matched', 'error', 'skipped', 'unknown'].flatMap(status =>
    (status === 'error' ? ['allowed', 'rejected'] : [null]).map(failureDisposition => ({ status, failureDisposition })))
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const { status, failureDisposition } of outcomes) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const reason of status === 'skipped' ? reasons : [null]) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const coverage = {
        status, reason, policy_version: 9, failure_disposition: failureDisposition,
        content_size: { input_chars: 1000001, current_chars: 1000002, max_chars: 1000000 },
        detectors: [{ source: 'mask', status: 'matched', reason: null, rules_checked: 1, rules_failed: 0,
          replacements: 23, latency_ms: 1, services: [] },
        { source: 'regex', status, reason, rules_checked: 2, rules_failed: status === 'error' ? 1 : 0,
          latency_ms: 4, services: [] },
        { source: 'cloud', status: 'passed', rules_checked: 0, rules_failed: 0, latency_ms: 12,
          services: [{ provider_id: 7, status: 'passed', latency_ms: 12 }] }],
      }
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const app = Vue.createSSRApp(Component, { coverage })
      // 通过 app.use 完成 check-content-safety-coverage 此阶段的边界操作
      app.use(createI18n({ legacy: false, locale, messages: { [locale]: messages } }))
      // 遍历当前集合，逐项更新页面状态或输出。
      for (const name of ['ElTag', 'ElButton', 'ElPopover']) {
        // 通过 app.component 完成 check-content-safety-coverage 此阶段的边界操作
        app.component(name, { setup: (_, { slots }) => () => Vue.h('div', [slots.reference?.(), slots.default?.()]) })
      }
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const html = await renderToString(app)
      // 核对 html、includes、labels、status 满足 check-content-safety-coverage 的回归契约，失败即停止验收
      assert.ok(html.includes(labels.status[status]))
      // 根据当前状态选择对应的界面或交互分支。
      if (reason) assert.ok(html.includes(labels.reasons[reason]))
      // 根据当前状态选择对应的界面或交互分支。
      if (failureDisposition) assert.ok(html.includes(labels.failureDisposition[failureDisposition]))
      // 核对 html、includes、messages、contentSafety、sources 满足 check-content-safety-coverage 的回归契约，失败即停止验收
      assert.ok(html.includes(messages.contentSafety.sources.regex))
      // 核对 html、includes、messages、contentSafety、sources 满足 check-content-safety-coverage 的回归契约，失败即停止验收
      assert.ok(html.includes(messages.contentSafety.sources.cloud))
      // 核对 html、includes、labels、replacements、replace 满足 check-content-safety-coverage 的回归契约，失败即停止验收
      assert.ok(html.includes(labels.replacements.replace('{count}', '23')))
      // 核对 html、includes 满足 check-content-safety-coverage 的回归契约，失败即停止验收
      assert.ok(html.includes('#7') && html.includes('12 ms'))
      // 遍历当前集合，逐项更新页面状态或输出。
      for (const count of ['1000001', '1000002', '1000000']) assert.ok(html.includes(count))
      // 核对 html、includes 满足 check-content-safety-coverage 的回归契约，失败即停止验收
      assert.ok(!html.includes('contentSafety.'), 'all rendered labels must be translated')
      // 同步 rendered 的阶段状态，使后续读取反映本次处理结果
      rendered += 1
    }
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
// 核对 compileTemplate、source、parent、template、content 满足 check-content-safety-coverage 的回归契约，失败即停止验收
assert.deepEqual(compileTemplate({
  source: parent.template.content, filename: pageName, id: 'operations',
  compilerOptions: { bindingMetadata: script.bindings },
}).errors, [])
// 核对 page、includes 满足 check-content-safety-coverage 的回归契约，失败即停止验收
assert.ok(page.includes(':coverage="row.coverage'))
// 遍历当前集合，逐项更新页面状态或输出。
for (const metric of ['detected', 'skipped', 'unknown']) assert.ok(page.includes(`statistics.summary.${metric}`))
// 核对 page、includes 满足 check-content-safety-coverage 的回归契约，失败即停止验收
assert.ok(page.includes("t('contentSafety.statistics.coverageNote')"))
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${rendered} bilingual coverage renders and complete operations template compilation passed.`)

// Execute the actual preview handlers and scope guard: current failures replace previous success.
const { createRequestLifecycle } = await import('../src/utils/requestLifecycle.js')
// 初始化或更新当前状态，供后续渲染和交互使用。
const scopedHandler = page.slice(page.indexOf('async function runScoped('), page.indexOf('/** 处理 replaceWorkspace'))
// 遍历当前集合，逐项更新页面状态或输出。
for (const [name, next] of [
  ['runTextPreview', 'handleFileChange'],
  ['runFilePreview', 'diagnose'],
]) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const handler = page.slice(page.indexOf(`async function ${name}(`), page.indexOf(`function ${next}(`))
    .replace(/\/\*\*[\s\S]*?\*\//g, '').replace(/async\s*$/, '')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const previewResult = Vue.ref({ action: 'allow' })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const state = Vue.ref(false)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const rejection = { action: 'block', error_code: 'CONTENT_INPUT_TOO_LARGE', coverage: { status: 'skipped' } }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reject = async () => {
    // 核对 previewResult、value 满足 check-content-safety-coverage 的回归契约，失败即停止验收
    assert.equal(previewResult.value, null, 'clear stale success before sending')
    // 核对 state、value 满足 check-content-safety-coverage 的回归契约，失败即停止验收
    assert.equal(state.value, true)
    // 结束当前分支并向调用方传递结果或错误。
    throw { response: { data: { data: rejection } } }
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const execute = new Function('previewResult', 'previewing', 'previewForm', 'previewFile', 'contentSafety',
    'scopedBody', 't', 'auth', 'enterpriseId', 'FormData', 'lifecycle', 'hasEnterprise', 'workspaceReady',
    'errorMessage', 'contentSafetyAllowed', 'licenseGate', 'ElMessage',
    `${scopedHandler}; ${handler}; return ${name}()`)
  // 通过 execute 完成 check-content-safety-coverage 此阶段的边界操作
  await execute(previewResult, state, {}, Vue.ref({}), { previewText: reject, previewFile: reject },
    value => value, key => key, { isAdmin: false }, Vue.ref(7), class { append() {} },
    createRequestLifecycle(), Vue.ref(true), Vue.ref(true), Vue.ref(''), Vue.ref(true),
    // 本组测试验证预览结果，使用本次明确通过的组件检查。
    { ensure: async () => true, reason: action => action }, { warning() {} })
  // 核对 previewResult、value 满足 check-content-safety-coverage 的回归契约，失败即停止验收
  assert.deepEqual(previewResult.value, rejection)
  // 核对 state、value 满足 check-content-safety-coverage 的回归契约，失败即停止验收
  assert.equal(state.value, false)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('Both preview handlers replace stale success with the current rejection.')

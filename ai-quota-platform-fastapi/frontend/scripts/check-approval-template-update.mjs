/** F06: preserve actual template/workflow toggle JSON while tightening backend update validation. */
// Run production Vue handlers locally; the companion MySQL test replays captured requests.
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { validateComponent } from './helpers/vue.mjs'

// This page exposes creation and toggle controls; name/description updates use the API contract.
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 经 read 准备 source，供后续回归核对使用
const source = read('../src/views/platform/ApprovalManagement.vue')
// 通过 validateComponent 完成 check-approval-template-update 此阶段的边界操作
validateComponent(source, 'ApprovalManagement.vue')
// 保存 script 的阶段状态，供 check-approval-template-update 后续判断与输出使用
const script = parse(source).descriptor.scriptSetup.content
// 固定 names 的成员与顺序，使后续处理有明确输入范围
const names = ['toggleTemplate', 'toggleWorkflow']
// 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 declarations，供后续回归核对使用
const declarations = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
  node.type === 'VariableDeclaration' && node.declarations.some(item => names.includes(item.id.name)))
// 核对 declarations、length 满足 check-approval-template-update 的回归契约，失败即停止验收
assert.equal(declarations.length, names.length)
// 经 declarations.map(node => script.slice(node.start, node… 准备 code，供后续回归核对使用
const code = declarations.map(node => script.slice(node.start, node.end)).join('\n')
// 固定 requests 的成员与顺序，使后续处理有明确输入范围
const requests = []
// 保存 checked 的阶段状态，供 check-approval-template-update 后续判断与输出使用
let checked = 0

// 逐项处理 ，限定本轮处理的输入范围
for (const language of ['zh-CN', 'en']) {
  // Use the real bilingual messages so valid false produces the normal disabled notification.
  const messages = Object.assign({}, ...['approvals', 'common'].map(name =>
    JSON.parse(read(`../src/locales/${language}/${name}.json`))))
  // 固定 successes 的成员与顺序，使后续处理有明确输入范围
  const successes = []
  // 为 t 固定可复用的处理边界，调用时再执行函数体
  const t = (key, params = {}) => {
    // 经 key.split('.').reduce 准备 value，供后续回归核对使用
    const value = key.split('.').reduce((current, part) => current?.[part], messages)
    // 核对 value 满足 check-approval-template-update 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', `missing ${language}/${key}`)
    // 将 value、replace、_、name、String 交还调用方，结束本次处理路径
    return value.replace(/\{(\w+)\}/g, (_, name) => String(params[name]))
  }
  // 固定 bindings 的成员与顺序，使后续处理有明确输入范围
  const bindings = {
    // 本矩阵验证已授权的审批业务契约，组件撤权另由八组件回归实际执行。
    ensureTemplates: async () => true,
    t, canManageTemplate: row => row.manageable,
    ElMessage: { success: message => successes.push(message) },
    request: { put: async (path, body) => {
      // Round-trip JSON exactly as the HTTP client does, retaining boolean false as a present key.
      requests.push({ path, body: JSON.parse(JSON.stringify(body)) })
      // 将 code 交还调用方，结束本次处理路径
      return { code: 200 }
    } }
  }
  // 经 new Function(...Object.keys(bindings), `${code}\nretur… 准备 page，供后续回归核对使用
  const page = new Function(...Object.keys(bindings), `${code}\nreturn {${names.join(',')}}`)(...Object.values(bindings))
  // 逐项处理 names，限定本轮处理的输入范围
  for (const handler of names) {
    // 逐项处理 ，限定本轮处理的输入范围
    for (const enabled of [false, true]) {
      // 固定 row 的成员与顺序，使后续处理有明确输入范围
      const row = { id: 7, code: 'f06-template', manageable: true, enabled: !enabled, is_active: !enabled }
      // 通过 page[handler] 完成 check-approval-template-update 此阶段的边界操作
      await page[handler](row, enabled)
      // 保存 expectedPath 的阶段状态，供 check-approval-template-update 后续判断与输出使用
      const expectedPath = handler === 'toggleTemplate' ? '/approval/templates/7/toggle' : '/approval/workflows/f06-template/toggle'
      // 核对 requests、at 满足 check-approval-template-update 的回归契约，失败即停止验收
      assert.deepEqual(requests.at(-1), { path: expectedPath, body: { is_active: enabled } })
      // 根据 handler 区分处理路径，只推进当前适用的逻辑
      if (handler === 'toggleWorkflow') assert.equal(row.enabled, enabled)
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    }
  }
  // 核对 successes、length 满足 check-approval-template-update 的回归契约，失败即停止验收
  assert.equal(successes.length, 4)
  // A caller lacking permission must still be stopped before a template update request is sent.
  const before = requests.length
  // 通过 page.toggleTemplate 完成 check-approval-template-update 此阶段的边界操作
  await page.toggleTemplate({ id: 7, manageable: false, is_active: true }, false)
  // 核对 requests、length 满足 check-approval-template-update 的回归契约，失败即停止验收
  assert.equal(requests.length, before)
  // 推进 checked 的累计状态，将本轮处理计入后续判断
  checked++
}

// Emit machine-readable payloads for isolated HTTP acceptance, or a concise local check summary.
if (process.argv.includes('--wire-json')) console.log(JSON.stringify({ checked, requests }))
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
else console.log(`Approval template update checks passed: ${checked} scenarios`)

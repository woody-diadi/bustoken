/** Guard real production chunks, on-demand UI resolution and lazy chart loading. */
import assert from 'node:assert/strict'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 node:zlib 的正式接口，避免在本模块复制其实现
import { gzipSync } from 'node:zlib'
// 复用 vite 的正式接口，避免在本模块复制其实现
import { build, createLogger } from 'vite'

// Keep artifacts in memory so smoke checks cannot overwrite a deployment's dist directory.
const warnings = []
// 经 createLogger 准备 logger，供后续回归核对使用
const logger = createLogger('silent')
// 同步 logger.warn 的阶段状态，使后续读取反映本次处理结果
logger.warn = message => warnings.push(message)
// 同步 logger.warnOnce 的阶段状态，使后续读取反映本次处理结果
logger.warnOnce = message => warnings.push(message)
// 经 build 准备 result，供后续回归核对使用
const result = await build({
  root: fileURLToPath(new URL('..', import.meta.url)), customLogger: logger,
  build: { write: false },
  plugins: [{
    name: 'verify-on-demand-components', enforce: 'post',
    // 定义方法 transform，由调用方按声明参数触发
    transform(code, id) {
      // Unresolved Element Plus components/directives would render incorrectly without global registration.
      if (!id.endsWith('.vue')) return
      // 通过 assert 完成 check-build-budget 此阶段的边界操作
      assert(!/_resolveComponent\(["'](?:el-|El)[A-Za-z-]+["']\)/.test(code), `Unresolved UI component: ${id}`)
      // 通过 assert 完成 check-build-budget 此阶段的边界操作
      assert(!/_resolveDirective\(["']loading["']\)/.test(code), `Unresolved loading directive: ${id}`)
    },
  }],
})
// 核对 warnings 满足 check-build-budget 的回归契约，失败即停止验收
assert.deepEqual(warnings, [], 'Production build must not reintroduce chunk or import warnings')

// Enforce the original Vite 500 kB budget rather than raising or suppressing its warning threshold.
const chunks = result.output.filter(item => item.type === 'chunk')
// 经 Map 准备 byName，供后续回归核对使用
const byName = new Map(chunks.map(chunk => [chunk.fileName, chunk]))
// 逐项处理 chunks，限定本轮处理的输入范围
for (const chunk of chunks) {
  // 通过 assert 完成 check-build-budget 此阶段的边界操作
  assert(Buffer.byteLength(chunk.code) <= 500_000, `${chunk.fileName} exceeded the 500 kB budget`)
}
// 经 chunks.find 准备 entry，供后续回归核对使用
const entry = chunks.find(chunk => chunk.isEntry)
// 通过 assert 完成 check-build-budget 此阶段的边界操作
assert(entry, 'Application entry must exist')
// 经 Set 准备 initial，供后续回归核对使用
const initial = new Set()
// 定义函数 visit，接收 name
function visit(name) {
  // Count transitive static dependencies, not just the apparently smaller entry file.
  if (initial.has(name)) return
  // 经 byName.get 准备 chunk，供后续回归核对使用
  const chunk = byName.get(name)
  // 通过 assert 完成 check-build-budget 此阶段的边界操作
  assert(chunk, `Missing static chunk: ${name}`)
  // 通过 initial.add 完成 check-build-budget 此阶段的边界操作
  initial.add(name)
  // 通过 chunk.imports.forEach 完成 check-build-budget 此阶段的边界操作
  chunk.imports.forEach(visit)
}
// 通过 visit 完成 check-build-budget 此阶段的边界操作
visit(entry.fileName)
// 通过 assert 完成 check-build-budget 此阶段的边界操作
assert(![...initial].some(name => /\/(?:charts|chart-renderer|vue-template-compiler)-/.test(name)), 'Charts and the dashboard compiler must remain route-lazy')
// 经 [...initial].reduce 准备 initialBytes，供后续回归核对使用
const initialBytes = [...initial].reduce((total, name) => total + Buffer.byteLength(byName.get(name).code), 0)
// 经 [...initial].reduce 准备 initialGzip，供后续回归核对使用
const initialGzip = [...initial].reduce((total, name) => total + gzipSync(byName.get(name).code).byteLength, 0)
// 通过 assert 完成 check-build-budget 此阶段的边界操作
assert(initialBytes < 1_000_000, `Initial static JS exceeded 1 MB: ${initialBytes}`)

// Imperative services and loading directives still need CSS after removing the full theme import.
const css = result.output.filter(item => item.type === 'asset' && item.fileName.endsWith('.css'))
  .map(item => String(item.source)).join('\n')
// 逐项处理 ，限定本轮处理的输入范围
for (const selector of ['.el-message', '.el-message-box', '.el-loading-mask', '.el-select', '.el-table']) {
  // 通过 assert 完成 check-build-budget 此阶段的边界操作
  assert(css.includes(selector), `Missing on-demand UI style: ${selector}`)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log(`Build budgets passed: ${chunks.length} chunks, largest ${Math.max(...chunks.map(chunk => Buffer.byteLength(chunk.code)))} bytes; initial static JS ${initialBytes} bytes (${initialGzip} gzip); charts remain lazy.`)

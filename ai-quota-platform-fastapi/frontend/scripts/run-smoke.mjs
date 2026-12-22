/** Run every check script and the backend contract gate, reporting all failures. */
import { readdirSync } from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, resolve } from 'node:path'
// 复用 node:child_process 的正式接口，避免在本模块复制其实现
import { spawnSync } from 'node:child_process'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'

// Discover checks from the script directory so adding a regression cannot leave it out of smoke.
const directory = dirname(fileURLToPath(import.meta.url))
// 初始化或更新当前状态，供后续渲染和交互使用。
const checks = readdirSync(directory).filter(name => /^check-.*\.mjs$/.test(name)).sort()
// An empty discovery result cannot certify the frontend contract.
if (!checks.length) throw new Error('No frontend regression scripts were found')
// 初始化或更新当前状态，供后续渲染和交互使用。
const commands = checks.map(name => [name, process.execPath, [resolve(directory, name)]])
// Include the cross-stack gate using the caller's selected Python environment.
commands.push(['fullstack-release', process.env.PYTHON || 'python', ['../tools/validate_fullstack_release.py']])
// 初始化或更新当前状态，供后续渲染和交互使用。
const failed = []
// Run separate processes to isolate check state and collect every failure in a single invocation.
for (const [name, executable, args] of commands) {
  // 通过 console.log 输出此处的诊断或检查结果
  console.log(`\nRunning ${name}`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = spawnSync(executable, args, { cwd: resolve(directory, '..'), stdio: 'inherit', shell: false })
  // Launch errors and failed checks both make the overall gate fail.
  if (result.error || result.status !== 0) {
    // 经 failed.push 累积本轮成员，让后续处理使用完整列表
    failed.push(name)
    // 根据当前状态选择对应的界面或交互分支。
    if (result.error) console.error(result.error.message)
  }
}
// Report aggregate success while keeping a nonzero exit status for CI when any check fails.
console.log(`\nFrontend gates: ${commands.length - failed.length}/${commands.length} passed`)
// 根据当前状态选择对应的界面或交互分支。
if (failed.length) {
  // 通过 console.error 输出此处的诊断或检查结果
  console.error(`Failed: ${failed.join(', ')}`)
  // 同步 process.exitCode 的阶段状态，使后续读取反映本次处理结果
  process.exitCode = 1
}

#!/usr/bin/env node
/** 检查导航分组、组件路由和中英文菜单文案的完整性。 */
/**
 * FE-01 smoke：路由 / 菜单 / 组件存在性校验。
 *
 * 校验规则：
 *   1. navigation.js 中每个菜单项的 component 动态导入路径必须指向
 *      真实存在的 .vue 文件（菜单不得指向不存在页面）。
 *   2. path / name 全局唯一；roles 只能是受控角色集合。
 *   3. 每个菜单 label 与分组 label 在 zh-CN/en 的 menu.json 中都存在。
 *   4. 基线 17 条认证导航（retain/replace）必须全部保留。
 *   5. 输出当前导航快照与 checksum，供回归对比。
 *
 * 用法：npm run smoke:navigation
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { readFileSync, existsSync } from 'node:fs'
// 复用 node:crypto 的正式接口，避免在本模块复制其实现
import { createHash } from 'node:crypto'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath, pathToFileURL } from 'node:url'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, join, resolve } from 'node:path'

// 初始化或更新当前状态，供后续渲染和交互使用。
const here = dirname(fileURLToPath(import.meta.url))
// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(here, '..')

// 初始化或更新当前状态，供后续渲染和交互使用。
const { navigationGroups } = await import(
  pathToFileURL(join(frontendRoot, 'src', 'router', 'navigation.js')).href
)

// 初始化或更新当前状态，供后续渲染和交互使用。
const VALID_ROLES = new Set([
  'admin',
  'enterprise_owner',
  'finance_admin',
  'operations_admin',
  'department_admin',
  'project_manager',
  'employee'
])

// QUOTA_EQ_QUOTA_COST_BASELINE.md 第 1 节的 17 条认证导航基线
const BASELINE_PATHS = [
  '/dashboard',
  '/usage',
  '/operation-history',
  '/audit-logs',
  '/records',
  '/my-keys',
  '/supply',
  '/quota-governance',
  '/organization',
  '/reconciliation',
  '/alert-settings',
  '/approvals',
  '/users',
  '/user-rate-limits',
  '/roles',
  '/ip-whitelist',
  '/system-management'
]

// 初始化或更新当前状态，供后续渲染和交互使用。
const menuZh = JSON.parse(readFileSync(join(frontendRoot, 'src', 'locales', 'zh-CN', 'menu.json'), 'utf-8'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const menuEn = JSON.parse(readFileSync(join(frontendRoot, 'src', 'locales', 'en', 'menu.json'), 'utf-8'))

/** 按点号路径读取 locale bundle，判断导航文案是否存在。 */
function i18nKeyExists(bundle, dottedKey) {
  // 结束当前分支并向调用方传递结果或错误。
  return dottedKey.split('.').reduce((node, key) => node?.[key], bundle) !== undefined
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const failures = []
// 初始化或更新当前状态，供后续渲染和交互使用。
const seenPaths = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const seenNames = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const snapshot = []
// 初始化或更新当前状态，供后续渲染和交互使用。
let itemCount = 0

// 遍历当前集合，逐项更新页面状态或输出。
for (const group of navigationGroups) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!i18nKeyExists(menuZh, group.label) || !i18nKeyExists(menuEn, group.label)) {
    // 经 failures.push 累积本轮成员，让后续处理使用完整列表
    failures.push(`分组 ${group.key} 的 label ${group.label} 在 menu.json 中缺失`)
  }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const item of group.items) {
    // 同步 itemCount 的阶段状态，使后续读取反映本次处理结果
    itemCount += 1
    // 经 snapshot.push 累积本轮成员，让后续处理使用完整列表
    snapshot.push(`${item.path}|${item.name}|${group.key}`)

    // 根据当前状态选择对应的界面或交互分支。
    if (seenPaths.has(item.path)) failures.push(`路径重复：${item.path}（${seenPaths.get(item.path)} 与 ${item.name}）`)
    // 通过 seenPaths.set 完成 check-navigation 此阶段的边界操作
    seenPaths.set(item.path, item.name)
    // 根据当前状态选择对应的界面或交互分支。
    if (seenNames.has(item.name)) failures.push(`路由名重复：${item.name}`)
    // 通过 seenNames.set 完成 check-navigation 此阶段的边界操作
    seenNames.set(item.name, item.path)

    // 遍历当前集合，逐项更新页面状态或输出。
    for (const role of item.roles || []) {
      // 根据当前状态选择对应的界面或交互分支。
      if (!VALID_ROLES.has(role)) failures.push(`${item.name} 使用未知角色 ${role}`)
    }

    // 根据当前状态选择对应的界面或交互分支。
    if (!i18nKeyExists(menuZh, item.label)) failures.push(`${item.name} 的 label ${item.label} 在 zh-CN/menu.json 中缺失`)
    // 根据当前状态选择对应的界面或交互分支。
    if (!i18nKeyExists(menuEn, item.label)) failures.push(`${item.name} 的 label ${item.label} 在 en/menu.json 中缺失`)

    // 初始化或更新当前状态，供后续渲染和交互使用。
    const source = item.component?.toString() || ''
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const importMatch = source.match(/import\(\s*['"]([^'"]+)['"]\s*\)/)
    // 根据当前状态选择对应的界面或交互分支。
    if (!importMatch) {
      // 经 failures.push 累积本轮成员，让后续处理使用完整列表
      failures.push(`${item.name} 的 component 不是动态导入`)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const componentPath = resolve(join(frontendRoot, 'src', 'router'), importMatch[1])
      // 根据当前状态选择对应的界面或交互分支。
      if (!existsSync(componentPath)) {
        // 经 failures.push 累积本轮成员，让后续处理使用完整列表
        failures.push(`${item.name} 指向不存在的组件文件：${importMatch[1]}`)
      }
    }
  }
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const baselinePath of BASELINE_PATHS) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!seenPaths.has(baselinePath)) {
    // 经 failures.push 累积本轮成员，让后续处理使用完整列表
    failures.push(`基线导航缺失：${baselinePath}（parity matrix 不允许无解释减少）`)
  }
}

// 通过 snapshot.sort 完成 check-navigation 此阶段的边界操作
snapshot.sort()
// 初始化或更新当前状态，供后续渲染和交互使用。
const checksum = createHash('sha256').update(snapshot.join('\n')).digest('hex')
// 通过 console.log 输出此处的诊断或检查结果
console.log(`导航项：${itemCount}（基线 ${BASELINE_PATHS.length} 条全部保留）`)
// 通过 console.log 输出此处的诊断或检查结果
console.log('导航快照：')
// 遍历当前集合，逐项更新页面状态或输出。
for (const line of snapshot) console.log(`  ${line}`)
// 通过 console.log 输出此处的诊断或检查结果
console.log(`checksum: ${checksum}`)

// 根据当前状态选择对应的界面或交互分支。
if (failures.length) {
  // 通过 console.error 输出此处的诊断或检查结果
  console.error(`\n导航校验失败（${failures.length}）：`)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const failure of failures) console.error(`  - ${failure}`)
  // 通过 process.exit 完成 check-navigation 此阶段的边界操作
  process.exit(1)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('路由/菜单/组件存在性检查通过。')

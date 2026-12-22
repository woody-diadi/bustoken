#!/usr/bin/env node
/** 检查前端 API 调用与冻结 OpenAPI 契约的路径、方法和参数一致性。 */
/**
 * FE-01 smoke：前端 API client 契约校验。
 *
 * 校验规则：
 *   1. src/api/** 中所有 request.* 调用的 method+path 必须存在于冻结
 *      OpenAPI（docs/openapi/quota_eq_backend_openapi.json）。
 *   2. 禁止出现已删除的旧端点（quota-pools / quota-grants /
 *      quota-source-lots / budget-accounts / balances / 旧 rates /
 *      quota-reset 系列 / close-to-manager|enterprise / 旧 capacity 汇总）。
 *
 * 用法：npm run smoke:api
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { readFileSync, readdirSync } from 'node:fs'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import { dirname, join, resolve } from 'node:path'
// Use syntax-aware expansion so dynamic endpoint branches participate in the existing gate.
import { requestCalls } from './helpers/api-contract.mjs'

// 初始化或更新当前状态，供后续渲染和交互使用。
const here = dirname(fileURLToPath(import.meta.url))
// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = resolve(here, '..')
// 初始化或更新当前状态，供后续渲染和交互使用。
const openapiPath = resolve(frontendRoot, '../docs/openapi/quota_eq_backend_openapi.json')

// 初始化或更新当前状态，供后续渲染和交互使用。
const openapi = JSON.parse(readFileSync(openapiPath, 'utf-8'))
/** 将 OpenAPI 与调用点路径中的模板参数归一化为可比较的路径键。 */
const normalizePath = (value) =>
  value
    .replace(/\$\{[^}]*\}/g, '{}') // 前端模板参数
    .replace(/\{[^}]*\}/g, '{}') // OpenAPI 路径参数
    .replace(/\/+$/, '')

// 初始化或更新当前状态，供后续渲染和交互使用。
const contract = new Map() // normalized path -> Set(method)
// 遍历当前集合，逐项更新页面状态或输出。
for (const [rawPath, methods] of Object.entries(openapi.paths || {})) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = normalizePath(rawPath)
  // 根据当前状态选择对应的界面或交互分支。
  if (!contract.has(key)) contract.set(key, new Set())
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const method of Object.keys(methods)) {
    // 通过 contract.get(key).add 完成 check-api-contract 此阶段的边界操作
    contract.get(key).add(method.toUpperCase())
  }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const REQUIRED_QUERY_PARAMETERS = {
  '/api/v1/quota-accounts': [
    'enterprise_id', 'keyword', 'scope_type', 'status', 'department_id', 'project_id',
    'owner_user_id', 'access_key_id', 'has_cycle_policy', 'low_balance', 'page', 'per_page'
  ],
  '/api/v1/quota-cycle-policies': ['enterprise_id', 'quota_account_id', 'page', 'per_page'],
  '/api/v1/quota-cycle-waiting-requests': ['enterprise_id', 'quota_cycle_id', 'page', 'per_page'],
  '/api/v1/enterprises': ['keyword', 'page', 'per_page'],
  '/api/v1/departments': ['enterprise_id', 'keyword', 'page', 'per_page'],
  '/api/v1/projects': ['enterprise_id', 'keyword', 'page', 'per_page'],
  '/api/v1/projects/{project_id}/department-allocations': [
    'enterprise_id', 'keyword', 'status', 'page', 'per_page'
  ],
  '/api/v1/providers': ['enterprise_id', 'keyword', 'page', 'per_page'],
  '/api/v1/provider-accounts': [
    'enterprise_id', 'provider_id', 'availability_mode', 'manual_status', 'keyword', 'page', 'per_page'
  ],
  '/api/v1/provider-usage-cap-policies': [
    'enterprise_id', 'scope_type', 'status', 'page', 'per_page'
  ],
  '/api/v1/quota-eq-rate-catalogs': ['enterprise_id', 'page', 'per_page']
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const REQUIRED_FE03_OPERATIONS = [
  ['get', '/api/v1/provider-usage-cap-policies/{policy_id}'],
  ['get', '/api/v1/provider-usage-cap-policy-resolution']
]

// 已删除的旧端点（重构方案 14.2；不提供别名）
const FORBIDDEN_PATTERNS = [
  /\/quota-pools\b/,
  /\/quota-source-lots\b/,
  /\/quota-grants\b/,
  /\/budget-accounts\b/,
  /\/balances\b/,
  /\/quota-reset/,
  /\/close-to-(manager|enterprise)\b/,
  /\/window-policies\b/,
  /\/subscription-cost-segments\b/
]

// 初始化或更新当前状态，供后续渲染和交互使用。
const apiDir = join(frontendRoot, 'src', 'api')

// 初始化或更新当前状态，供后续渲染和交互使用。
let checked = 0
// 初始化或更新当前状态，供后续渲染和交互使用。
const failures = []

// 遍历当前集合，逐项更新页面状态或输出。
for (const [method, path] of REQUIRED_FE03_OPERATIONS) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!openapi.paths?.[path]?.[method]) failures.push(`${method.toUpperCase()} ${path} 缺少 FE-03 冻结契约`)
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const [path, expectedNames] of Object.entries(REQUIRED_QUERY_PARAMETERS)) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const operation = openapi.paths?.[path]?.get
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const actualNames = new Set(
    (operation?.parameters || [])
      .filter((parameter) => parameter.in === 'query')
      .map((parameter) => parameter.name)
  )
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const name of expectedNames) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!actualNames.has(name)) failures.push(`GET ${path} 缺少 FE-02 查询参数 ${name}`)
  }
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const file of readdirSync(apiDir).filter((name) => name.endsWith('.js'))) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const source = readFileSync(join(apiDir, file), 'utf-8')
  // Check each possible method/path pair, including endpoint maps and conditional URLs.
  for (const call of requestCalls(source, file)) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const method = call.method
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const rawPath = call.path
    // 同步 checked 的阶段状态，使后续读取反映本次处理结果
    checked += 1
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const normalized = normalizePath(`/api/v1${rawPath}`)

    // 遍历当前集合，逐项更新页面状态或输出。
    for (const forbidden of FORBIDDEN_PATTERNS) {
      // 根据当前状态选择对应的界面或交互分支。
      if (forbidden.test(rawPath)) {
        // 经 failures.push 累积本轮成员，让后续处理使用完整列表
        failures.push(`${file}: ${method} ${rawPath} 命中已删除旧端点 ${forbidden}`)
      }
    }

    // 旧 GET /rates 与 POST /rates 已删除；新价目表在 /quota-eq-rate-catalogs
    if (normalized === '/api/v1/rates') {
      // 经 failures.push 累积本轮成员，让后续处理使用完整列表
      failures.push(`${file}: ${method} ${rawPath} 旧 /rates 端点已删除`)
      // 跳过本轮剩余步骤，继续下一次循环
      continue
    }
    // 旧 GET /provider-accounts/{id}/quota 已拆分为原生 quota-windows
    if (normalized === '/api/v1/provider-accounts/{}/quota' && method === 'GET') {
      // 经 failures.push 累积本轮成员，让后续处理使用完整列表
      failures.push(`${file}: GET ${rawPath} 旧 quota 汇总端点已删除，请用 quota-windows`)
      // 跳过本轮剩余步骤，继续下一次循环
      continue
    }
    // 旧 GET /account-pools/{id}/capacity 改为 availability-summary
    if (normalized === '/api/v1/account-pools/{}/capacity') {
      // 经 failures.push 累积本轮成员，让后续处理使用完整列表
      failures.push(`${file}: GET ${rawPath} 旧 capacity 端点已删除，请用 availability-summary`)
      // 跳过本轮剩余步骤，继续下一次循环
      continue
    }

    // 初始化或更新当前状态，供后续渲染和交互使用。
    const methods = contract.get(normalized)
    // 根据当前状态选择对应的界面或交互分支。
    if (!methods) {
      // 经 failures.push 累积本轮成员，让后续处理使用完整列表
      failures.push(`${file}: ${method} ${rawPath} 不在冻结 OpenAPI（规范化为 ${normalized}）`)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (!methods.has(method)) {
      // 经 failures.push 累积本轮成员，让后续处理使用完整列表
      failures.push(`${file}: ${method} ${rawPath} 方法不在契约中（可用：${[...methods].join('/')}）`)
    }
  }
}

// Missing client discovery is a broken gate, not evidence of API compatibility.
if (checked === 0) failures.push('未检查到任何 API 调用点，不能判定契约通过')

// 通过 console.log 输出此处的诊断或检查结果
console.log(`冻结契约：${openapiPath}`)
// 通过 console.log 输出此处的诊断或检查结果
console.log(`OpenAPI 路径：${contract.size}；检查调用点：${checked}`)
// 根据当前状态选择对应的界面或交互分支。
if (failures.length) {
  // 通过 console.error 输出此处的诊断或检查结果
  console.error(`\n契约校验失败（${failures.length}）：`)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const failure of failures) console.error(`  - ${failure}`)
  // 通过 process.exit 完成 check-api-contract 此阶段的边界操作
  process.exit(1)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('API client 路径全部存在于冻结 OpenAPI，且无已删除旧端点。')

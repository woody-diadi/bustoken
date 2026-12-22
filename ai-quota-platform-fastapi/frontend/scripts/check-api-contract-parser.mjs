/** Prove that real client forms cannot evade contract inspection. */
import assert from 'node:assert/strict'
// 复用 ./helpers/api-contract.mjs 的正式接口，避免在本模块复制其实现
import { requestCalls } from './helpers/api-contract.mjs'

// Mix the real client forms with a commented-out request that must never count as coverage.
const source = [
  "import api from '../utils/request'",
  "const endpoints = { accounts: '/provider-accounts', users: '/users' }",
  "// api.get('/comment-only')",
  "api.get(hasSlug ? `/public/branding/${slug}` : '/public/branding')",
  "api.get(endpoints[type])",
  "api['post']('/providers', body)",
  "api.get(`/providers/${id}/configuration-workspace`)",
].join('\n')
// Freeze the expected call set independently of the parser, including both conditional branches.
assert.deepEqual(requestCalls(source, 'client.js').map(({ method, path }) => [method, path]), [
  ['GET', '/public/branding/{}'], ['GET', '/public/branding'],
  ['GET', '/provider-accounts'], ['GET', '/users'], ['POST', '/providers'],
  ['GET', '/providers/{}/configuration-workspace'],
])
// Unsupported syntax must fail explicitly rather than reduce the number of inspected calls.
for (const call of ["api.get(dynamicUrl)", "api({url: '/users'})", "api[verb]('/users')"]) {
  // 核对 requestCalls、call 满足 check-api-contract-parser 的回归契约，失败即停止验收
  assert.throws(() => requestCalls("import api from '../utils/request'\n" + call, 'unverified.js'), /unverified/)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('API inspection covers conditional URLs, lookup maps, aliases and computed methods; unsupported calls fail.')

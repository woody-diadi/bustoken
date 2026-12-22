/** 回归实际页面函数与权限展示，避免再次出现实测发现的权限/输入失配。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { babelParse, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref } from 'vue'
// 复用 ../src/router/navigation.js 的正式接口，避免在本模块复制其实现
import { applicationRoutes, canAccessNavigation } from '../src/router/navigation.js'
// 复用 ../src/utils/rateLimitInput.js 的正式接口，避免在本模块复制其实现
import { validRateLimitInput } from '../src/utils/rateLimitInput.js'
// 复用 ../src/utils/permissionDisplay.js 的正式接口，避免在本模块复制其实现
import { permissionDisplay, permissionGroupLabel } from '../src/utils/permissionDisplay.js'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { validateComponent } from './helpers/vue.mjs'

// 源码通过编译器定位实际函数；外部请求被捕获，不连接业务服务。
const read = name => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8')
// 为 functions 固定可复用的处理边界，调用时再执行函数体
const functions = (source, names, bindings) => {
  // 同时支持普通函数和页面原有的箭头声明，执行原始函数体而非复制业务逻辑。
  const script = parse(source).descriptor.scriptSetup.content
  // 经 babelParse(script, { sourceType: 'module' }).program.b… 准备 declarations，供后续回归核对使用
  const declarations = babelParse(script, { sourceType: 'module' }).program.body.filter(node =>
    node.type === 'FunctionDeclaration' && names.includes(node.id.name)
    || node.type === 'VariableDeclaration' && node.declarations.some(item => names.includes(item.id.name)))
  // 核对 declarations、length 满足 check-qa-role-regressions 的回归契约，失败即停止验收
  assert.equal(declarations.length, names.length)
  // 经 declarations.map(node => script.slice(node.start, node… 准备 code，供后续回归核对使用
  const code = declarations.map(node => script.slice(node.start, node.end)).join('\n')
  // 将 Function、Object、keys、bindings、code 交还调用方，结束本次处理路径
  return new Function(...Object.keys(bindings), `${code}\nreturn {${names.join(',')}}`)(...Object.values(bindings))
}

// 前端路由直接沿用后端成本角色；有历史菜单编码也不能绕过硬角色边界。
const reconciliation = applicationRoutes.find(item => item.path === '/reconciliation')
// 逐项处理 ，限定本轮处理的输入范围
for (const role of ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin', 'department_admin', 'project_manager', 'employee']) {
  // 核对 canAccessNavigation、reconciliation、role 满足 check-qa-role-regressions 的回归契约，失败即停止验收
  assert.equal(canAccessNavigation(reconciliation, { role }), ['admin', 'enterprise_owner', 'finance_admin', 'operations_admin'].includes(role))
}

// 两个报告动作具有同一权限门禁，部门 SLA 读取路由仍存在。
const sla = read('views/analytics/SlaOperations.vue')
// 核对 sla 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.match(sla, /<el-button v-if="canReport"[^>]*@click="submitReport\('preview'\)"/)
// 核对 sla 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.match(sla, /<el-button v-if="canReport"[^>]*@click="submitReport\('generate'\)"/)
// 核对 canAccessNavigation、applicationRoutes、find、item、path 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(canAccessNavigation(applicationRoutes.find(item => item.path === '/sla-operations'), { role: 'department_admin' }), true)

// P14：执行真实页面加载函数，确认姓名补全不会让无用户管理权限的角色额外请求用户列表。
const organization = read('views/governance/OrganizationManagement.vue')
// 逐项处理 ，限定本轮处理的输入范围
for (const role of ['project_manager', 'admin', 'enterprise_owner', 'department_admin', 'finance_admin', 'operations_admin', 'employee']) {
  // 角色属性沿用登录 store 的接口；目录数据只模拟后端已授权返回的范围。
  const allowed = ['admin', 'enterprise_owner', 'department_admin'].includes(role)
  // 固定 auth 的成员与顺序，使后续处理有明确输入范围
  const auth = {
    user: { id: 7, username: 'Current manager', role },
    isAdmin: role === 'admin',
    isEnterpriseOwner: role === 'enterprise_owner',
    isDepartmentAdmin: role === 'department_admin'
  }
  // 固定 directoryRequests 的成员与顺序，使后续处理有明确输入范围；固定 permissionMessages 的成员与顺序，使后续处理有明确输入范围
  const directoryRequests = [], permissionMessages = []
  // 将 projectRows 纳入响应式状态，使界面跟随其变化更新；将 loading 纳入响应式状态，使界面跟随其变化更新；将 loadError 纳入响应式状态，使界面跟随其变化更新
  const projectRows = ref([]), loading = ref(false), loadError = ref('')
  // 保存 projectLoads 的阶段状态，供 check-qa-role-regressions 后续判断与输出使用；保存 departmentLoads 的阶段状态，供 check-qa-role-regressions …
  let projectLoads = 0, departmentLoads = 0
  // 经 functions 准备 page，供后续回归核对使用
  const page = functions(organization, ['loadAll', 'primeNameCaches', 'userName'], {
    auth, enterpriseId: ref(23), userNames: new Map(), loading, loadError,
    // 业务列表的成功结果与用户目录独立，重复查询必须继续刷新项目数据。
    projects: projectRows, departments: ref([]), departmentPagination: {}, projectPagination: {},
    loadEnterprises: async () => {},
    loadDepartments: async () => { departmentLoads += 1 },
    loadProjects: async () => {
      // 同步 projectLoads 的阶段状态，使后续读取反映本次处理结果
      projectLoads += 1
      // 同步 projectRows.value 的阶段状态，使后续读取反映本次处理结果
      projectRows.value = [{ id: projectLoads, project_manager_id: 7, name: 'Own project' }]
    },
    createLookupLoader: (type, fixedParams) => async query => {
      // 模拟原来的 403 先提示再 reject；仅 catch 失败不能让这条回归通过。
      directoryRequests.push({ type, params: fixedParams(), query })
      // 根据 allowed 区分处理路径，只推进当前适用的逻辑
      if (!allowed) {
        // 经 permissionMessages.push 累积本轮成员，让后续处理使用完整列表
        permissionMessages.push('权限不足')
        // 将此路径的失败交给调用方处理，避免按成功状态继续推进
        throw new Error('AUTH_PERMISSION_DENIED')
      }
      // 将 items、id、label 交还调用方，结束本次处理路径
      return { items: [{ id: 8, label: 'Authorized colleague' }] }
    },
    t: key => key
  })
  // 首次加载和再次查询都走实际 loadAll，防止只修复某个按钮入口。
  for (const count of [1, 2]) {
    // 通过 page.loadAll 完成 check-qa-role-regressions 此阶段的边界操作
    await page.loadAll()
    // 核对 projectLoads 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(projectLoads, count, role)
    // 核对 departmentLoads 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(departmentLoads, count, role)
    // 核对 projectRows、value 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.deepEqual(projectRows.value, [{ id: count, project_manager_id: 7, name: 'Own project' }], role)
    // 核对 page、userName 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(page.userName('7'), 'Current manager', role)
    // 核对 page、userName 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(page.userName(8), allowed ? 'Authorized colleague' : '—', role)
    // 核对 loading、value 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(loading.value, false, role)
    // 核对 loadError、value 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(loadError.value, '', role)
    // 核对 directoryRequests、length 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.equal(directoryRequests.length, allowed ? count : 0, role)
    // 核对 permissionMessages 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.deepEqual(permissionMessages, [], role)
  }
  // 管理员保留选中企业的过滤，企业主和部门管理员继续由后端限定可见范围。
  for (const request of directoryRequests) {
    // 核对 request 满足 check-qa-role-regressions 的回归契约，失败即停止验收
    assert.deepEqual(request, {
      type: 'users', params: auth.isAdmin ? { enterprise_id: 23 } : {}, query: { page: 1, pageSize: 100 }
    }, role)
  }
}

// 员工已授权主体与待领取主体都从响应中显示，不要求组织目录成功返回。
const quota = read('views/governance/QuotaGovernance.vue')
// 经 functions 准备 subject，供后续回归核对使用
const subject = functions(quota, ['keySubject', 'issuanceSubject', 'issuanceKey', 'primeCaches'], {
  isEmployee: ref(true), departmentNames: new Map(), projectNames: new Map(), keyDirectory: new Map()
})
// 核对 subject、keySubject、scope_type、subject_name 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(subject.keySubject({ scope_type: 'department', subject_name: '测试部门' }), '测试部门')
// 核对 subject、issuanceSubject、subject_name 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(subject.issuanceSubject({ subject_name: '指定项目' }), '指定项目')
// 通过 subject.primeCaches 完成 check-qa-role-regressions 此阶段的边界操作
await subject.primeCaches()
// 缺少治理/目录请求绑定时仍可成功返回，证明员工分支没有发出管理目录请求。
const employee = functions(quota, ['loadEmployeeData'], {
  loading: ref(false), loadError: ref(''), issuancePagination: {}, keyPagination: {},
  issuances: ref([]), accessKeys: ref([]), pageParams: () => ({}), normalizePage: value => value,
  governance: { accessKeyIssuances: async () => ({ items: [], total: 0 }), accessKeys: async () => ({ items: [], total: 0 }) },
  // 定义方法 registerKeys，由调用方按声明参数触发
  registerKeys() {}, loadEmployeeKeyBalances: async () => {},
  primeCaches: () => { assert.fail('employee must not prime directory caches') }, t: key => key
})
// 通过 employee.loadEmployeeData 完成 check-qa-role-regressions 此阶段的边界操作
await employee.loadEmployeeData()

// 真实撤销处理器在409刷新后仍保留重试，结算后的200沿原成功路径刷新。
const canAuthorizeKeys = ref(true), revokeCalls = [], keyRows = [{ id: 4, name: 'test', status: 'active' }]
// 保存 unsettled 的阶段状态，供 check-qa-role-regressions 后续判断与输出使用
let unsettled = true
// 经 functions 准备 revoke，供后续回归核对使用
const revoke = functions(quota, ['canRevokeKey', 'revokeKey'], {
  canAuthorizeKeys, query: ref({}), t: key => key,
  ElMessageBox: { confirm: async () => {} },
  ElMessage: { success: () => revokeCalls.push('success'), info: () => revokeCalls.push('draining'), warning() {} },
  governance: { revokeAccessKey: async () => { if (unsettled) throw { retryable: true }; keyRows[0].status = 'revoked' } },
  isRetryableError: error => error.retryable, isConflictError: () => false,
  loadAccessKeys: async () => { revokeCalls.push('reload'); if (unsettled) keyRows[0].status = 'revoking' }
})
// 核对 revoke、canRevokeKey、keyRows 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(revoke.canRevokeKey(keyRows[0]), true)
// 通过 revoke.revokeKey 完成 check-qa-role-regressions 此阶段的边界操作
await revoke.revokeKey(keyRows[0])
// 核对 keyRows、status 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(keyRows[0].status, 'revoking')
// 核对 revoke、canRevokeKey、keyRows 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(revoke.canRevokeKey(keyRows[0]), true)
// 通过 revoke.revokeKey 完成 check-qa-role-regressions 此阶段的边界操作
await revoke.revokeKey(keyRows[0])
// 核对 revokeCalls 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.deepEqual(revokeCalls, ['draining', 'reload', 'draining', 'reload'])
// 同步 unsettled 的阶段状态，使后续读取反映本次处理结果
unsettled = false
// 通过 revoke.revokeKey 完成 check-qa-role-regressions 此阶段的边界操作
await revoke.revokeKey(keyRows[0])
// 核对 revoke、canRevokeKey、keyRows 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(revoke.canRevokeKey(keyRows[0]), false)
// 核对 revokeCalls、slice 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.deepEqual(revokeCalls.slice(-2), ['success', 'reload'])
// 同步 canAuthorizeKeys.value 的阶段状态，使后续读取反映本次处理结果
canAuthorizeKeys.value = false
// 核对 revoke、canRevokeKey、status 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(revoke.canRevokeKey({ status: 'revoking' }), false)

// 负值、空值和隐式数值写法必须拒绝，0与范围内整数保持明确语义。
for (const value of [-1, '-1', '', null, undefined, ' ', '1e2', '1.5', 'abc', 1000001]) {
  // 核对 validRateLimitInput、value 满足 check-qa-role-regressions 的回归契约，失败即停止验收
  assert.equal(validRateLimitInput(value, 1000000), false, String(value))
}
// 逐项处理 ，限定本轮处理的输入范围
for (const value of [0, '0', 1, '12', ' 24 ', 1000000]) assert.equal(validRateLimitInput(value, 1000000), true)
// 固定 calls 的成员与顺序，使后续处理有明确输入范围；固定 errors 的成员与顺序，使后续处理有明确输入范围；固定 draft 的成员与顺序，使后续处理有明确输入范围
const calls = [], errors = [], draft = { requests_per_minute: '-1', max_concurrency: '0' }
// 固定 batchForm 的成员与顺序，使后续处理有明确输入范围
const batchForm = { applyRequests: true, applyConcurrency: false, requests_per_minute: '', max_concurrency: '-1' }
// 经 read 准备 rateSource，供后续回归核对使用
const rateSource = read('views/platform/UserRateLimitManagement.vue')
// 经 functions 准备 rate，供后续回归核对使用
const rate = functions(rateSource, ['validateLimits', 'saveRow', 'submitBatchUpdate'], {
  validRateLimitInput, t: (key, params) => ({ key, params }), draftFor: () => draft, savingIds: new Set(),
  ElMessage: { error: message => errors.push(message), warning() {}, success() {} },
  request: {
    patch: async (path, body) => { calls.push({ path, body }); return { code: 200, data: body } },
    post: async (path, body) => { calls.push({ path, body }); return { code: 200 } }
  },
  batchForm, selectedUsers: ref([{ id: 6 }]), batchSubmitting: ref(false), batchDialogVisible: ref(true),
  ElMessageBox: { confirm: async () => {} }, fetchUsers: async () => {}
})
// 通过 rate.saveRow 完成 check-qa-role-regressions 此阶段的边界操作
await rate.saveRow({ id: 6 })
// 核对 calls、length 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(calls.length, 0)
// 核对 draft、requests_per_minute 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(draft.requests_per_minute, '-1')
// 同步 draft.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
draft.requests_per_minute = ''
// 通过 rate.saveRow 完成 check-qa-role-regressions 此阶段的边界操作
await rate.saveRow({ id: 6 })
// 核对 calls、length 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(calls.length, 0)
// 同步 draft.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
draft.requests_per_minute = '0'
// 同步 draft.max_concurrency 的阶段状态，使后续读取反映本次处理结果
draft.max_concurrency = '7'
// 通过 rate.saveRow 完成 check-qa-role-regressions 此阶段的边界操作
await rate.saveRow({ id: 6 })
// 核对 calls、pop、body 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.deepEqual(calls.pop().body, { requests_per_minute: 0, max_concurrency: 7 })
// 通过 rate.submitBatchUpdate 完成 check-qa-role-regressions 此阶段的边界操作
await rate.submitBatchUpdate()
// 核对 calls、length 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(calls.length, 0)
// 同步 batchForm.requests_per_minute 的阶段状态，使后续读取反映本次处理结果
batchForm.requests_per_minute = '8'
// 通过 rate.submitBatchUpdate 完成 check-qa-role-regressions 此阶段的边界操作
await rate.submitBatchUpdate()
// 核对 calls、pop、body 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.deepEqual(calls.pop().body, { user_ids: [6], requests_per_minute: 8 })
// 核对 errors、length 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(errors.length, 3)

// 中文标签按真实资源区分用途，保留机器编码，不展示通用英文 docstring。
const permission = { kind: 'function', key: 'function.claim_access_key_issuance', method: 'POST', path: '/api/v1/access-key-issuances/{issuance_id}/claim', label: 'Handle an API request.' }
// 经 permissionDisplay 准备 display，供后续回归核对使用
const display = permissionDisplay(permission, 'Governance', 'zh-CN')
// 核对 display、label 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(display.label, '领取 · 密钥授权')
// 核对 display、key 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(display.key, permission.key)
// 核对 display、description 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.match(display.description, /后端权限限制/)
// 核对 permissionDisplay、permission 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(permissionDisplay(permission, 'Governance', 'en'), permission)
// 经 permissionDisplay 准备 first，供后续回归核对使用
const first = permissionDisplay({ ...permission, path: '/api/v1/projects/{project_id}/close' }, '', 'zh-CN')
// 核对 first、label 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(first.label, '关闭 · 项目')
// 核对 first、label 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.notEqual(first.label, display.label)
// 核对 permissionGroupLabel 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(permissionGroupLabel('功能操作 · Accounting Supply', 'zh-CN'), '功能操作 · 供给与账号池')
// 核对 permissionGroupLabel 满足 check-qa-role-regressions 的回归契约，失败即停止验收
assert.equal(permissionGroupLabel('Function · Accounting Supply', 'en'), 'Function · Accounting Supply')

// 品牌面包屑与标签共用已有翻译，所有变更组件仍可完成模板编译。
assert.match(read('views/governance/OrganizationManagement.vue'), /tab === 'branding' \? t\('brand.title'\)/)
// 逐项处理 ，限定本轮处理的输入范围
for (const filename of ['views/platform/UserRateLimitManagement.vue', 'views/platform/RoleDialog.vue', 'views/analytics/SlaOperations.vue', 'views/governance/OrganizationManagement.vue', 'views/governance/QuotaGovernance.vue']) {
  // 通过 validateComponent 完成 check-qa-role-regressions 此阶段的边界操作
  validateComponent(read(filename), filename)
}
// 通过 console.log 输出此处的诊断或检查结果
console.log('QA role regressions passed: organization name lookups, reconciliation/SLA boundaries, employee subjects, single/batch input, localized permission identity and templates.')

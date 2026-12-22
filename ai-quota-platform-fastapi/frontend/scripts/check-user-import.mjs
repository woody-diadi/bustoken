/** 执行实际导入对话框 setup，覆盖文件、许可、失败与成功的交互边界。 */
import assert from 'node:assert/strict'
// 复用 node:buffer 的正式接口，避免在本模块复制其实现
import { File } from 'node:buffer'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 vue 的正式接口，避免在本模块复制其实现
import * as vue from 'vue'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// 编译真实模板与脚本，新增选择器和父页面也必须可被 Vue 编译。
for (const name of ['views/platform/UserImportDialog', 'components/BusinessTimezoneSelect', 'views/platform/UserManagement', 'views/governance/OrganizationManagement', 'views/catalog/QuotaEqCatalogManagement', 'components/catalog/PaygBillingWorkspace']) {
  // 保存 filename 的阶段状态，供 check-user-import 后续判断与输出使用
  const filename = `src/${name}.vue`
  // 经 parse 准备 { descriptor, errors }，供后续回归核对使用
  const { descriptor, errors } = parse(readFileSync(filename, 'utf8'), { filename })
  // 核对 errors 满足 check-user-import 的回归契约，失败即停止验收
  assert.deepEqual(errors, [])
  // 通过 compileScript 完成 check-user-import 此阶段的边界操作
  compileScript(descriptor, { id: name })
  // 核对 compileTemplate、source、descriptor、template、content 满足 check-user-import 的回归契约，失败即停止验收
  assert.deepEqual(compileTemplate({ source: descriptor.template.content, filename, id: name }).errors, [])
}

// 固定 messages 的成员与顺序，使后续处理有明确输入范围；固定 emitted 的成员与顺序，使后续处理有明确输入范围；固定 saved 的成员与顺序，使后续处理有明确输入范围；固定 uploaded 的成员与顺序，使后续处…
const messages = [], emitted = [], saved = [], uploaded = []
// 经 vue.reactive 准备 auth，供后续回归核对使用
const auth = vue.reactive({ isAdmin: true, enterpriseId: 1, enterpriseName: 'Default' })
// 保存 admission 的阶段状态，供 check-user-import 后续判断与输出使用；为 send 固定可复用的处理边界，调用时再执行函数体
let admission = true, send = async () => ({ data: { success_count: 2 } })
// 同步 globalThis.userImportTest 的阶段状态，使后续读取反映本次处理结果
globalThis.userImportTest = {
  vue, auth,
  i18n: { t: key => key },
  messages, emitted, saved,
  gate: { allowed: () => admission, notice: () => '', reason: () => 'license-denied', ensure: async () => admission },
  api: { template: async () => new Blob(['xlsx']), upload: async body => { uploaded.push(body); return send(body) } }
}

// 仅替换外部依赖，表单行为仍来自生产 SFC 编译后的函数体。
let source = compileScript(parse(readFileSync('src/views/platform/UserImportDialog.vue', 'utf8')).descriptor, { id: 'user-import-behavior' }).content
// 固定 replacements 的成员与顺序，使后续处理有明确输入范围
const replacements = [
  ["import { ref } from 'vue'", 'const { ref } = globalThis.userImportTest.vue'],
  ["import { ElMessage } from 'element-plus'", 'const ElMessage = { success: value => globalThis.userImportTest.messages.push(value), warning: value => globalThis.userImportTest.messages.push(value) }'],
  ["import { useAuthStore } from '../../stores/auth'", 'const useAuthStore = () => globalThis.userImportTest.auth'],
  ["import { useI18n } from '../../composables/useI18n'", 'const useI18n = () => globalThis.userImportTest.i18n'],
  ["import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'", 'const useLicensingCapabilities = () => globalThis.userImportTest.gate'],
  ["import { enterpriseLookup } from '../../api/lookups'", 'const enterpriseLookup = async () => ({ items: [], total: 0 })'],
  ["import { userImportApi } from '../../api/userImport'", 'const userImportApi = globalThis.userImportTest.api'],
  ["import { saveBlob } from '../../utils/download'", 'const saveBlob = (...args) => globalThis.userImportTest.saved.push(args)'],
  ["import { errorMessage } from '../../utils/errors'", 'const errorMessage = error => error.response?.data?.message || error.message'],
  ["import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'", 'const LazyRemoteSelect = {}'],
  ["import LicensingNotice from '../../components/LicensingNotice.vue'", 'const LicensingNotice = {}']
]
// 逐项处理 replacements，限定本轮处理的输入范围
for (const [anchor, replacement] of replacements) {
  // 核对 source、includes、anchor 满足 check-user-import 的回归契约，失败即停止验收
  assert.ok(source.includes(anchor), anchor)
  // 同步 source 的阶段状态，使后续读取反映本次处理结果
  source = source.replace(anchor, replacement)
}
// 经 import 准备 component，供后续回归核对使用
const component = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
// 定义函数 setup，接收 无显式参数
function setup() {
  // 经 component.default.setup 准备 state，供后续回归核对使用
  const state = component.default.setup({ modelValue: true, initialEnterpriseId: null }, { expose() {}, emit: (...event) => emitted.push(event) })
  // 同步 state.uploader.value 的阶段状态，使后续读取反映本次处理结果
  state.uploader.value = { clearFiles: () => { state.files.value = [] } }
  // 将 state 交还调用方，结束本次处理路径
  return state
}
// 经 setup 准备 form，供后续回归核对使用
const form = setup()
// 经 File 准备 file，供后续回归核对使用
const file = new File(['test-workbook'], 'users.xlsx')
// 同步 form.files.value 的阶段状态，使后续读取反映本次处理结果
form.files.value = [{ raw: file, name: file.name, size: file.size }]
// 通过 form.submit 完成 check-user-import 此阶段的边界操作
await form.submit()
// 核对 uploaded、length 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(uploaded.length, 0, 'Admin must choose a business enterprise')
// 同步 form.enterpriseId.value 的阶段状态，使后续读取反映本次处理结果
form.enterpriseId.value = 2
// 同步 admission 的阶段状态，使后续读取反映本次处理结果
admission = false
// 通过 form.submit 完成 check-user-import 此阶段的边界操作
await form.submit()
// 核对 uploaded、length 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(uploaded.length, 0, 'A failed authorization refresh cannot submit')
// 核对 form、message、value 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(form.message.value, 'license-denied')

// 行级失败留在窗口，不发布成功事件；修正后的成功只发送一次文件。
admission = true
// 同步 send 的阶段状态，使后续读取反映本次处理结果
send = async () => { throw { response: { data: { message: 'batch-rejected', data: { errors: [{ row: 3, field: 'username', message: 'duplicate' }] } } } } }
// 通过 form.submit 完成 check-user-import 此阶段的边界操作
await form.submit()
// 核对 form、errors、value、row 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(form.errors.value[0].row, 3)
// 核对 emitted、length 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(emitted.length, 0)
// 核对 form、pending、value 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(form.pending.value, false)
// 同步 send 的阶段状态，使后续读取反映本次处理结果
send = async () => ({ data: { success_count: 2 } })
// 通过 form.submit 完成 check-user-import 此阶段的边界操作
await form.submit()
// 核对 uploaded、at、get 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(uploaded.at(-1).get('enterprise_id'), '2')
// 核对 uploaded、at、get、name 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(uploaded.at(-1).get('file').name, 'users.xlsx')
// 核对 emitted 满足 check-user-import 的回归契约，失败即停止验收
assert.deepEqual(emitted, [['imported'], ['update:modelValue', false]])
// 核对 form、files、value、length 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(form.files.value.length, 0)
// 通过 form.downloadTemplate 完成 check-user-import 此阶段的边界操作
await form.downloadTemplate()
// 核对 saved 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(saved[0][1], 'users-import-template.xlsx')

// 超限文件不能继续提交，网络未收到结果时也不能宣称服务器已回滚。
form.files.value = [{ raw: file }]
// 通过 form.chooseFile 完成 check-user-import 此阶段的边界操作
form.chooseFile({ name: 'large.xlsx', size: 2 * 1024 * 1024 + 1 })
// 核对 form、files、value、length 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(form.files.value.length, 0)
// 同步 form.files.value 的阶段状态，使后续读取反映本次处理结果
form.files.value = [{ raw: file }]
// 同步 send 的阶段状态，使后续读取反映本次处理结果
send = async () => { throw new Error('network timeout') }
// 通过 form.submit 完成 check-user-import 此阶段的边界操作
await form.submit()
// 核对 form、message、value 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(form.message.value, 'users.import.unknownResult')

// 非管理员请求不携带可选择的企业字段。
auth.isAdmin = false
// 同步 auth.enterpriseId 的阶段状态，使后续读取反映本次处理结果
auth.enterpriseId = 7
// 经 setup 准备 scoped，供后续回归核对使用
const scoped = setup()
// 同步 scoped.files.value 的阶段状态，使后续读取反映本次处理结果
scoped.files.value = [{ raw: file }]
// 同步 send 的阶段状态，使后续读取反映本次处理结果
send = async () => ({ data: { success_count: 1 } })
// 通过 scoped.submit 完成 check-user-import 此阶段的边界操作
await scoped.submit()
// 核对 uploaded、at、has 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(uploaded.at(-1).has('enterprise_id'), false)

// 提交中的二次点击不得生成第二个批次。
let finish
// 同步 send 的阶段状态，使后续读取反映本次处理结果
send = () => new Promise(resolve => { finish = resolve })
// 同步 scoped.files.value 的阶段状态，使后续读取反映本次处理结果
scoped.files.value = [{ raw: file }]
// 保存 before 的阶段状态，供 check-user-import 后续判断与输出使用
const before = uploaded.length
// 经 scoped.submit 准备 first，供后续回归核对使用
const first = scoped.submit()
// 通过 vue.nextTick 完成 check-user-import 此阶段的边界操作
await vue.nextTick()
// 通过 scoped.submit 完成 check-user-import 此阶段的边界操作
await scoped.submit()
// 核对 uploaded、length 满足 check-user-import 的回归契约，失败即停止验收
assert.equal(uploaded.length, before + 1)
// 通过 finish 完成 check-user-import 此阶段的边界操作
finish({ data: { success_count: 1 } })
// 在 check-user-import 此阶段完成表达式求值，保留其声明的副作用
await first
// 在 check-user-import 此阶段完成表达式求值，保留其声明的副作用
delete globalThis.userImportTest
// 通过 console.log 输出此处的诊断或检查结果
console.log('User import SFC and submission checks passed')

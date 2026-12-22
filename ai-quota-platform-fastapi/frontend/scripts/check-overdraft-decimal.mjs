/** Compile the real settings page and exercise disabling/re-saving API decimal amounts. */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 ./helpers/vue.mjs 的正式接口，避免在本模块复制其实现
import { compileSetup } from './helpers/vue.mjs'

// 为 read 固定可复用的处理边界，调用时再执行函数体
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// The backend serialization regression verifies these same expected API strings.
const cases = JSON.parse(read('../../test/fixtures/overdraft_decimal_cases.json'))
// 保存 filename 的阶段状态，供 check-overdraft-decimal 后续判断与输出使用
const filename = 'src/views/platform/EnterpriseSettings.vue'
// 逐项处理 cases，限定本轮处理的输入范围
for (const { formatted } of cases) {
  // 固定 policy 的成员与顺序，使后续处理有明确输入范围
  let policy = { enterprise_id: 1, version: 1, settings: {
    enabled: true, ratio: '0.1', max_quota_eq: formatted, warning_ratio: '0.8'
  } }
  // 固定 writes 的成员与顺序，使后续处理有明确输入范围
  const writes = []
  // 经 compileSetup 准备 component，供后续回归核对使用
  const component = compileSetup(read('../' + filename), filename, {
    // 定义方法 onBeforeUnmount，由调用方按声明参数触发
    onBeforeUnmount() {}, watch() {}, useRoute: () => ({ query: {} }),
    ElMessage: { success() {} }, PageContainer: {}, LazyRemoteSelect: {}, enterpriseLookup() {},
    useAuthStore: () => ({ isAdmin: false, enterpriseId: 1 }),
    useI18n: () => ({ t: key => key }),
    useEnterpriseScope: () => ({ enterpriseId: { value: 1 }, enterpriseQuery: { value: {} } }),
    errorMessage: error => error.message,
    overdraft: {
      get: async () => structuredClone(policy),
      accounts: async () => ({ items: [], next_after_id: null }),
      save: async (body, params) => {
        // 核对 params 满足 check-overdraft-decimal 的回归契约，失败即停止验收
        assert.deepEqual(params, {})
        // 核对 body、expected_version 满足 check-overdraft-decimal 的回归契约，失败即停止验收
        assert.equal(body.expected_version, policy.version)
        // 经 writes.push 累积本轮成员，让后续处理使用完整列表
        writes.push(structuredClone(body))
        // 同步 policy 的阶段状态，使后续读取反映本次处理结果
        policy = { ...policy, version: policy.version + 1, settings: structuredClone(body.settings) }
        // 将 structuredClone、policy 交还调用方，结束本次处理路径
        return structuredClone(policy)
      }
    }
  })
  // 经 component.setup 准备 state，供后续回归核对使用
  const state = component.setup({}, { expose() {} })
  // 通过 state.load 完成 check-overdraft-decimal 此阶段的边界操作
  await state.load()
  // 核对 state、form、value、max_quota_eq 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(state.form.value.max_quota_eq, formatted)
  // 同步 state.form.value.enabled 的阶段状态，使后续读取反映本次处理结果
  state.form.value.enabled = false
  // 通过 state.save 完成 check-overdraft-decimal 此阶段的边界操作
  await state.save()
  // 核对 writes、length 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(writes.length, 1, 'Disabling must submit without retyping a valid amount')
  // 核对 writes、settings、enabled 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(writes[0].settings.enabled, false)
  // 核对 writes、settings、max_quota_eq 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(writes[0].settings.max_quota_eq, formatted, 'All eight decimal places remain exact')
  // 核对 state、error、value 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(state.error.value, '')
  // 通过 state.load 完成 check-overdraft-decimal 此阶段的边界操作
  await state.load()
  // 核对 state、form、value、enabled 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(state.form.value.enabled, false)
  // 通过 state.save 完成 check-overdraft-decimal 此阶段的边界操作
  await state.save()
  // 核对 writes、length 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(writes.length, 2, 'Reloading must leave the form saveable')
  // 核对 writes、settings、max_quota_eq 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(writes[1].settings.max_quota_eq, formatted)
  // 核对 state、error、value 满足 check-overdraft-decimal 的回归契约，失败即停止验收
  assert.equal(state.error.value, '')
}
// 通过 console.log 输出此处的诊断或检查结果
console.log(`Overdraft decimal form: ${cases.length} API formats preserve exact amounts when disabling, saving and reloading.`)

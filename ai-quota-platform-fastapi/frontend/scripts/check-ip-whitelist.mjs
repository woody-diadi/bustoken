/** 执行真实页面提交逻辑与请求拦截器，按前后端共用用例验证格式校验及错误提示。 */
import assert from 'node:assert/strict'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { readFileSync } from 'node:fs'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'
// 复用 axios 的正式接口，避免在本模块复制其实现
import axios from 'axios'
// Inject the same Blob decoder and cancellation predicate used by the browser interceptor.
import { decodeDownloadError } from '../src/utils/downloadError.js'
// 复用 @vue/compiler-sfc 的正式接口，避免在本模块复制其实现
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, ref } from 'vue'

// 初始化或更新当前状态，供后续渲染和交互使用。
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
// 初始化或更新当前状态，供后续渲染和交互使用。
const cases = JSON.parse(read('../../test/fixtures/ip_whitelist_cases.json'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const filename = fileURLToPath(new URL('../src/views/platform/IpWhitelist.vue', import.meta.url))
// 初始化或更新当前状态，供后续渲染和交互使用。
const parsed = parse(read('../src/views/platform/IpWhitelist.vue'), { filename })
// 核对 parsed、errors 满足 check-ip-whitelist 的回归契约，失败即停止验收
assert.deepEqual(parsed.errors, [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const compiled = compileScript(parsed.descriptor, { id: 'ip-whitelist' })
// 核对 compileTemplate、source、parsed、descriptor、template 满足 check-ip-whitelist 的回归契约，失败即停止验收
assert.deepEqual(compileTemplate({
  source: parsed.descriptor.template.content, filename, id: 'ip-whitelist',
  compilerOptions: { bindingMetadata: compiled.bindings },
}).errors, [])
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageCode = compiled.content.replace(/^import .+$/gm, '').replace('export default', 'return')
// 初始化或更新当前状态，供后续渲染和交互使用。
const requestCode = read('../src/utils/request.js').replace(/^import .+$/gm, '')
  .replace('export default request', 'return request')

/** 读取实际 locale 字符串，让页面及网络错误提示按语言验证。 */
function translations(locale) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const messages = {}
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const name of ['common', 'ip_whitelist', 'ip_whitelist_more']) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const content = JSON.parse(read(`../src/locales/${locale}/${name}.json`))
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const [key, value] of Object.entries(content)) messages[key] = { ...messages[key], ...value }
  }
  // 结束当前分支并向调用方传递结果或错误。
  return key => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const value = key.split('.').reduce((result, part) => result?.[part], messages)
    // 核对 value 满足 check-ip-whitelist 的回归契约，失败即停止验收
    assert.equal(typeof value, 'string', `Missing translation: ${locale}/${key}`)
    // 结束当前分支并向调用方传递结果或错误。
    return value
  }
}

/** 模拟网络传输；Vue setup、Axios 请求处理和错误拦截仍使用生产代码。 */
function harness(sample, locale, editing, failure = null) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const errors = [], successes = [], writes = [], reads = []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const t = translations(locale)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const ElMessage = { error: message => errors.push(message), success: message => successes.push(message) }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const backendErrors = JSON.parse(read(`../../app/i18n/locales/${locale}/errors.json`))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const rule = { id: 7, name: 'Rule', enterprise_id: 1, whitelist_type: 'proxy_api', is_active: true,
    allowed_ips: ['198.51.100.42'] }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const adapter = async config => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const response = { status: 200, statusText: 'OK', headers: {}, config }
    // 根据当前状态选择对应的界面或交互分支。
    if (config.method === 'get') {
      // 经 reads.push 累积本轮成员，让后续处理使用完整列表
      reads.push(config.url)
      // 结束当前分支并向调用方传递结果或错误。
      return { ...response, data: { code: 200, data: { items: [rule], total: 1 } } }
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const payload = JSON.parse(config.data)
    // 经 writes.push 累积本轮成员，让后续处理使用完整列表
    writes.push({ method: config.method, url: config.url, payload })
    // 核对 config、headers 满足 check-ip-whitelist 的回归契约，失败即停止验收
    assert.equal(config.headers['Accept-Language'], locale)
    // 根据当前状态选择对应的界面或交互分支。
    if (failure === 'network') throw new axios.AxiosError('offline', 'ERR_NETWORK', config)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const code = sample.error_code
    // 根据当前状态选择对应的界面或交互分支。
    if (code || failure) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const message = code ? backendErrors[code].replace('{index}', sample.error_index)
        .replace('{ip}', sample.submitted[sample.error_index - 1]) : ''
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const data = { code: failure === 'server' ? 500 : 400, message, data: { error_code: code } }
      // 根据当前状态选择对应的界面或交互分支。
      if (failure === 'business') return { ...response, data }
      // 结束当前分支并向调用方传递结果或错误。
      throw new axios.AxiosError('Request failed', 'ERR_BAD_REQUEST', config, null,
        { ...response, status: data.code, data })
    }
    // 通过 Object.assign 完成 check-ip-whitelist 此阶段的边界操作
    Object.assign(rule, payload, { allowed_ips: sample.expected_ips })
    // 结束当前分支并向调用方传递结果或错误。
    return { ...response, data: { code: 200, data: rule } }
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const request = new Function('axios', 'ElMessage', 'router', 'i18n', 'sessionMatchesAccessToken', 'localStorage', 'decodeDownloadError', requestCode)(
    { create: options => axios.create({ ...options, adapter }), isCancel: axios.isCancel }, ElMessage,
    { currentRoute: { value: { path: '/ip-whitelist' } }, push() {} }, { global: { t } }, () => true,
    { getItem: key => key === 'language' ? locale : null, removeItem() {} }, decodeDownloadError,
  )
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const dependencies = Object.fromEntries(Object.keys(compiled.imports).map(name => [name, {}]))
  // 通过 Object.assign 完成 check-ip-whitelist 此阶段的边界操作
  Object.assign(dependencies, { ref, computed, onMounted() {}, request, ElMessage,
    useAuthStore: () => ({ isEnterpriseOwner: false }), useI18n: () => ({ t }),
    enterpriseDisplayName: () => 'Enterprise', createEnterSubmitHandler: handler => handler })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const Component = new Function(...Object.keys(dependencies), 'console', pageCode)(
    ...Object.values(dependencies), { error() {} },
  )
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const page = Component.setup({}, { expose() {} })
  // 同步 page.isEdit.value 的阶段状态，使后续读取反映本次处理结果
  page.isEdit.value = editing
  // 同步 page.dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  page.dialogVisible.value = true
  // 同步 page.formRef.value 的阶段状态，使后续读取反映本次处理结果
  page.formRef.value = { validate: async () => {} }
  // 同步 page.form.value 的阶段状态，使后续读取反映本次处理结果
  page.form.value = { ...rule, allowed_ips_str: sample.input, description: '' }
  // 结束当前分支并向调用方传递结果或错误。
  return { page, errors, successes, writes, reads, rule, t, backendErrors }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
let checked = 0
// 遍历当前集合，逐项更新页面状态或输出。
for (const locale of ['zh-CN', 'en']) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const editing of [false, true]) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const sample of cases) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const state = harness(sample, locale, editing)
      // 通过 state.page.submit 完成 check-ip-whitelist 此阶段的边界操作
      await state.page.submit()
      // 核对 state、writes、length 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.writes.length, 1, `${sample.id} must reach backend validation`)
      // 核对 state、writes、method 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.writes[0].method, editing ? 'put' : 'post')
      // 核对 state、writes、url 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.writes[0].url, editing ? '/ip-whitelist/7' : '/ip-whitelist')
      // 核对 state、writes、payload、allowed_ips 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.deepEqual(state.writes[0].payload.allowed_ips, sample.submitted)
      // 核对 state、page、submitting、value 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.page.submitting.value, false)
      // 根据当前状态选择对应的界面或交互分支。
      if (sample.error_code) {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const expected = state.backendErrors[sample.error_code].replace('{index}', sample.error_index)
          .replace('{ip}', sample.submitted[sample.error_index - 1])
        // 核对 state、errors 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.errors, [expected], `${sample.id}: show the precise error once`)
        // 核对 state、successes 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.successes, [])
        // 核对 state、reads 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.reads, [])
        // 核对 state、page、dialogVisible、value 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.page.dialogVisible.value, true)
        // 核对 state、page、form、value、allowed_ips_str 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.page.form.value.allowed_ips_str, sample.input)
        // 核对 state、rule、allowed_ips 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.rule.allowed_ips, ['198.51.100.42'])
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else {
        // 核对 state、errors 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.errors, [])
        // 核对 state、successes、length 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.successes.length, 1)
        // 核对 state、page、dialogVisible、value 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.page.dialogVisible.value, false)
        // 核对 state、page、form、value、allowed_ips_str 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.page.form.value.allowed_ips_str, sample.expected_ips.join(','))
        // 核对 state、reads 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.reads, ['/ip-whitelist'])
        // 核对 state、page、items、value、allowed_ips 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.deepEqual(state.page.items.value[0].allowed_ips, sample.expected_ips)
        // 通过 state.page.showEditDialog 完成 check-ip-whitelist 此阶段的边界操作
        state.page.showEditDialog(state.page.items.value[0])
        // 核对 state、page、form、value、allowed_ips_str 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.page.form.value.allowed_ips_str, sample.expected_ips.join(','))
      }
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    }
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const input of ['', '  \t ', ', ,']) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const state = harness({ input }, locale, editing)
      // 通过 state.page.submit 完成 check-ip-whitelist 此阶段的边界操作
      await state.page.submit()
      // 核对 state、writes 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.deepEqual(state.writes, [])
      // 核对 state、errors 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.deepEqual(state.errors, [state.t('ipWhitelist.ipsRequired')])
      // 核对 state、page、dialogVisible、value 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.page.dialogVisible.value, true)
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    }
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const failure of ['network', 'server', 'business']) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const sample = failure === 'business' ? cases.find(item => item.error_code) : cases[0]
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const state = harness(sample, locale, editing, failure)
      // 通过 state.page.submit 完成 check-ip-whitelist 此阶段的边界操作
      await state.page.submit()
      // 核对 state、errors、length 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.errors.length, 1, `${failure}: the request interceptor must be the only message owner`)
      // 核对 state、page、form、value、allowed_ips_str 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.page.form.value.allowed_ips_str, sample.input)
      // 核对 state、page、dialogVisible、value 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.page.dialogVisible.value, true)
      // 核对 state、page、submitting、value 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.equal(state.page.submitting.value, false)
      // 核对 state、successes 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.deepEqual(state.successes, [])
      // 核对 state、reads 满足 check-ip-whitelist 的回归契约，失败即停止验收
      assert.deepEqual(state.reads, [])
      // 根据当前状态选择对应的界面或交互分支。
      if (failure !== 'business') {
        // 核对 state、errors 满足 check-ip-whitelist 的回归契约，失败即停止验收
        assert.equal(state.errors[0], state.t(failure === 'network' ? 'common.networkError' : 'common.requestFailed'))
      }
      // 推进 checked 的累计状态，将本轮处理计入后续判断
      checked++
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const invalidForm = harness(cases[0], locale, editing)
    // 同步 invalidForm.page.formRef.value.validate 的阶段状态，使后续读取反映本次处理结果
    invalidForm.page.formRef.value.validate = async () => { throw new Error('required field') }
    // 通过 invalidForm.page.submit 完成 check-ip-whitelist 此阶段的边界操作
    await invalidForm.page.submit()
    // 核对 invalidForm、writes 满足 check-ip-whitelist 的回归契约，失败即停止验收
    assert.deepEqual(invalidForm.writes, [])
    // 核对 invalidForm、errors 满足 check-ip-whitelist 的回归契约，失败即停止验收
    assert.deepEqual(invalidForm.errors, [])
    // 推进 checked 的累计状态，将本轮处理计入后续判断
    checked++
  }
}
// 通过 console.log 输出此处的诊断或检查结果
console.log(`${checked} IP whitelist submission scenarios passed: shared format cases, bilingual single errors and canonical reloads.`)

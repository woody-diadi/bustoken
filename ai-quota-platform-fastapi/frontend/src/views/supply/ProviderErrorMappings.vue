<template>
  <!-- 企业主供应商配置，规则顺序和线上执行顺序一致。 -->
  <section class="error-mappings">
    <!-- 用 header 组织此区域的内容层级与展示边界 --><header class="error-mappings__header">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div><!-- 用 h1 组织此区域的内容层级与展示边界 --><h1>{{ t('errorMapping.title') }}</h1><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('errorMapping.description') }}</p></div>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!providers.length" @click="openEditor()">{{ t('errorMapping.create') }}</el-button>
    </header>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('errorMapping.orderHint')" type="info" :closable="false" show-icon />
    <!-- 切换供应商重置分页，迟到的列表请求不能覆盖新筛选结果。 -->
    <el-select v-model="providerFilter" class="error-mappings__filter" clearable filterable :placeholder="t('errorMapping.allProviders')" @change="changeFilter">
      <!-- 向所属选择控件声明一个可选值及其展示内容；按 provider in providers 重复渲染 --><el-option v-for="provider in providers" :key="provider.id" :label="provider.name" :value="provider.id" />
    </el-select>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 loadError 时显示 --><el-alert v-if="loadError" :title="loadError" type="error" :closable="false" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="loading" :data="rows" :empty-text="t('errorMapping.empty')">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('errorMapping.name')" min-width="140" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('errorMapping.provider')" min-width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row.provider_id) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('errorMapping.matchType')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('errorMapping.' + row.match_type) }}</template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="pattern" :label="t('errorMapping.pattern')" min-width="190" show-overflow-tooltip />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="replacement" :label="t('errorMapping.replacement')" min-width="190" show-overflow-tooltip />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="priority" :label="t('errorMapping.priority')" width="95" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('errorMapping.enabled')" width="95"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="row.enabled ? 'success' : 'info'">{{ t(row.enabled ? 'errorMapping.on' : 'errorMapping.off') }}</el-tag></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('errorMapping.actions')" width="145" fixed="right">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" @click="openEditor(row)">{{ t('errorMapping.edit') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="danger" :disabled="saving" @click="removeRule(row)">{{ t('errorMapping.delete') }}</el-button>
        </template>
      </el-table-column>
    </el-table>
    <!-- 把页码与页大小变更交给列表查询边界处理；绑定 page；处理 current-change 事件 --><el-pagination v-model:current-page="page" :page-size="20" :total="total" layout="total, prev, pager, next" @current-change="loadRules" />
    <!-- 编辑草稿与测试样例分离，预览不会保存配置。 -->
    <el-dialog v-model="editorOpen" :title="t(editingId ? 'errorMapping.edit' : 'errorMapping.create')" width="min(720px, 94vw)" :close-on-click-modal="!saving">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form ref="formRef" :model="form" :rules="validation" label-position="top" :disabled="saving">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.name')" prop="name"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.name --><el-input v-model="form.name" maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.provider')" prop="provider_id">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.provider_id --><el-select v-model="form.provider_id" filterable :disabled="Boolean(editingId)">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 provider in providers 重复渲染 --><el-option v-for="provider in providers" :key="provider.id" :label="provider.name" :value="provider.id" />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.matchType')">
          <!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 form.match_type --><el-radio-group v-model="form.match_type"><!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="exact">{{ t('errorMapping.exact') }}</el-radio><!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="regex">{{ t('errorMapping.regex') }}</el-radio></el-radio-group>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.pattern')" prop="pattern">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.pattern --><el-input v-model="form.pattern" type="textarea" :rows="3" maxlength="1024" show-word-limit />
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="error-mappings__hint">{{ t(form.match_type === 'regex' ? 'errorMapping.regexHint' : 'errorMapping.exactHint') }}</p>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.replacement')" prop="replacement">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.replacement --><el-input v-model="form.replacement" type="textarea" :rows="3" maxlength="8192" show-word-limit />
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="error-mappings__hint">{{ t('errorMapping.replacementHint') }}</p>
        </el-form-item>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="error-mappings__options">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.priority')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 form.priority --><el-input-number v-model="form.priority" :min="0" :max="1000" :precision="0" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('errorMapping.enabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 form.enabled --><el-switch v-model="form.enabled" /></el-form-item>
        </div>
      </el-form>
      <!-- 用 el-divider 组织此区域的内容层级与展示边界 --><el-divider>{{ t('errorMapping.previewTitle') }}</el-divider>
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 sampleMessage --><el-input v-model="sampleMessage" type="textarea" :rows="3" maxlength="65536" :placeholder="t('errorMapping.sample')" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button class="error-mappings__preview" :loading="previewing" @click="previewRule">{{ t('errorMapping.preview') }}</el-button>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 previewResult 时显示 --><el-alert v-if="previewResult" :title="t(previewResult.matched ? 'errorMapping.matched' : 'errorMapping.unmatched')" :type="previewResult.matched ? 'success' : 'info'" :closable="false" />
      <!-- 用 pre 组织此区域的内容层级与展示边界；在 previewResult 时显示 --><pre v-if="previewResult" class="error-mappings__result">{{ previewResult.message }}</pre>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="saving" @click="editorOpen = false">{{ t('errorMapping.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="saveRule">{{ t('errorMapping.save') }}</el-button></template>
    </el-dialog>
  </section>
</template>

<script setup>
// 配置页使用共享 API 客户端与语言包，不在浏览器自行实现另一套正则引擎。
import { onMounted, reactive, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/errorMappings 的正式接口，避免在本模块复制其实现
import { errorMappings } from '../../api/errorMappings'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'

// 列表、编辑和测试拥有独立状态，避免测试响应覆盖已修改的草稿。
const { t } = useI18n()
// 将 providers 纳入响应式状态，使界面跟随其变化更新
const providers = ref([])
// 将 rows 纳入响应式状态，使界面跟随其变化更新
const rows = ref([])
// 将 page 纳入响应式状态，使界面跟随其变化更新
const page = ref(1)
// 将 total 纳入响应式状态，使界面跟随其变化更新
const total = ref(0)
// 将 providerFilter 纳入响应式状态，使界面跟随其变化更新
const providerFilter = ref()
// 将 loading 纳入响应式状态，使界面跟随其变化更新
const loading = ref(false)
// 将 loadError 纳入响应式状态，使界面跟随其变化更新
const loadError = ref('')
// 将 saving 纳入响应式状态，使界面跟随其变化更新
const saving = ref(false)
// 将 editorOpen 纳入响应式状态，使界面跟随其变化更新
const editorOpen = ref(false)
// 将 editingId 纳入响应式状态，使界面跟随其变化更新
const editingId = ref(null)
// 将 formRef 纳入响应式状态，使界面跟随其变化更新
const formRef = ref()
// 将 previewing 纳入响应式状态，使界面跟随其变化更新
const previewing = ref(false)
// 将 sampleMessage 纳入响应式状态，使界面跟随其变化更新
const sampleMessage = ref('')
// 将 previewResult 纳入响应式状态，使界面跟随其变化更新
const previewResult = ref(null)
// 保存 listSequence 的阶段状态，供 ProviderErrorMappings 后续判断与输出使用
let listSequence = 0
// 保存 previewSequence 的阶段状态，供 ProviderErrorMappings 后续判断与输出使用
let previewSequence = 0
// 为 defaults 固定可复用的处理边界，调用时再执行函数体
const defaults = () => ({ provider_id: undefined, name: '', match_type: 'exact', pattern: '', replacement: '', priority: 0, enabled: true })
// 将 form 纳入响应式状态，使界面跟随其变化更新
const form = reactive(defaults())
// 经 Object.fromEntries 准备 validation，供后续状态判断或输出复用
const validation = Object.fromEntries(['provider_id', 'name', 'pattern', 'replacement'].map(key => [key, [{ required: true, message: t('errorMapping.required'), trigger: 'blur' }]]))

// 每次修改测试依据就让旧预览失效；最终正则合法性仍由后端校验。
watch([() => JSON.stringify(form), sampleMessage], () => { previewSequence++; previewResult.value = null; previewing.value = false })
// 为 providerName 固定可复用的处理边界，调用时再执行函数体
const providerName = id => providers.value.find(provider => provider.id === id)?.name || String(id)
// 为 messageOf 固定可复用的处理边界，调用时再执行函数体
const messageOf = error => error?.response?.data?.message || error?.message || t('errorMapping.failed')

// 定义异步函数 loadRules，接收 无显式参数
async function loadRules() {
  // 筛选变更时只接受最后发起的请求，避免显示其他供应商的规则。
  const sequence = ++listSequence
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
  loadError.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 errorMappings.list 准备 result，供后续状态判断或输出复用
    const result = await errorMappings.list({ provider_id: providerFilter.value || undefined, page: page.value, per_page: 20 })
    // 根据 sequence、listSequence 区分处理路径，只推进当前适用的逻辑
    if (sequence === listSequence) { rows.value = result.items; total.value = result.total }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据 sequence、listSequence 区分处理路径，只推进当前适用的逻辑
    if (sequence === listSequence) { rows.value = []; loadError.value = messageOf(error) }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据 sequence、listSequence 区分处理路径，只推进当前适用的逻辑
    if (sequence === listSequence) loading.value = false
  }
}

// 定义函数 changeFilter，接收 无显式参数
function changeFilter() {
  // 新供应商从第一页开始，防止旧页码使列表看起来为空。
  page.value = 1
  // 通过 loadRules 完成 ProviderErrorMappings 此阶段的边界操作
  loadRules()
}

// 定义函数 openEditor，接收 row
function openEditor(row) {
  // 只复制可编辑契约字段，供应商、企业归属不能混入其他 API 元数据。
  editingId.value = row?.id || null
  // 通过 Object.assign 完成 ProviderErrorMappings 此阶段的边界操作
  Object.assign(form, defaults(), { provider_id: providerFilter.value || providers.value[0]?.id })
  // 根据 row 区分处理路径，只推进当前适用的逻辑
  if (row) for (const key of Object.keys(defaults())) form[key] = row[key]
  // 同步 sampleMessage.value 的阶段状态，使后续读取反映本次处理结果
  sampleMessage.value = ''
  // 同步 previewResult.value 的阶段状态，使后续读取反映本次处理结果
  previewResult.value = null
  // 同步 editorOpen.value 的阶段状态，使后续读取反映本次处理结果
  editorOpen.value = true
  // 通过 formRef.value?.clearValidate 完成 ProviderErrorMappings 此阶段的边界操作
  formRef.value?.clearValidate()
}

// 定义异步函数 saveRule，接收 无显式参数
async function saveRule() {
  // 表单校验通过后保存；服务器错误由共享拦截器展示，草稿留在弹窗。
  if (!await formRef.value.validate().catch(() => false)) return
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 根据 editingId、value 区分处理路径，只推进当前适用的逻辑
    if (editingId.value) await errorMappings.update(editingId.value, { ...form })
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    else await errorMappings.create({ ...form })
    // 同步 editorOpen.value 的阶段状态，使后续读取反映本次处理结果
    editorOpen.value = false
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('errorMapping.saved'))
    // 通过 loadRules 完成 ProviderErrorMappings 此阶段的边界操作
    await loadRules()
  } catch { /* 保留草稿供修正，统一请求层已经展示错误。 */ }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { saving.value = false }
}

// 定义异步函数 previewRule，接收 无显式参数
async function previewRule() {
  // 用真实后端匹配器预览，禁用规则也应明确表现为未命中。
  if (!await formRef.value.validate().catch(() => false)) return
  // 保存 sequence 的阶段状态，供 ProviderErrorMappings 后续判断与输出使用
  const sequence = ++previewSequence
  // 同步 previewing.value 的阶段状态，使后续读取反映本次处理结果
  previewing.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 errorMappings.preview 准备 result，供后续状态判断或输出复用
    const result = await errorMappings.preview({ ...form, message: sampleMessage.value })
    // 根据 sequence、previewSequence 区分处理路径，只推进当前适用的逻辑
    if (sequence === previewSequence) previewResult.value = result
  } catch { /* 预览失败不修改已保存规则。 */ }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { if (sequence === previewSequence) previewing.value = false }
}

// 定义异步函数 removeRule，接收 row
async function removeRule(row) {
  // 删除明确确认规则名，历史响应记录仍保留当时实际发送的内容。
  try { await ElMessageBox.confirm(t('errorMapping.deleteConfirm', { name: row.name }), t('errorMapping.delete'), { type: 'warning' }) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch { return }
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 errorMappings.remove 完成 ProviderErrorMappings 此阶段的边界操作
    await errorMappings.remove(row.id)
    // 根据 rows、value、length、page 区分处理路径，只推进当前适用的逻辑
    if (rows.value.length === 1 && page.value > 1) page.value--
    // 通过 loadRules 完成 ProviderErrorMappings 此阶段的边界操作
    await loadRules()
  } catch { /* 删除失败不从列表伪移除规则。 */ }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  finally { saving.value = false }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => {
  // 供应商选项接口同样只允许企业主，不使用可跨企业的通用供给列表。
  try { providers.value = (await errorMappings.providers()).items; await loadRules() }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (error) { loadError.value = messageOf(error) }
})
</script>

<style scoped>
/* 页面对齐现有管理界面，错误正文始终以转义文本展示。 */
.error-mappings { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; }
/* 将下列呈现约束限定到 .error-mappings__header, .error-mappings__options，避免影响其他区域 */
.error-mappings__header, .error-mappings__options { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 20px; }
/* 将下列呈现约束限定到 .error-mappings__header h1，避免影响其他区域 */
.error-mappings__header h1 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 8px; }
/* 将下列呈现约束限定到 .error-mappings__header p, .error-mappings__hint，避免影响其他区域 */
.error-mappings__header p, .error-mappings__hint { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); }
/* 将下列呈现约束限定到 .error-mappings__filter，避免影响其他区域 */
.error-mappings__filter { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 340px; }
/* 将下列呈现约束限定到 .error-mappings__hint，避免影响其他区域 */
.error-mappings__hint { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 0 0; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
/* 将下列呈现约束限定到 .error-mappings__preview，避免影响其他区域 */
.error-mappings__preview { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 12px 0; }
/* 将下列呈现约束限定到 .error-mappings__result，避免影响其他区域 */
.error-mappings__result { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: pre-wrap; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-height: 240px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow: auto; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--el-fill-color-light); }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 700px) { /* 将下列呈现约束限定到 .error-mappings__header，避免影响其他区域 */ .error-mappings__header { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: flex-start; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-direction: column; } }
</style>

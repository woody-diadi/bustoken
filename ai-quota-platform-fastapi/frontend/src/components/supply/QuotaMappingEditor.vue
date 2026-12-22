<template>
  <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="quota-mapping">
    <!-- Structured rows retain the same targets as the visible JSON definition. -->
    <p class="quota-mapping__help">{{ t('supply.query.mappingHelp') }}</p>
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="rows" row-key="id" size="small">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.target')" min-width="185"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.target；处理 change 事件 --><el-input v-model="row.target" :placeholder="mode === 'prepaid_balance' ? 'balance:USD.remaining_value' : 'five_hour.percent'" @change="publish" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.path')" min-width="200"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.path；处理 change 事件 --><el-input v-model="row.path" placeholder="$.usage.rolling.percent" @change="publish" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.label')" min-width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.label；处理 change 事件 --><el-input v-model="row.label" @change="publish" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.type')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.type；处理 change 事件 --><el-select v-model="row.type" @change="publish"><!-- 向所属选择控件声明一个可选值及其展示内容；按 type in types 重复渲染 --><el-option v-for="type in types" :key="type" :label="t('supply.query.types.' + type)" :value="type" /></el-select></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.query.unit')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.unit；处理 change 事件 --><el-input v-model="row.unit" @change="publish" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="64"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ $index }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" text type="danger" :aria-label="t('common.delete')" @click="remove($index)" /></template></el-table-column>
    </el-table>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button class="quota-mapping__add" :icon="Plus" @click="add">{{ t('supply.query.addField') }}</el-button>
  </div>
</template>

<script setup>
// Local rows preserve incomplete input until each target is valid and unique.
import { ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Delete, Plus } from '@element-plus/icons-vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ modelValue: { type: Object, default: () => ({}) }, mode: String })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['update:modelValue', 'valid'])
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 rows 纳入响应式状态，使界面跟随其变化更新
const rows = ref([])
// 将 error 纳入响应式状态，使界面跟随其变化更新
const error = ref('')
// 固定 types 的成员与顺序，使后续处理有明确输入范围
const types = ['raw', 'number', 'text', 'time', 'boolean']
// 保存 sequence 的阶段状态，供 QuotaMappingEditor 后续判断与输出使用
let sequence = 0
// 保存 published 的阶段状态，供 QuotaMappingEditor 后续判断与输出使用
let published = ''
// JSON tab changes rebuild rows, but a row edit keeps focus and stable IDs.
watch(() => props.modelValue, value => {
  // 根据 JSON、stringify、value、published 区分处理路径，只推进当前适用的逻辑
  if (JSON.stringify(value) === published) return
  // 同步 rows.value 的阶段状态，使后续读取反映本次处理结果
  rows.value = Object.entries(value || {}).map(([target, option]) => ({
    id: ++sequence,
    target,
    path: option?.path ?? '',
    label: option?.label ?? '',
    type: option?.type ?? 'raw',
    unit: option?.unit ?? ''
  }))
  const valid = rows.value.every(row => typeof row.path === 'string' && row.path.trim())
  error.value = valid ? '' : t('supply.query.mappingInvalid')
  emit('valid', valid)
}, { immediate: true, deep: true })
// 定义函数 publish，接收 无显式参数
function publish() {
  // Duplicate targets must be caught before object serialization would overwrite one.
  const targets = rows.value.map(row => row.target.trim())
  // 保存 valid 的阶段状态，供 QuotaMappingEditor 后续判断与输出使用
  const valid = targets.every(Boolean) && new Set(targets).size === targets.length && rows.value.every(row => row.path.trim())
  // 同步 error.value 的阶段状态，使后续读取反映本次处理结果
  error.value = valid ? '' : t('supply.query.mappingInvalid')
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('valid', valid)
  // 根据 valid 区分处理路径，只推进当前适用的逻辑
  if (!valid) return
  // 经 Object.fromEntries 准备 mapping，供后续状态判断或输出复用
  const mapping = Object.fromEntries(rows.value.map(row => [row.target.trim(), { path: row.path.trim(), label: row.label, type: row.type, unit: row.unit }]))
  // 同步 published 的阶段状态，使后续读取反映本次处理结果
  published = JSON.stringify(mapping)
  // 通过已声明的事件通知父组件，由父级协调后续状态变更
  emit('update:modelValue', mapping)
}
// 定义函数 add，接收 无显式参数
function add() {
  // A custom field retains an upstream scalar without assigning arithmetic semantics.
  rows.value.push({ id: ++sequence, target: '', path: '', label: '', type: 'raw', unit: '' })
  // 通过 publish 完成 QuotaMappingEditor 此阶段的边界操作
  publish()
}
// 定义函数 remove，接收 index
function remove(index) { rows.value.splice(index, 1); publish() }
</script>

<style scoped>
/* Dense rows scroll horizontally on a narrow screen without hiding their controls. */
.quota-mapping { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 将下列呈现约束限定到 .quota-mapping__help，避免影响其他区域 */
.quota-mapping__help { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.7; }
/* 将下列呈现约束限定到 .quota-mapping__add，避免影响其他区域 */
.quota-mapping__add { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 12px; }
</style>

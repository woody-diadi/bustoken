<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar"><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('workspace.models') }}</strong><!-- 用 div 组织此区域的内容层级与展示边界 --><div>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled" @click="add">{{ t('workspace.addModel') }}</el-button>
    </div></div></template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('workspace.sharedMappingHelp')" type="info" :closable="false" />
    <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 search --><el-input v-model="search" clearable :placeholder="t('workspace.searchModel')" class="search" />
    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="visible" max-height="480" row-key="model_name">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="50"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 row.selected --><el-checkbox v-model="row.selected" :disabled="disabled" :aria-label="t('workspace.selectModel')" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.remoteModel')" min-width="190"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.model_name --><el-input v-model="row.model_name" :disabled="disabled || state.models.some(item => item.model_name === row.model_name)" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.providerEnabled')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 row.provider_enabled --><el-switch v-model="row.provider_enabled" :disabled="disabled" /></template></el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.accountEnabled')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 row.enabled --><el-switch v-model="row.enabled" :disabled="disabled" /></template></el-table-column>
    </el-table>
  </el-card>
</template>
<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref } from 'vue'

// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ form: { type: Object, required: true }, state: { type: Object, required: true }, disabled: Boolean, admin: Boolean })
// 通过 defineEmits 完成 WorkspaceModels 此阶段的边界操作
defineEmits(['metadata'])
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const search = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const visible = computed(() => props.form.models.filter(row => [row.model_name, row.display_name].some(value => value?.toLowerCase().includes(search.value.toLowerCase()))))
/** Add a selected, initially unmapped draft row. */
function add() {
  // 同步 search.value 的阶段状态，使后续读取反映本次处理结果
  search.value = ''
  // 经 props.form.models.push 累积本轮成员，让后续处理使用完整列表
  props.form.models.push({ selected: true, model_name: '', display_name: '', enabled: true, provider_enabled: true })
}
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.toolbar{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:space-between;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap}/* 将下列呈现约束限定到 .search，避免影响其他区域 */.search{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:14px 0;/* 约束元素尺寸，使此区域遵守容器的空间分配 */max-width:360px}/* 将下列呈现约束限定到 .el-select，避免影响其他区域 */.el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}
</style>

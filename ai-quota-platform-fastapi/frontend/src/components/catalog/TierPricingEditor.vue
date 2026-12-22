<template>
  <!-- 用 fieldset 组织此区域的内容层级与展示边界 --><fieldset :disabled="disabled">
    <!-- 用 legend 组织此区域的内容层级与展示边界 --><legend>{{ p('tierPricing') }}</legend>
    <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('tierPricingHelp') }}</p>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="fields"><!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 key in keys 重复渲染 --><el-form-item v-for="key in keys" :key="key" :label="key"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；处理 update:model-value 事件 --><el-input :model-value="value[key] ?? ''" inputmode="decimal" @update:model-value="value[key] = $event || null" /></el-form-item></div>
    <!-- 用 div 组织此区域的内容层级与展示边界；按 (override, id) in value.models || {} 重复渲染 --><div v-for="(override, id) in value.models || {}" :key="id" class="override">
      <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界 --><LazyRemoteSelect :model-value="Number(id)" :load-options="modelLookup" :selected-options="modelOptions" disabled />
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="fields"><!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 key in keys 重复渲染 --><el-form-item v-for="key in keys" :key="key" :label="key"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；处理 update:model-value 事件 --><el-input :model-value="override[key] ?? ''" inputmode="decimal" @update:model-value="override[key] = $event || null" /></el-form-item></div>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled" @click="delete value.models[id]">{{ p('remove') }}</el-button>
    </div>
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="fields"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 newModel --><LazyRemoteSelect v-model="newModel" :load-options="modelLookup" :disabled="disabled" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled || !newModel || !!value.models?.[newModel]" @click="add">{{ p('addTierModel') }}</el-button></div>
  </fieldset>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref, watch } from 'vue'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ value: { type: Object, required: true }, disabled: Boolean })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体
const { t } = useI18n(), p = key => t(`payg.${key}`)
// 固定 keys 的成员与顺序，使后续处理有明确输入范围；将 newModel 纳入响应式状态，使界面跟随其变化更新；经 createLookupLoader 准备 modelLookup，供后续状态判断或输出复用
const keys = ['fast_multiplier', 'flex_multiplier', 'ultrafast_multiplier'], newModel = ref(null), modelLookup = createLookupLoader('modelCollections')
// 将 modelOptions 纳入响应式状态，使界面跟随其变化更新
const modelOptions = ref([])
// 保存 generation 的阶段状态，供 TierPricingEditor 后续判断与输出使用
let generation = 0
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => Object.keys(props.value.models || {}), async ids => { const current = ++generation; const pages = await Promise.allSettled(ids.map(id => modelLookup({ collection_id: Number(id) }))); if (current === generation) modelOptions.value = pages.flatMap(page => page.status === 'fulfilled' ? page.value.items : []) }, { immediate: true })
// 定义函数 add，接收 无显式参数
function add() { if (!props.value.models) props.value.models = {}; props.value.models[newModel.value] = {}; newModel.value = null }
</script>
<style scoped>
/* 将下列呈现约束限定到 fieldset，避免影响其他区域 */fieldset{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border:1px solid var(--el-border-color);/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border-radius:6px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:16px 0;/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:16px}/* 将下列呈现约束限定到 .fields，避免影响其他区域 */.fields{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:12px}/* 将下列呈现约束限定到 .override，避免影响其他区域 */.override{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */border-top:1px solid var(--el-border-color);/* 预留内容与边界之间的内部空间，保持阅读和交互间距 */padding:12px 0}
</style>

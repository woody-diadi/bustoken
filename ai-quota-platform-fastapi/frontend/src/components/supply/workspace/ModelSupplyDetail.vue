<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section v-loading="busy"><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 detail 时显示 --><template v-if="detail"><!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ detail.display_name }} · {{ detail.code }}</h3><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ detail.aliases.join(', ') }}</p>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="detail.sources"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_model_binding_id" :label="t('collections.sources')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="endpoint_identity" :label="t('collections.identity')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('common.status')" /></el-table>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('collections.zeroHelp')" type="info" :closable="false" />
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="prices"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.dimension')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('workspace.dimensions.' + row.dimension) }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="price" :label="t('payg.price')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit_size" :label="t('collections.unit')" /></el-table>
    </template>
  </section>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, ref, watch } from 'vue'
// 复用 ../../../api/rates 的正式接口，避免在本模块复制其实现
import { rates } from '../../../api/rates'
// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 复用 ../../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../../utils/errors'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递；经 useI18n 准备 { t }，供后续状态判断或输出复用
const props = defineProps({ modelId: Number, enterpriseId: Number }), { t } = useI18n()
// 将 detail 纳入响应式状态，使界面跟随其变化更新；将 busy 纳入响应式状态，使界面跟随其变化更新；将 error 纳入响应式状态，使界面跟随其变化更新
const detail = ref(null), busy = ref(false), error = ref('')
// 从响应式依赖派生 prices，避免维护另一份可漂移状态
const prices = computed(() => Object.entries(detail.value?.price_plan?.prices || {}).map(([dimension, value]) => ({ dimension, ...value })))
// 保存 generation 的阶段状态，供 ModelSupplyDetail 后续判断与输出使用
let generation = 0
// 定义异步函数 load，接收 无显式参数
async function load() { const current = ++generation; detail.value = null; error.value = ''; if (!props.modelId || !props.enterpriseId) return; busy.value = true; try { const result = await rates.modelCollection(props.modelId, { enterprise_id: props.enterpriseId }); if (current === generation) detail.value = result } catch (e) { if (current === generation) error.value = errorMessage(e) } finally { if (current === generation) busy.value = false } }
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.modelId, props.enterpriseId], load, { immediate: true })
</script>

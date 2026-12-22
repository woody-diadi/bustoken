<template>
  <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="items" max-height="350" border>
    <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="model" :label="t('payg.model')" min-width="160" />
    <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="service_tier" :label="t('workspace.tier')" width="110" />
    <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="dimension" :label="t('workspace.dimension')" min-width="155" />
    <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="outcome" :label="t('payg.outcome')" min-width="105" />
    <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('payg.oldPrice')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ format(row.old) }}</template></el-table-column>
    <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('payg.newPrice')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ format(row.new) }}</template></el-table-column>
  </el-table>
</template>
<script setup>
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 通过 defineProps 完成 PriceImportChanges 此阶段的边界操作
defineProps({ items: { type: Array, default: () => [] } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 为 format 固定可复用的处理边界，调用时再执行函数体
const format = value => value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)
</script>

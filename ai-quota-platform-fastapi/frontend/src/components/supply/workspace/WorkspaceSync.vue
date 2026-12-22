<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('workspace.sync') }}</strong></template>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('workspace.syncHelp')" :description="t('workspace.syncExclusions')" type="info" :closable="false" />
    <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="disabled" class="form">
      <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 form.all_accounts；处理 change 事件 --><el-checkbox v-model="form.all_accounts" :disabled="Boolean(form.retry_operation_id)" @change="form.target_account_ids = []">{{ t('workspace.allAccounts', { count: targets.length }) }}</el-checkbox>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !form.all_accounts 时显示 --><el-form-item v-if="!form.all_accounts" :label="t('workspace.targetAccounts')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 form.target_account_ids --><el-select v-model="form.target_account_ids" multiple filterable clearable><!-- 向所属选择控件声明一个可选值及其展示内容；按 account in targets 重复渲染 --><el-option v-for="account in targets" :key="account.id" :value="account.id" :label="account.account_label" /></el-select></el-form-item>
      <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 form.copy_models --><el-checkbox v-model="form.copy_models" :disabled="Boolean(form.retry_operation_id)">{{ t('workspace.copyModels') }}</el-checkbox>
      <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 form.copy_prices --><el-checkbox v-model="form.copy_prices" :disabled="Boolean(form.retry_operation_id)">{{ t('workspace.copyPrices') }}</el-checkbox>
      <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.strategy')"><!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 form.strategy --><el-radio-group v-model="form.strategy" :disabled="Boolean(form.retry_operation_id)"><!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="fill_missing">{{ t('workspace.fillMissing') }}</el-radio><!-- 用 el-radio 组织此区域的内容层级与展示边界 --><el-radio value="overwrite_selected">{{ t('workspace.overwriteSelected') }}</el-radio></el-radio-group></el-form-item>
    </el-form>
  </el-card>
</template>
<script setup>
// 模块说明：定义当前页面的数据流、交互行为和外部边界。
import { computed } from 'vue'
// 复用 ../../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../../composables/useI18n'
// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ form: { type: Object, required: true }, accounts: { type: Array, required: true }, disabled: Boolean, retryIds: { type: Array, default: () => [] } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const targets = computed(() => props.accounts.filter(row => props.form.retry_operation_id ? props.retryIds.includes(row.id) : row.id !== props.form.source_account_id))
</script>
<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.form{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:16px}/* 将下列呈现约束限定到 .el-select，避免影响其他区域 */.el-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:100%}
</style>

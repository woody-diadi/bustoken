<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="rule-editor">
    <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('multiplier')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 value.upstream_billing_multiplier --><el-input v-model="value.upstream_billing_multiplier" inputmode="decimal" :disabled="disabled" /></el-form-item>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accountScope 时显示 --><el-alert v-if="accountScope" :title="p('inheritSchedule')" type="info" :closable="false" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p data-testid="advanced-pricing-summary">{{ p('advancedSummary', { tiers: tierCount, models: value.payg_schedule?.models?.length || 0, timezone: value.payg_schedule?.timezone || 'UTC' }) }}</p>
      <!-- 用 el-collapse 组织此区域的内容层级与展示边界；绑定 opened --><el-collapse v-model="opened">
        <!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="p('advancedPricing')" name="advanced">
          <TierPricingEditor :value="value.tier_pricing" :disabled="disabled" />
          <!-- 用 PaygScheduleEditor 组织此区域的内容层级与展示边界 --><PaygScheduleEditor :value="value.payg_schedule" :disabled="disabled" />
        </el-collapse-item>
      </el-collapse>
    </template>
  </section>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed, ref } from 'vue'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ./TierPricingEditor.vue 的正式接口，避免在本模块复制其实现
import TierPricingEditor from './TierPricingEditor.vue'
// 复用 ./PaygScheduleEditor.vue 的正式接口，避免在本模块复制其实现
import PaygScheduleEditor from './PaygScheduleEditor.vue'
// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ value: { type: Object, required: true }, accountScope: Boolean, disabled: Boolean })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体；将 opened 纳入响应式状态，使界面跟随其变化更新
const { t } = useI18n(), p = (key, values) => t(`payg.${key}`, values), opened = ref([])
// 从响应式依赖派生 tierCount，避免维护另一份可漂移状态
const tierCount = computed(() => {
  // 保存 value 的阶段状态，供 PricingRuleEditor 后续判断与输出使用
  const value = props.value.tier_pricing
  // 将 Object、values、value、filter、item 交还调用方，结束本次处理路径
  return Object.values(value || {}).filter(item => item != null && (typeof item !== 'object' || Object.keys(item).length)).length
})
</script>

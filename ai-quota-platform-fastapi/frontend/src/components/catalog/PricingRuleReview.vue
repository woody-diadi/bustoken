<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section data-testid="rule-change-review">
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="1" border>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('ruleDiff')">{{ p('ruleDiffValues', { old: before?.upstream_billing_multiplier ?? '—', next: after.upstream_billing_multiplier }) }}</el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('advancedChanges')">{{ changed ? p('changed') : p('unchanged') }}</el-descriptions-item>
    </el-descriptions>
    <!-- 用 el-collapse 组织此区域的内容层级与展示边界；在 changed 时显示；绑定 opened --><el-collapse v-if="changed" v-model="opened">
      <!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="p('compareAdvanced')" name="comparison">
        <!-- 用 div 组织此区域的内容层级与展示边界；在 opened.includes('comparison') 时显示 --><div v-if="opened.includes('comparison')" class="comparison">
          <!-- 集中管理此组输入的校验与提交边界；按 side in sides 重复渲染 --><el-form v-for="side in sides" :key="side.label" label-position="top" disabled>
            <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ p(side.label) }}</h4>
            <!-- 用 TierPricingEditor 组织此区域的内容层级与展示边界 --><TierPricingEditor :value="side.tier" disabled />
            <!-- 用 PaygScheduleEditor 组织此区域的内容层级与展示边界 --><PaygScheduleEditor :value="side.schedule" disabled />
          </el-form>
        </div>
      </el-collapse-item>
    </el-collapse>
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
const props = defineProps({ before: Object, after: { type: Object, required: true } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用；为 p 固定可复用的处理边界，调用时再执行函数体；将 opened 纳入响应式状态，使界面跟随其变化更新
const { t } = useI18n(), p = (key, values) => t(`payg.${key}`, values), opened = ref([])
// 为 normalized 固定可复用的处理边界，调用时再执行函数体
const normalized = row => ({ tier: row?.tier_pricing || {}, schedule: { timezone: 'UTC', models: [], ...row?.payg_schedule } })
// 从响应式依赖派生 changed，避免维护另一份可漂移状态
const changed = computed(() => JSON.stringify(normalized(props.before)) !== JSON.stringify(normalized(props.after)))
// Detached read-only values ensure review controls cannot mutate a saved rule.
const sides = computed(() => [{ label: 'currentEffective', ...JSON.parse(JSON.stringify(normalized(props.before))) }, { label: 'draftForPublication', ...JSON.parse(JSON.stringify(normalized(props.after))) }])
</script>
<style scoped>
/* 将下列呈现约束限定到 .comparison，避免影响其他区域 */
.comparison { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 20px; }
</style>

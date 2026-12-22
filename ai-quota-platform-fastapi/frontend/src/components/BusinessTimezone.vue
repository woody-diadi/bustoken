<template>
  <!-- Existing rules display their snapshot; new rules display the owner's inherited calendar. -->
  <span>{{ timezone || resolved || t('common.loading') }} · {{ t('common.businessTimezoneInherited') }}</span>
</template>

<script setup>
// Read-only context prevents independent rule timezones and guards enterprise-switch races.
import { ref, watch } from 'vue'
// 复用 ../api/businessTime 的正式接口，避免在本模块复制其实现
import { getBusinessTime } from '../api/businessTime'
// 复用 ../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n'

// 声明父组件提供的输入边界，由 Vue 统一校验和传递
const props = defineProps({ enterpriseId: Number, timezone: String })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
// 将 resolved 纳入响应式状态，使界面跟随其变化更新
const resolved = ref('')
// 保存 generation 的阶段状态，供 BusinessTimezone 后续判断与输出使用
let generation = 0
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.enterpriseId, props.timezone], async () => {
  // Old snapshots need no lookup and must not be relabeled with the enterprise's current setting.
  const ticket = ++generation
  // 同步 resolved.value 的阶段状态，使后续读取反映本次处理结果
  resolved.value = ''
  // 根据 props、timezone 区分处理路径，只推进当前适用的逻辑
  if (props.timezone) return
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 经 getBusinessTime 准备 context，供后续状态判断或输出复用
    const context = await getBusinessTime(props.enterpriseId)
    // 根据 ticket、generation 区分处理路径，只推进当前适用的逻辑
    if (ticket === generation) resolved.value = context.timezone
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // Save remains server-validated; a failed hint request must never supply a browser fallback.
    if (ticket === generation) resolved.value = t('common.loadFailed')
  }
}, { immediate: true })
</script>

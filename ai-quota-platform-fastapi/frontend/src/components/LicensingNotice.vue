<template>
  <!-- 拒绝原因只显示动作状态，部署统计仅在管理员许可管理页展示。 -->
  <el-alert v-if="message" :title="message" type="warning" :closable="false" show-icon>
    <!-- 用 router-link 组织此区域的内容层级与展示边界；在 manage 时显示 --><router-link v-if="manage" to="/licensing">{{ t('licensing.openManagement') }}</router-link>
  </el-alert>
</template>

<script setup>
// 提示不会改变角色权限，也不阻断历史查询和安全恢复入口。
import { useI18n } from 'vue-i18n'
// 通过 defineProps 完成 LicensingNotice 此阶段的边界操作
defineProps({ message: { type: String, default: '' }, manage: { type: Boolean, default: false } })
// 经 useI18n 准备 { t }，供后续状态判断或输出复用
const { t } = useI18n()
</script>

<template>
  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
  <el-tag :type="roleTagType(role)" :size="size"><!-- 用 slot 组织此区域的内容层级与展示边界 --><slot>{{ roleLabel(t, role) }}</slot></el-tag>
</template>

<script setup>
/**
 * 角色标签：把 role 枚举渲染为带颜色的 el-tag。
 * 依赖 useI18n 与 utils/roles 的文案/颜色映射。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../utils/roles 的正式接口，避免在本模块复制其实现
import { roleLabel, roleTagType } from '../../utils/roles'

// 通过 defineProps 完成 RoleTag 此阶段的边界操作
defineProps({
  role: { type: String, default: '' },
  size: { type: String, default: 'default' }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
</script>

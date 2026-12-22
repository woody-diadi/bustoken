<template>
  <!-- 用 nav 组织此区域的内容层级与展示边界；在 items.length 时显示 --><nav v-if="items.length" class="context-navigation" :aria-label="t(cluster.label)">
    <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t(cluster.label) }}</strong>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；按 item in items 重复渲染；处理 click 事件 --><el-button v-for="item in items" :key="item.name" :type="activeName === item.name ? 'primary' : 'default'" @click="open(item)">{{ t(item.label) }}</el-button>
  </nav>
</template>
<script setup>
// 复用 vue 的正式接口，避免在本模块复制其实现
import { computed } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 复用 ../../router/navigation 的正式接口，避免在本模块复制其实现
import { applicationRoutes, canAccessNavigation, navigationCluster } from '../../router/navigation'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 经 useRoute 准备 route，供后续状态判断或输出复用；经 useRouter 准备 router，供后续状态判断或输出复用；经 useAuthStore 准备 auth，供后续状态判断或输出复用；经 useI18n 准…
const route = useRoute(), router = useRouter(), auth = useAuthStore(), { t } = useI18n()
// 从响应式依赖派生 activeName，避免维护另一份可漂移状态
const activeName = computed(() => route.name === 'ProviderWorkspace' ? 'ModelProviderCenter' : route.name)
// 从响应式依赖派生 cluster，避免维护另一份可漂移状态
const cluster = computed(() => navigationCluster(route.name))
// 从响应式依赖派生 items，避免维护另一份可漂移状态
const items = computed(() => cluster.value ? applicationRoutes.filter(item => cluster.value.names.includes(item.name) && canAccessNavigation(item, auth.user)) : [])
// 定义函数 open，接收 item
function open(item) {
  // 固定 query 的成员与顺序，使后续处理有明确输入范围
  const query = {}
  // 根据 cluster、value、key 区分处理路径，只推进当前适用的逻辑
  if (cluster.value.key === 'supplyHub') for (const key of ['enterprise_id', 'provider_id', 'account_id', 'model', 'tier']) if (route.query[key]) query[key] = route.query[key]
  // 经 router.push 累积本轮成员，让后续处理使用完整列表
  router.push({ name: item.name, query })
}
</script>
<style scoped>
/* 将下列呈现约束限定到 .context-navigation，避免影响其他区域 */.context-navigation{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */align-items:center;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-wrap:wrap;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:8px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .context-navigation .el-button，避免影响其他区域 */.context-navigation .el-button{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0}
</style>

<template>
  <!-- 用 el-dropdown 组织此区域的内容层级与展示边界；处理 command 事件 --><el-dropdown @command="switchLanguage" trigger="click">
    <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="language-switcher">
      <!-- 提供与此操作或状态对应的图形提示 --><el-icon><!-- 用 svg 组织此区域的内容层级与展示边界 --><svg viewBox="0 0 1024 1024" xmlns="http://www.w3.org/2000/svg" width="16" height="16"><!-- 用 path 组织此区域的内容层级与展示边界 --><path d="M512 64C264.6 64 64 264.6 64 512s200.6 448 448 448 448-200.6 448-448S759.4 64 512 64zm0 820c-205.4 0-372-166.6-372-372s166.6-372 372-372 372 166.6 372 372-166.6 372-372 372z"></path><!-- 用 path 组织此区域的内容层级与展示边界 --><path d="M686.8 419.6c-12.8-8-28.8-2.4-34 10.8l-56 140.8-28.8-72c-4.8-12-17.6-18.4-29.6-14.4-12 4-18.4 17.6-14.4 29.6l40 100c2.4 6.4 8.8 10.4 15.6 10.4 1.6 0 3.2 0 4.8-.8 8.4-2.4 13.6-10.8 12-19.2l-8-20.8h72l13.6 34c2.4 6.4 8.8 10.4 15.6 10.4 1.6 0 3.2 0 4.8-.8 8.4-2.4 13.6-10.8 12-19.2l-56-140.8c-2.4-6.4-8.8-10.4-15.6-10.4-1.6 0-3.2 0-4.8.8zM544 582.4l-28.8-72-28.8 72h57.6zM400 400h160c17.6 0 32-14.4 32-32s-14.4-32-32-32H400c-17.6 0-32 14.4-32 32s14.4 32 32 32z"></path></svg></el-icon>
      <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="ml-1">{{ currentLanguageLabel }}</span>
    </span>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #dropdown>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <el-dropdown-menu>
        <!-- 用 el-dropdown-item 组织此区域的内容层级与展示边界；按 lang in languages 重复渲染 --><el-dropdown-item
          v-for="lang in languages"
          :key="lang.code"
          :command="lang.code"
          :class="{ 'is-active': currentLanguage === lang.code }"
        >
          {{ lang.label }}
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup>
/**
 * 语言切换：下拉切换 zh-CN/en，经 useI18n.switchLanguage 同步本地与后端。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed } from 'vue'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { currentLanguage, switchLanguage } = useI18n()

// 初始化或更新当前状态，供后续渲染和交互使用。
const languages = [
  { code: 'zh-CN', label: '中文' },
  { code: 'en', label: 'English' }
]

// 依赖 currentLanguage：按钮展示当前语言名
const currentLanguageLabel = computed(() => {
  // 结束当前分支并向调用方传递结果或错误。
  return languages.find(l => l.code === currentLanguage.value)?.label || '中文'
})
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.language-switcher {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 约束此区域的指针与选择行为，使交互范围符合用途 */
  cursor: pointer;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 0 12px;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  height: 100%;
}

/* 将下列呈现约束限定到 .language-switcher:hover，避免影响其他区域 */

.language-switcher:hover {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background-color: rgba(0, 0, 0, 0.025);
}

/* 将下列呈现约束限定到 .ml-1，避免影响其他区域 */

.ml-1 {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-left: 4px;
}

/* 将下列呈现约束限定到 .is-active，避免影响其他区域 */

.is-active {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-color-primary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-weight: bold;
}
</style>

/**
 * Vite 构建配置
 * 配置 Vue 3 插件 + 开发服务器 + API 代理到 FastAPI 后端
 *
 * 开发流程：
 *   1. 启动管理 (8000)、模型网关 (8001)、审计 (8002)。
 *   2. 执行 npm run dev（启动 Vite 开发服务器 :3000）。
 *   3. 路径优先级与生产反代一致，保留请求路径和查询参数。
 *
 * 生产构建：
 *   npm run build  -> dist/
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { defineConfig } from 'vite'
// 复用 @vitejs/plugin-vue 的正式接口，避免在本模块复制其实现
import vue from '@vitejs/plugin-vue'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath, URL } from 'node:url'
// Resolve only used template components, directives and icons; no runtime global registry.
import Components from 'unplugin-vue-components/vite'
// 复用 unplugin-vue-components/resolvers 的正式接口，避免在本模块复制其实现
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import * as ElementPlusIcons from '@element-plus/icons-vue'

// 执行当前页面逻辑，保持状态变化可追踪。
export default defineConfig({
  // Interpret message ASTs so production translations work under strict CSP without unsafe-eval.
  define: { __INTLIFY_JIT_COMPILATION__: true },
  // Vue 3 单文件组件 (SFC) 编译插件
  plugins: [vue({
    // 开发环境下也去除模板 HTML 注释，避免 F12 可见 <!-- -->
    template: { compilerOptions: { comments: false } },
  }), Components({
    // Application components keep their explicit imports; only library components are resolved here.
    dirs: [],
    dts: false,
    resolvers: [
      ElementPlusResolver({ importStyle: 'css' }),
      // Dynamic navigation icons already use local maps; template-only icons get named imports.
      name => Object.hasOwn(ElementPlusIcons, name) ? { name, from: '@element-plus/icons-vue' } : undefined,
    ],
  })],
  // Cache the chart engine separately from its renderer without promoting charts into the entry.
  build: {
    rollupOptions: {
      output: {
        // Include each vendor chunk's dependencies so helper imports cannot point back to the entry.
        onlyExplicitManualChunks: false,
        // 定义方法 manualChunks，由调用方按声明参数触发
        manualChunks(id) {
          // Normalize Windows paths before assigning shared third-party chunks.
          const moduleId = id.replaceAll('\\', '/')
          // Shared CommonJS interop must not make the runtime import the lazy template compiler.
          if (moduleId.includes('commonjsHelpers.js')) return 'framework'
          // The draggable dashboard's CommonJS Vue compiler is route-only, not part of the shared runtime.
          if (/\/node_modules\/(?:@vue\/compiler-|vue\/(?:index\.js|dist\/vue\.cjs))/.test(moduleId)) return 'vue-template-compiler'
          // Keep framework code and translation data independently cacheable without changing locale loading.
          if (/\/node_modules\/(?:@vue\/|vue\/|pinia\/|vue-router\/|vue-i18n\/|@intlify\/)/.test(moduleId)) return 'framework'
          // 根据 moduleId、includes 区分处理路径，只推进当前适用的逻辑
          if (moduleId.includes('/src/locales/en/')) return 'locale-en'
          // 根据 moduleId、includes 区分处理路径，只推进当前适用的逻辑
          if (moduleId.includes('/src/locales/zh-CN/')) return 'locale-zh'
          // 根据 moduleId、includes 区分处理路径，只推进当前适用的逻辑
          if (moduleId.includes('/node_modules/echarts/')) return 'charts'
          // Both chart packages use tslib; place it below the engine to avoid a cycle through LineChart.
          if (/\/node_modules\/(?:zrender|tslib)\//.test(moduleId)) return 'chart-renderer'
        },
      },
    },
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // 开发服务器端口
    port: 3000,
    // 自定义 API 代理规则
    proxy: {
      '^/api/v1/(?:(?:audit|audit-logs|operation-history|request-audit)(?:/|[?]|$)|content-safety/(?:events|statistics|integrity|review-usage)/?(?:[?]|$))': {
        target: process.env.BUSTOKEN_DEV_AUDIT || 'http://127.0.0.1:8002',
        changeOrigin: true
      },
      '/v1/': {
        target: process.env.BUSTOKEN_DEV_GATEWAY || 'http://127.0.0.1:8001',
        changeOrigin: true
      },
      '/api': {
        target: process.env.BUSTOKEN_DEV_MANAGEMENT || 'http://127.0.0.1:8000',
        changeOrigin: true
      }
    }
  }
})

/**
 * ============================================
 * 品牌主题状态（Pinia Store）
 * ============================================
 *
 * 维护默认品牌、匿名公开品牌、登录后企业品牌三层覆盖。
 * 生效品牌写入 CSS 变量、favicon、document.title 与 localStorage。
 *
 * 导出：DEFAULT_BRAND / useBrandingStore
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, ref } from 'vue'
// 复用 pinia 的正式接口，避免在本模块复制其实现
import { defineStore } from 'pinia'
// 复用 ../api/branding 的正式接口，避免在本模块复制其实现
import { branding } from '../api/branding'
// 路由与品牌共享标题写入逻辑，异步品牌更新保留当前页面名。
import { DEFAULT_BRAND_NAME, updateDocumentTitle as syncDocumentTitle } from '../utils/documentTitle'

// 执行当前页面逻辑，保持状态变化可追踪。
export const DEFAULT_BRAND = Object.freeze({
  scope: 'platform',
  display_name: DEFAULT_BRAND_NAME,
  login_tagline: '企业内部 AI 额度与成本管理',
  logo_url: null,
  login_background_url: null,
  favicon_url: null,
  primary_color: '#2457D6',
  secondary_color: '#163A8A',
  copyright_text: null,
  support_url: null,
  asset_version: 0
})

/**
 * 品牌 Store：按登录态叠加公开品牌 / 企业品牌。
 * @returns {Object}
 */
// 执行当前页面逻辑，保持状态变化可追踪。
export const useBrandingStore = defineStore('branding', () => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const defaultBrand = ref({ ...DEFAULT_BRAND })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const anonymousBrand = ref(null)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const authenticatedBrand = ref(null)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const loading = ref(false)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const source = ref('default')
  let requestNumber = 0
  // 依赖三层品牌：登录企业 > 匿名公开 > 平台默认
  const effectiveBrand = computed(() => authenticatedBrand.value || anonymousBrand.value || defaultBrand.value)

  /** 把生效品牌同步到 CSS 变量、favicon、标题和本地缓存。 */
  function applyBrand() {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const brand = effectiveBrand.value
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const root = document.documentElement
    // 通过 root.style.setProperty 完成 branding 此阶段的边界操作
    root.style.setProperty('--brand-primary', brand.primary_color || DEFAULT_BRAND.primary_color)
    // 通过 root.style.setProperty 完成 branding 此阶段的边界操作
    root.style.setProperty('--brand-secondary', brand.secondary_color || DEFAULT_BRAND.secondary_color)
    // 通过 root.style.setProperty 完成 branding 此阶段的边界操作
    root.style.setProperty('--el-color-primary', brand.primary_color || DEFAULT_BRAND.primary_color)
    // 同步 root.dataset.brandName 的阶段状态，使后续读取反映本次处理结果
    root.dataset.brandName = brand.display_name || DEFAULT_BRAND.display_name
    // 执行外部调用或状态同步，并保持失败反馈可见。
    localStorage.setItem('effectiveBrand', JSON.stringify(brand))
    // 通过 updateFavicon 完成 branding 此阶段的边界操作
    updateFavicon(brand.favicon_url)
    // 通过 updateDocumentTitle 完成 branding 此阶段的边界操作
    updateDocumentTitle()
  }

  /**
   * 用品牌名拼页面标题。
   * @param {string} [pageTitle] 省略时保留当前路由标题。
   */
  // 定义 updateDocumentTitle 的前端行为与交互边界。
  function updateDocumentTitle(pageTitle) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const name = effectiveBrand.value.display_name || DEFAULT_BRAND.display_name
    // 通过 syncDocumentTitle 完成 branding 此阶段的边界操作
    syncDocumentTitle(pageTitle, name)
  }

  /**
   * 更新 favicon；带 asset_version 避免发布后浏览器缓存旧图。
   * @param {string|null} url
   */
  // 定义 updateFavicon 的前端行为与交互边界。
  function updateFavicon(url) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    let link = document.querySelector('link[rel="icon"]')
    // 首次应用品牌时创建 favicon 节点，后续调用复用已有节点。
    if (!link) {
      // 同步 link 的阶段状态，使后续读取反映本次处理结果
      link = document.createElement('link')
      // 同步 link.rel 的阶段状态，使后续读取反映本次处理结果
      link.rel = 'icon'
      // 通过 document.head.appendChild 完成 branding 此阶段的边界操作
      document.head.appendChild(link)
    }
    // 发布资源带版本号，未配置时回退到平台默认图标。
    if (url) link.href = `${url}${url.includes('?') ? '&' : '?'}v=${effectiveBrand.value.asset_version || 0}`
    // 根据当前状态选择对应的界面或交互分支。
    else link.href = '/favicon.svg'
  }

  /**
   * 加载匿名公开品牌（登录前）。
   * @param {string} [slug='']
   * @returns {Promise<void>}
   */
  // 定义 loadAnonymousBrand 的前端行为与交互边界。
  async function loadAnonymousBrand(slug = '') {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    const request = ++requestNumber
    anonymousBrand.value = null
    loading.value = true
    applyBrand()
    try {
      const brand = await branding.public(slug)
      if (request !== requestNumber) return
      anonymousBrand.value = brand
      source.value = brand?.scope === 'enterprise' ? 'anonymous-enterprise' : 'platform'
    } catch {
      if (request === requestNumber) source.value = 'default'
    } finally {
      if (request === requestNumber) {
        loading.value = false
        applyBrand()
      }
    }
  }

  async function loadAuthenticatedBrand() {
    const request = ++requestNumber
    authenticatedBrand.value = null
    anonymousBrand.value = null
    source.value = 'default'
    loading.value = true
    try {
      const user = JSON.parse(localStorage.getItem('user') || 'null')
      if (!user?.enterprise_id && user?.role !== 'admin') return
      const brand = await branding.current()
      if (request !== requestNumber) return
      authenticatedBrand.value = brand
      source.value = brand?.scope === 'enterprise' ? 'authenticated-enterprise' : 'platform'
    } catch {
      if (request === requestNumber) source.value = 'default'
    } finally {
      if (request === requestNumber) {
        loading.value = false
        applyBrand()
      }
    }
  }

  async function loadSsoBrand(providerCode) {
    const request = ++requestNumber
    loading.value = true
    try {
      const brand = await branding.ssoProvider(providerCode)
      if (request !== requestNumber) return
      anonymousBrand.value = brand
      source.value = 'sso'
      applyBrand()
    } catch {
      return
    } finally {
      if (request === requestNumber) loading.value = false
    }
  }

  function resetToAnonymous() {
    requestNumber++
    loading.value = false
    authenticatedBrand.value = null
    anonymousBrand.value = null
    source.value = 'default'
    applyBrand()
  }

  return {
    defaultBrand,
    anonymousBrand,
    authenticatedBrand,
    effectiveBrand,
    loading,
    source,
    applyBrand,
    loadAnonymousBrand,
    loadAuthenticatedBrand,
    loadSsoBrand,
    resetToAnonymous,
    updateDocumentTitle,
    updateFavicon
  }
})

<template>
  <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card class="brand-editor" shadow="never">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #header>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <div class="brand-header">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t('brand.title') }}</strong>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ scope === 'platform' ? t('brand.platformHint') : t('brand.enterpriseHint') }}</p>
        </div>
        <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="snapshot.active ? 'success' : 'info'">{{ snapshot.active ? t('brand.published') : t('brand.inherited') }}</el-tag>
      </div>
    </template>

    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 errorMessage 时显示 --><el-alert v-if="errorMessage" :title="errorMessage" type="error" show-icon :closable="false">
      <el-button :disabled="busy" @click="reloadVersion">{{ t('brand.reload') }}</el-button>
    </el-alert>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !brandingAllowed 时显示 --><el-alert v-if="!brandingAllowed" :title="licenseGate.reason('branding.customization')" type="warning" :closable="false" show-icon />
    <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 scope === 'enterprise' && adminMode && !enterpr… 时显示 --><el-empty v-if="scope === 'enterprise' && adminMode && !enterpriseId" :description="t('brand.selectEnterprise')" />
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div v-else v-loading="loading">
      <!-- 用 fieldset 组织此区域的内容层级与展示边界 --><fieldset class="license-editor" :disabled="!brandingAllowed || busy || !ready">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="brand-form">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('brand.displayName')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.display_name --><el-input v-model="form.display_name" maxlength="128" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item v-if="scope === 'enterprise'" :label="t('brand.brandSlug')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.brand_slug --><el-input v-model="form.brand_slug" maxlength="96" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('brand.loginTagline')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.login_tagline --><el-input v-model="form.login_tagline" maxlength="256" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('brand.copyright')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.copyright_text --><el-input v-model="form.copyright_text" maxlength="512" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('brand.supportUrl')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.support_url --><el-input v-model="form.support_url" placeholder="https://" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('brand.primaryColor')"><!-- 用 el-color-picker 组织此区域的内容层级与展示边界；绑定 form.primary_color --><el-color-picker v-model="form.primary_color" /><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.primary_color --><el-input v-model="form.primary_color" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('brand.secondaryColor')"><!-- 用 el-color-picker 组织此区域的内容层级与展示边界；绑定 form.secondary_color --><el-color-picker v-model="form.secondary_color" /><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 form.secondary_color --><el-input v-model="form.secondary_color" /></el-form-item>
      </el-form>

      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="asset-grid">
        <!-- 用 div 组织此区域的内容层级与展示边界；按 asset in assetTypes 重复渲染 --><div v-for="asset in assetTypes" :key="asset.key" class="asset-box">
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ t(asset.label) }}</strong>
          <!-- 用 img 组织此区域的内容层级与展示边界；在 form[asset.url] 时显示 --><img v-if="form[asset.url]" :src="form[asset.url]" :alt="form.display_name" :class="asset.key" />
          <!-- 用 el-upload 组织此区域的内容层级与展示边界 --><el-upload :show-file-list="false" :accept="asset.accept" :http-request="(options) => upload(asset, options.file)">
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button :loading="uploading === asset.key">{{ t('brand.upload') }}</el-button>
          </el-upload>
          <!-- 用 small 组织此区域的内容层级与展示边界 --><small>{{ t(asset.hint) }}</small>
        </div>
      </div>
      </fieldset>

      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="brand-preview" :style="previewStyle">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="preview-sidebar">
          <!-- 用 img 组织此区域的内容层级与展示边界；在 form.logo_url 时显示 --><img v-if="form.logo_url" :src="form.logo_url" :alt="form.display_name" />
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ form.display_name || t('brand.defaultName') }}</span>
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="preview-login">
          <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ form.display_name || t('brand.defaultName') }}</strong>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ form.login_tagline }}</span>
          <!-- 提供原生操作入口，事件与可用状态由此处声明 --><button type="button">{{ t('brand.previewButton') }}</button>
        </div>
      </div>

      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="editor-actions">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="writing === 'save'" :disabled="!brandingAllowed || busy || !ready" @click="save">{{ t('brand.saveDraft') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="writing === 'publish'" :disabled="!snapshot.draft || !brandingAllowed || busy || dirty" @click="publish">{{ t('brand.publish') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 scope === 'enterprise' 时显示；处理 click 事件 --><el-button v-if="scope === 'enterprise'" type="warning" plain :disabled="!snapshot.active || busy || dirty" @click="restore">{{ t('brand.restoreDefault') }}</el-button>
      </div>

      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="versions" size="small" class="version-table">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="version_no" :label="t('brand.version')" width="90" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="display_name" :label="t('brand.displayName')" />
        <el-table-column v-if="scope === 'enterprise'" prop="brand_slug" :label="t('brand.brandSlug')" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('brand.status')" width="110" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="published_at" :label="t('brand.publishedAt')" min-width="170" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('brand.actions')" width="110">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 row.status === 'published' && row.id !== snapsh… 时显示；处理 click 事件 --><el-button v-if="row.status === 'published' && row.id !== snapshot.active?.id" link type="primary" :disabled="!brandingAllowed || busy || dirty" @click="rollback(row)">{{ t('brand.rollback') }}</el-button></template>
        </el-table-column>
      </el-table>

      <!-- 用 div 组织此区域的内容层级与展示边界；在 scope === 'enterprise' && domainEnterpriseId 时显示 --><div v-if="scope === 'enterprise' && domainEnterpriseId" class="domain-section">
        <!-- 用 h4 组织此区域的内容层级与展示边界 --><h4>{{ t('brand.domains') }}</h4>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="domain-create"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 newDomain --><el-input v-model="newDomain" :disabled="!brandingAllowed" :placeholder="t('brand.domainPlaceholder')" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!brandingAllowed" @click="createBrandDomain">{{ t('brand.addDomain') }}</el-button></div>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="domains" size="small">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="host" label="Host" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('brand.status')" width="120" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('brand.actions')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" :disabled="!brandingAllowed" @click="showVerification(row)">{{ t('brand.verify') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="danger" @click="removeDomain(row)">{{ t('brand.delete') }}</el-button></template></el-table-column>
        </el-table>
      </div>
    </div>
  </el-card>
</template>

<script setup>
/**
 * 品牌编辑器：草稿保存 / 资源上传 / 发布 / 回滚 / 品牌域名。
 * 按 scope+enterpriseId 调 api/branding；发布当前企业后刷新 useBrandingStore。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../api/branding 的正式接口，避免在本模块复制其实现
import { createIdempotencyKey } from '../utils/idempotency.js'
import { branding } from '../api/branding'
// 复用 ../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../composables/useI18n.js'
// 复用 ../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../stores/auth'
// 复用 ../stores/branding 的正式接口，避免在本模块复制其实现
import { useBrandingStore } from '../stores/branding'
// 复用 ../composables/useLicensingCapabilities 的正式接口，避免在本模块复制其实现
import { useLicensingCapabilities } from '../composables/useLicensingCapabilities'
// 复用 ../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  scope: { type: String, required: true },
  enterpriseId: { type: [Number, String], default: null }
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 品牌配置编辑入口跟随服务端商业能力，默认外观恢复保持可用。
const licenseGate = useLicensingCapabilities()
// 从响应式依赖派生 brandingAllowed，避免维护另一份可漂移状态
const brandingAllowed = computed(() => licenseGate.allowed('branding.customization'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const runtimeBrand = useBrandingStore()
// 依赖 auth.isAdmin：决定能否跨企业编辑
const adminMode = computed(() => auth.isAdmin)
// 依赖 props/当前用户：品牌域名挂在具体企业下
const domainEnterpriseId = computed(() => props.enterpriseId || auth.enterpriseId)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const writing = ref('')
const busy = computed(() => loading.value || Boolean(writing.value))
const ready = ref(false)
const savedForm = ref('')
let generation = 0
let retry = null
const uploading = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const snapshot = reactive({ profile: null, active: null, draft: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const versions = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const domains = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const newDomain = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const domainChallenges = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const form = reactive({ display_name: '', brand_slug: '', login_tagline: '', copyright_text: '', support_url: '', primary_color: '#2457D6', secondary_color: '#163A8A', logo_asset_id: null, login_background_asset_id: null, favicon_asset_id: null, logo_url: null, login_background_url: null, favicon_url: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const dirty = computed(() => savedForm.value !== JSON.stringify(form))
const assetTypes = [
  { key: 'logo', label: 'brand.logo', hint: 'brand.logoHint', accept: 'image/png,image/jpeg,image/webp', field: 'logo_asset_id', url: 'logo_url' },
  { key: 'favicon', label: 'brand.favicon', hint: 'brand.faviconHint', accept: 'image/png,image/webp', field: 'favicon_asset_id', url: 'favicon_url' },
  { key: 'login_background', label: 'brand.loginBackground', hint: 'brand.backgroundHint', accept: 'image/png,image/jpeg,image/webp', field: 'login_background_asset_id', url: 'login_background_url' }
]
// 依赖表单色值与背景图：右侧登录预览
const previewStyle = computed(() => ({ '--preview-primary': form.primary_color, '--preview-secondary': form.secondary_color, backgroundImage: form.login_background_url ? `linear-gradient(rgba(10,18,38,.58), rgba(10,18,38,.58)), url(${form.login_background_url})` : undefined }))

// 定义 hydrate 的前端行为与交互边界。
function hydrate(data) {
  // 通过 Object.assign 完成 BrandEditor 此阶段的边界操作
  Object.assign(snapshot, { profile: null, active: null, draft: null }, data || {})
  const source = data?.draft || data?.active || {}
  // 通过 Object.assign 完成 BrandEditor 此阶段的边界操作
  Object.assign(form, { display_name: source.display_name || '', brand_slug: source.brand_slug || '', login_tagline: source.login_tagline || '', copyright_text: source.copyright_text || '', support_url: source.support_url || '', primary_color: source.primary_color || '#2457D6', secondary_color: source.secondary_color || '#163A8A', logo_asset_id: source.logo_asset_id || null, login_background_asset_id: source.login_background_asset_id || null, favicon_asset_id: source.favicon_asset_id || null, logo_url: source.logo_url || null, login_background_url: source.login_background_url || null, favicon_url: source.favicon_url || null })
  savedForm.value = JSON.stringify(form)
  retry = null
}

async function loadLists(id) {
  const [history, items] = await Promise.all([
    branding.versions(props.scope, props.enterpriseId, { page: 1, per_page: 50 }),
    props.scope === 'enterprise' && domainEnterpriseId.value ? branding.domains(domainEnterpriseId.value) : []
  ])
  if (id !== generation) return
  versions.value = history.items || []
  domains.value = items
}

async function load() {
  const id = ++generation
  hydrate(null)
  writing.value = ''
  uploading.value = ''
  versions.value = []
  domains.value = []
  newDomain.value = ''
  domainChallenges.clear()
  ready.value = false
  loading.value = false
  errorMessage.value = ''
  if (props.scope === 'enterprise' && adminMode.value && !props.enterpriseId) return
  loading.value = true
  try {
    const data = await branding.get(props.scope, props.enterpriseId)
    if (id !== generation) return
    hydrate(data)
    ready.value = true
    await loadLists(id)
  } catch (error) {
    if (id === generation) errorMessage.value = getErrorMessage(error)
  } finally {
    if (id === generation) loading.value = false
  }
}

async function reloadVersion() {
  if (busy.value) return
  const id = generation
  if (dirty.value && !await ElMessageBox.confirm(t('brand.discardConfirm'), t('common.hint'), { type: 'warning' }).then(() => true, () => false)) return
  if (id !== generation || busy.value) return
  loading.value = true
  try {
    const data = await branding.get(props.scope, props.enterpriseId)
    if (id !== generation) return
    hydrate(data)
    ready.value = true
    errorMessage.value = ''
    await loadLists(id)
  } catch (error) {
    if (id === generation) errorMessage.value = getErrorMessage(error)
  } finally {
    if (id === generation) loading.value = false
  }
}

function submissionKey(action, body) {
  const fingerprint = JSON.stringify([props.scope, props.enterpriseId, action, body])
  if (retry?.fingerprint !== fingerprint) retry = { fingerprint, key: createIdempotencyKey('brand-' + action) }
  return retry.key
}

async function changeVersion(action, send, confirm = null) {
  if (busy.value || !ready.value || (confirm && dirty.value)) return
  const id = generation
  writing.value = action
  errorMessage.value = ''
  try {
    if (confirm) await ElMessageBox.confirm(t(confirm), t('common.hint'), { type: 'warning' })
    if (id !== generation) return
    const data = await send()
    if (id !== generation) return
    hydrate(data)
    if (action === 'save') ElMessage.success(t('brand.draftSaved'))
    if (action === 'publish') ElMessage.success(t('brand.publishedMessage'))
    if (action !== 'save' && (props.scope === 'platform' || !props.enterpriseId || Number(props.enterpriseId) === Number(auth.enterpriseId))) {
      await runtimeBrand.loadAuthenticatedBrand()
    }
    if (id === generation) await loadLists(id)
  } catch (error) {
    if (id !== generation || error === 'cancel' || error === 'close') return
    const code = error?.response?.data?.data?.error_code || getErrorMessage(error)
    if (code === 'BRAND_VERSION_CONFLICT') errorMessage.value = t('brand.versionConflict')
    else if (code === 'BRAND_SLUG_IN_USE') errorMessage.value = t('brand.slugInUse')
    else errorMessage.value = getErrorMessage(error)
  } finally {
    if (id === generation) writing.value = ''
  }
}

async function save() {
  if (!await licenseGate.ensure('branding.customization')) return ElMessage.warning(licenseGate.reason('branding.customization'))
  const body = { ...form, expected_profile_version: snapshot.profile?.revision ?? 0, comment: t('brand.audit.saveDraft') }
  return changeVersion('save', () => branding.saveDraft(props.scope, props.enterpriseId, body, submissionKey('draft', body)))
}

async function upload(asset, file) {
  if (!await licenseGate.ensure('branding.customization')) return ElMessage.warning(licenseGate.reason('branding.customization'))
  if (busy.value || !ready.value) return
  const id = generation
  writing.value = 'upload'
  uploading.value = asset.key
  try {
    const result = await branding.uploadAsset(props.scope, props.enterpriseId, asset.key, file)
    if (id !== generation) return
    form[asset.field] = result.id
    form[asset.url] = result.url
    ElMessage.success(t('brand.assetUploaded'))
  } catch (error) {
    if (id === generation) errorMessage.value = getErrorMessage(error)
  } finally {
    if (id === generation) { uploading.value = ''; writing.value = '' }
  }
}

async function publish() {
  if (!await licenseGate.ensure('branding.customization')) return ElMessage.warning(licenseGate.reason('branding.customization'))
  if (!snapshot.draft) return
  const body = { draft_version_id: snapshot.draft.id, expected_profile_version: snapshot.profile.revision, publish_note: '', comment: t('brand.audit.publish') }
  return changeVersion('publish', () => branding.publish(props.scope, props.enterpriseId, body, submissionKey('publish', body)), 'brand.publishConfirm')
}

async function rollback(row) {
  if (!await licenseGate.ensure('branding.customization')) return ElMessage.warning(licenseGate.reason('branding.customization'))
  return changeVersion('rollback', () => branding.rollback(props.scope, props.enterpriseId, {
    version_id: row.id, expected_profile_version: snapshot.profile.revision, comment: t('brand.audit.rollback')
  }), 'brand.rollbackConfirm')
}

async function restore() {
  return changeVersion('restore', () => branding.restoreDefault(props.enterpriseId, {
    expected_profile_version: snapshot.profile.revision, comment: t('brand.audit.restoreDefault')
  }), 'brand.restoreConfirm')
}

async function createBrandDomain() {
  // 品牌域名验证具有外部 DNS 交互，只对持有组件的部署开放。
  if (!await licenseGate.ensure('branding.customization')) return ElMessage.warning(licenseGate.reason('branding.customization'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const id = generation
  const result = await branding.createDomain(domainEnterpriseId.value, { host: newDomain.value, verification_method: 'dns_txt', comment: t('brand.audit.createDomain') })
  // 通过 domainChallenges.set 完成 BrandEditor 此阶段的边界操作
  if (id !== generation) return
  domainChallenges.set(result.id, result)
  // 同步 newDomain.value 的阶段状态，使后续读取反映本次处理结果
  newDomain.value = ''
  // 通过 ElMessageBox.alert 展示该操作的反馈信息
  ElMessageBox.alert(`${result.dns_name}\nTXT: ${result.verification_token}`, t('brand.verificationChallenge'))
  // 通过 load 完成 BrandEditor 此阶段的边界操作
  if (id === generation) await loadLists(id)
}

/** 处理 showVerification 相关的页面状态与交互。 */
async function showVerification(row) {
  // 域名验证会发起新的外部验证动作。
  if (!await licenseGate.ensure('branding.customization')) return ElMessage.warning(licenseGate.reason('branding.customization'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const id = generation
  const challenge = domainChallenges.get(row.id)
  // 根据当前状态选择对应的界面或交互分支。
  if (!challenge) {
    // 通过 ElMessageBox.alert 展示该操作的反馈信息
    await ElMessageBox.alert(t('brand.challengeUnavailable'), t('brand.verificationChallenge'))
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const { value: proof } = await ElMessageBox.prompt(
    `${challenge.dns_name}\nTXT: ${challenge.verification_token}\n${t('brand.verifierProofHint')}`,
    t('brand.verificationChallenge'),
    { inputPlaceholder: 'verifier_proof' }
  )
  // 通过 branding.verifyDomain 完成 BrandEditor 此阶段的边界操作
  if (id !== generation) return
  await branding.verifyDomain(domainEnterpriseId.value, row.id, {
    verification_token: challenge.verification_token,
    verifier_proof: proof,
    comment: t('brand.audit.verifyDomain')
  })
  // 通过 load 完成 BrandEditor 此阶段的边界操作
  if (id === generation) await loadLists(id)
}

/** 处理 removeDomain 相关的页面状态与交互。 */
async function removeDomain(row) {
  // 通过 branding.deleteDomain 完成 BrandEditor 此阶段的边界操作
  const id = generation
  await branding.deleteDomain(domainEnterpriseId.value, row.id)
  // 通过 load 完成 BrandEditor 此阶段的边界操作
  if (id === generation) await loadLists(id)
}

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => [props.scope, props.enterpriseId], load, { flush: 'sync' })
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => { await licenseGate.refresh(); await load() })
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.brand-editor { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 18px; }
/* 将下列呈现约束限定到 .brand-header，避免影响其他区域 */
.brand-header { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-content: space-between; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; }
/* 将下列呈现约束限定到 .brand-header p，避免影响其他区域 */
.brand-header p { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 4px 0 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; }
/* 将下列呈现约束限定到 .brand-form，避免影响其他区域 */
.brand-form { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 0 16px; }
/* 将下列呈现约束限定到 .license-editor，避免影响其他区域 */
.license-editor { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 0; }
/* 将下列呈现约束限定到 .asset-grid，避免影响其他区域 */
.asset-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(3, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 8px 0 18px; }
/* 将下列呈现约束限定到 .asset-box，避免影响其他区域 */
.asset-box { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 12px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color, #dcdfe6); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 8px; }
/* 将下列呈现约束限定到 .asset-box img，避免影响其他区域 */
.asset-box img { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 110px; /* 固定此区域的 object-fit 呈现规则，保持组件样式契约一致 */ object-fit: contain; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: #f5f7fa; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 6px; }
/* 将下列呈现约束限定到 .asset-box img.login_background，避免影响其他区域 */
.asset-box img.login_background { /* 固定此区域的 object-fit 呈现规则，保持组件样式契约一致 */ object-fit: cover; }
/* 将下列呈现约束限定到 .asset-box small，避免影响其他区域 */
.asset-box small { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .brand-preview，避免影响其他区域 */
.brand-preview { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 230px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 220px 1fr; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow: hidden; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 10px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: #eef2f8 center/cover; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: #fff; }
/* 将下列呈现约束限定到 .preview-sidebar，避免影响其他区域 */
.preview-sidebar { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 22px 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--preview-secondary); /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: flex-start; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 700; }
/* 将下列呈现约束限定到 .preview-sidebar img，避免影响其他区域 */
.preview-sidebar img { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 34px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 34px; /* 固定此区域的 object-fit 呈现规则，保持组件样式契约一致 */ object-fit: contain; }
/* 将下列呈现约束限定到 .preview-login，避免影响其他区域 */
.preview-login { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: auto; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 280px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 28px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ text-align: center; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: rgba(255,255,255,.94); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: #263248; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 12px; }
/* 将下列呈现约束限定到 .preview-login button，避免影响其他区域 */
.preview-login button { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 10px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: white; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--preview-primary); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 6px; }
/* 将下列呈现约束限定到 .editor-actions，避免影响其他区域 */
.editor-actions { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 18px 0; }
/* 将下列呈现约束限定到 .version-table，避免影响其他区域 */
.version-table { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 12px; }
/* 将下列呈现约束限定到 .domain-section，避免影响其他区域 */
.domain-section { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
/* 将下列呈现约束限定到 .domain-create，避免影响其他区域 */
.domain-create { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 10px; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 900px) { /* 将下列呈现约束限定到 .brand-form, .asset-grid，避免影响其他区域 */ .brand-form, .asset-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } /* 将下列呈现约束限定到 .brand-preview，避免影响其他区域 */ .brand-preview { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; } /* 将下列呈现约束限定到 .preview-sidebar，避免影响其他区域 */ .preview-sidebar { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 70px; } }
</style>

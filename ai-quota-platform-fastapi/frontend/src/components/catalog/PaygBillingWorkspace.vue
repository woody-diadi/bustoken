<template>
  <!-- Catalog, supplier policy and simulation share one persistent enterprise/provider context. -->
  <section v-loading="busy" class="billing-workspace">
    <!-- 错误与公式保持可见，失败后用户可继续修正当前草稿。 -->
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <!-- 用 section 组织此区域的内容层级与展示边界；在 lastImport 时显示 --><section v-if="lastImport" class="change-review" data-testid="latest-price-changes"><!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ p('latestDraftChanges') }} · #{{ lastImport.catalog_id ?? '—' }}</h3><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('draftNotPublished') }}</p><!-- 用 PriceImportChanges 组织此区域的内容层级与展示边界 --><PriceImportChanges :items="lastImport.items || []" /></section>
    <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border data-testid="publication-results">
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('catalogState')">{{ selectedCatalog ? `${p(selectedCatalog.status)} · v${selectedCatalog.version_no}` : '—' }}<!-- 用 p 组织此区域的内容层级与展示边界；在 publication.catalog 时显示 --><p v-if="publication.catalog">{{ publication.catalog }}</p></el-descriptions-item>
      <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="p('ruleState')">{{ selectedRule ? `${p(selectedRule.status)} · v${selectedRule.version_no}` : '—' }}<!-- 用 p 组织此区域的内容层级与展示边界；在 publication.rule 时显示 --><p v-if="publication.rule">{{ publication.rule }}</p></el-descriptions-item>
    </el-descriptions>
    <!-- 默认一次提交当前两项草稿，单项入口仍明确保留。 -->
    <el-alert :title="p('publicationScope')" :description="p('jointPublicationHelp')" type="warning" :closable="false" />
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="workspace-toolbar">
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" data-testid="publish-changes" :disabled="!canPublish || busy || (!catalogDraft && !ruleDraft) || (ruleDraft && ruleDirty)" @click="preparePublication()">{{ p('publishChanges') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canPublish || busy || !catalogDraft" @click="publishCatalog">{{ p('publishCatalog') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canPublish || busy || !ruleDraft || ruleDirty" @click="publishRule">{{ p('publishRule') }}</el-button>
    </div>
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('formula')" :description="p('snapshotHelp')" type="info" :closable="false" />
    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="workspace-toolbar">
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="load">{{ t('common.refresh') }}</el-button>
      <!-- 管理员在当前面板补齐模型和折算依赖，普通用户不展示全局维护入口。 -->

      <el-button v-if="auth.isAdmin" @click="conversionOpen = true">{{ p('conversion') }}</el-button>
      <!-- 用 span 组织此区域的内容层级与展示边界；在 settings 时显示 --><span v-if="settings">{{ p('automaticConversion') }} · 1 QUOTA-EQ = 1 {{ settings.quota_eq_currency }}</span>
    </div>
    <!-- 用 p 组织此区域的内容层级与展示边界；在 providerId 时显示 --><p v-if="providerId" class="pricing-scope" data-testid="pricing-scope">{{ p('scopeSummary', { enterprise: enterpriseId, provider: providerId === initialProviderId ? initialProviderName || providerId : providerId, account: accountId ? (accountId === initialAccountId ? initialAccountName || accountId : accountId) : p('scopeProvider') }) }}</p>
    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 step --><el-tabs v-model="step">
      <!-- 原价编辑和导入只作用于草稿，已发布版本通过复制新版本维护。 -->
      <el-tab-pane :label="p('originals')" name="originals">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="workspace-toolbar">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 catalogId；处理 change 事件 --><el-select :disabled="busy" v-model="catalogId" :placeholder="p('chooseCatalog')" @change="() => run(loadPrices)">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in catalogs 重复渲染 --><el-option v-for="item in catalogs" :key="item.id" :value="item.id" :label="`${item.name} · v${item.version_no} · ${t('payg.' + item.status)}`" />
          </el-select>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canDraft" @click="createCatalog">{{ p('newCatalogDraft') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canDraft" @click="modelsDevOpen = true">{{ p('modelsDev') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canDraft" @click="importOpen = true">{{ p('importJson') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!canDraft || selectedCatalog?.status === 'retired'" @click="openPrice()">{{ p('editOriginal') }}</el-button>
        </div>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('catalogHelp') }}</p>
        <!-- 价格表展示原币种与分母，不要求操作者先换算内部额度单价。 -->
        <el-table :data="prices" border>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="model_code" :label="p('model')" min-width="180" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="service_tier" :label="t('workspace.tier')" width="100" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.dimension')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('workspace.dimensions.' + row.usage_dimension) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="price_amount" :label="p('price')" min-width="130" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="currency" :label="p('currency')" width="90" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="unit_size" :label="p('unitSize')" min-width="120" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link :disabled="!canDraft || selectedCatalog?.status === 'retired'" @click="openPrice(row)">{{ t('common.edit') }}</el-button></template></el-table-column>
        </el-table>
        <!-- 服务端分页只切换价格页，不改变目录或供应商选择。 -->
        <AppPagination v-model:page="pricePage" v-model:page-size="pricePageSize" :total="priceTotal" @change="() => run(loadPrices)" />
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="step = 'supplier'">{{ p('nextSupplier') }}</el-button>
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="p('supplier')" name="supplier">
        <!-- 供应商倍率与账号覆盖共用上下文；异步保存期间显式禁用远程选择，避免旧规则回填已切换的作用域。 -->
        <el-form label-position="top" :disabled="busy">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.provider')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 providerId；处理 change 事件 --><LazyRemoteSelect :disabled="busy" v-model="providerId" :key="enterpriseId" :load-options="providerLookup" :selected-options="initialProviderName && initialProviderId ? [{ value: initialProviderId, label: initialProviderName }] : []" @change="changeProvider" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('accountOverride')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountId；处理 change 事件 --><LazyRemoteSelect v-model="accountId" :key="`${enterpriseId}:${providerId}`" :disabled="busy || !providerId" :load-options="accountLookup" :selected-options="providerId === initialProviderId && initialScope === 'account_contract' && accountId === initialAccountId && initialAccountId && initialAccountName ? [{ value: initialAccountId, label: initialAccountName }] : []" :placeholder="p('scopeProvider')" @change="changeScope" /></el-form-item>

          </div>
          <!-- 用 PricingRuleEditor 组织此区域的内容层级与展示边界 --><PricingRuleEditor :value="ruleForm" :account-scope="Boolean(accountId)" :disabled="busy || !canDraft" />
        </el-form>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="workspace-toolbar">
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!canDraft || !providerId" @click="saveRule">{{ p('saveRuleDraft') }}</el-button>
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 ruleId；处理 change 事件 --><el-select :disabled="busy" v-model="ruleId" clearable :placeholder="p('chooseRule')" @change="openRule"><!-- 向所属选择控件声明一个可选值及其展示内容；按 row in scopeRules 重复渲染 --><el-option v-for="row in scopeRules" :key="row.id" :value="row.id" :label="`v${row.version_no} · ${t('payg.' + row.status)} · × ${row.upstream_billing_multiplier}`" /></el-select>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!ruleId" @click="step = 'preview'">{{ p('nextPreview') }}</el-button>
        </div>
      </el-tab-pane>
      <!-- 试算引用选定目录与已保存规则，表单未保存时禁止发布旧值。 -->
      <el-tab-pane :label="p('previewPublish')" name="preview">
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('publishHelp')" type="info" :closable="false" />
        <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !ruleId 时显示 --><el-empty v-if="!ruleId" :description="p('chooseRule')"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="step = 'supplier'">{{ p('supplier') }}</el-button></el-empty>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
          <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('previewContext', { catalog: selectedCatalog?.version_no || '—', rule: selectedRule?.version_no || '—' }) }}</p>
          <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('model')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 simulation.collection_id --><LazyRemoteSelect v-model="simulation.collection_id" :load-options="modelLookup" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.tier')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 simulation.service_tier --><el-select v-model="simulation.service_tier"><!-- 向所属选择控件声明一个可选值及其展示内容；按 tier in tiers 重复渲染 --><el-option v-for="tier in tiers" :key="tier" :value="tier" /></el-select></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('admissionTime')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 simulation.occurred_at --><el-date-picker v-model="simulation.occurred_at" type="datetime" :clearable="false" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 dimension in dimensions 重复渲染 --><el-form-item v-for="dimension in dimensions" :key="dimension" :label="t('workspace.dimensions.' + dimension)"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 simulation.quantities[dimension] --><el-input v-model="simulation.quantities[dimension]" inputmode="decimal" /></el-form-item>
          </el-form>
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 ruleDirty 时显示 --><el-alert v-if="ruleDirty" :title="p('saveChangesFirst')" type="warning" :closable="false" />
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 auth.isEnterpriseOwner 时显示；处理 click 事件 --><el-button v-if="auth.isEnterpriseOwner" :disabled="!providerId || busy" @click="openPolicy">{{ p('openTierPolicy') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="auth.isAdmin || !simulation.collection_id || ruleDirty" @click="simulate">{{ p('simulate') }}</el-button>
          <!-- 同时展示原价基线、命中时段、倍率与额度，便于逐项核对公式。 -->
          <PricingRuleReview v-if="selectedRule?.status === 'draft'" :before="publishedScopeRule" :after="selectedRule" />
          <!-- 用 PriceExplanation 组织此区域的内容层级与展示边界；在 result 时显示 --><PriceExplanation v-if="result" :valuation="result" :account-id="accountId" />
        </template>
      </el-tab-pane>
    </el-tabs>

    <!-- 服务端预览绑定价格内容和版本；确认只提交这一份快照，失败后必须重新预览。 -->
    <el-dialog v-model="publicationOpen" :title="p('confirmPublication')" width="min(700px, 95vw)" :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy">
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 publicationPreview 时显示 --><template v-if="publicationPreview">
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('atomicPublication')" type="warning" :closable="false" />
        <!-- 用 ul 组织此区域的内容层级与展示边界 --><ul data-testid="publication-selection">
          <!-- 用 li 组织此区域的内容层级与展示边界；在 publicationPreview.catalog 时显示 --><li v-if="publicationPreview.catalog">{{ p('catalogPublicationItem', { version: publicationPreview.catalog.version_no, enterprise: enterpriseId }) }}</li>
          <!-- 用 li 组织此区域的内容层级与展示边界；在 publicationPreview.rule 时显示 --><li v-if="publicationPreview.rule">{{ p('rulePublicationItem', { version: publicationPreview.rule.version_no }) }} {{ p('scopeSummary', { enterprise: enterpriseId, provider: providerId === initialProviderId ? initialProviderName || providerId : providerId, account: accountId ? (accountId === initialAccountId ? initialAccountName || accountId : accountId) : p('scopeProvider') }) }}</li>
        </ul>
        <!-- 用 PricingRuleReview 组织此区域的内容层级与展示边界；在 publicationPreview.rule 时显示 --><PricingRuleReview v-if="publicationPreview.rule" :before="publicationPreview.current_rule" :after="publicationPreview.rule" />
      </template>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="busy" @click="publicationOpen = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="busy" :disabled="!publicationPreview" @click="confirmPublication">{{ p('confirmPublication') }}</el-button></template>
    </el-dialog>

    <!-- Manual editing shares the JSON merge operation, so zero and untouched dimensions have identical semantics. -->
    <el-dialog v-model="priceOpen" :title="p('editOriginal')" width="min(850px, 95vw)">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" :disabled="busy">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('model')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 priceForm.modelId；处理 change 事件 --><LazyRemoteSelect :disabled="busy" v-model="priceForm.modelId" :load-options="modelLookup" :selected-options="selectedModelOptions" @change="() => run(loadPriceEditor)" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('workspace.tier')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 priceForm.tier；处理 change 事件 --><el-select v-model="priceForm.tier" @change="() => run(loadPriceEditor)"><!-- 向所属选择控件声明一个可选值及其展示内容；按 tier in priceTiers 重复渲染 --><el-option v-for="tier in priceTiers" :key="tier" :value="tier" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="p('currency')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 priceForm.currency --><el-select v-model="priceForm.currency"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="CNY" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="USD" /></el-select></el-form-item>
        </div>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !priceForm.rows.length 时显示 --><el-alert v-if="!priceForm.rows.length" :title="p('profileRequired')" type="warning" :closable="false" />
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="priceForm.rows"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('workspace.dimension')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t('workspace.dimensions.' + row.dimension) }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('price')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.price --><el-input v-model="row.price" inputmode="decimal" /></template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="p('unitSize')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.unit_size --><el-input v-model="row.unit_size" inputmode="decimal" /></template></el-table-column></el-table>
      </el-form>
      <!-- 用 PriceImportChanges 组织此区域的内容层级与展示边界；在 pricePreview 时显示 --><PriceImportChanges v-if="pricePreview" :items="pricePreview.items || []" />
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('autoDraftHelp') }}</p>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="priceOpen = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="busy" :disabled="busy || !priceForm.modelId || !priceForm.rows.length" @click="savePrice">{{ p(pricePreview ? 'saveOriginal' : 'previewImport') }}</el-button></template>
    </el-dialog>
    <!-- 导入先查看逐项差异；文本修改后预览失效，应用时后端仍重新校验。 -->
    <el-dialog v-model="importOpen" :title="p('importJson')" width="min(850px, 95vw)">
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 error 时显示 --><el-alert v-if="error" :title="error" type="error" :closable="false" /><!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ p('importHelp') }}</p>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('template')" :description="p('templateHelp')" type="info" :closable="false" />
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="workspace-toolbar"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 templateVariant --><el-select v-model="templateVariant" :aria-label="p('template')"><!-- 向所属选择控件声明一个可选值及其展示内容；按 variant in ['Base', 'Fast', 'Cache'] 重复渲染 --><el-option v-for="variant in ['Base', 'Fast', 'Cache']" :key="variant" :value="variant" :label="p('template' + variant)" /></el-select><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="copyTemplate">{{ p('copyTemplate') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="downloadTemplate">{{ p('downloadTemplate') }}</el-button></div>
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑 --><el-input :model-value="templateText" type="textarea" :rows="9" readonly :aria-label="p('template')" />
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="workspace-toolbar"><!-- 在此边界接收用户输入，并保持声明的表单属性；处理 change 事件 --><input type="file" accept=".json,application/json" :aria-label="p('importJson')" @change="readFile" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="sample">{{ p('example') }}</el-button></div>
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 jsonText；处理 input 事件 --><el-input v-model="jsonText" :disabled="busy" type="textarea" :rows="12" :aria-label="p('jsonText')" @input="importResult = null" />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 importResult 时显示 --><el-alert v-if="importResult" :title="p('importCounts', importResult)" type="success" :closable="false" /><!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；按 warning in importResult?.warnings || [] 重复渲染 --><el-alert v-for="warning in importResult?.warnings || []" :key="warning" :title="warning" type="warning" :closable="false" /><!-- 用 PriceImportChanges 组织此区域的内容层级与展示边界；在 importResult 时显示 --><PriceImportChanges v-if="importResult" :items="importResult.items || []" />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :loading="busy" @click="previewImport">{{ p('previewImport') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="busy" :disabled="!importResult" @click="applyImport">{{ p('applyImport') }}</el-button></template>
    </el-dialog>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 modelsDevOpen --><el-dialog v-model="modelsDevOpen" :title="p('modelsDev')" width="min(1200px, 97vw)">
      <!-- 用 ModelsDevImport 组织此区域的内容层级与展示边界；在 modelsDevMounted 时显示；处理 imported 事件 --><ModelsDevImport v-if="modelsDevMounted" :active="modelsDevOpen" :session-key="auth.user?.id ? `${auth.user.id}:${enterpriseId}` : ''" :key="enterpriseId" :enterprise-id="enterpriseId" :catalog-id="catalogId" :catalog-status="selectedCatalog?.status" :can-draft="canDraft" :can-manage-metadata="false" @imported="onModelsImported" />
    </el-dialog>
    <!-- Administrative dependencies open in place and return to the same selected catalog/provider. -->

    <el-dialog v-if="auth.isAdmin" v-model="conversionOpen" width="90%" destroy-on-close :title="p('conversion')" @closed="load"><!-- 用 ConversionPanel 组织此区域的内容层级与展示边界 --><ConversionPanel /></el-dialog>
  </section>
</template>

<script setup>
// Every tab shares these IDs; switching steps does not discard edits or require finding the same entity again.
import { computed, defineAsyncComponent, onBeforeUnmount, reactive, ref, watch } from 'vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/rates 的正式接口，避免在本模块复制其实现
import { rates as api } from '../../api/rates'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import { toUtcIsoString } from '../../api/client'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage } from '../../utils/errors'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 复用 ../common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../common/AppPagination.vue'
// 复用 ./PricingRuleEditor.vue 的正式接口，避免在本模块复制其实现
import PricingRuleEditor from './PricingRuleEditor.vue'
// 复用 ./PricingRuleReview.vue 的正式接口，避免在本模块复制其实现
import PricingRuleReview from './PricingRuleReview.vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 ./PriceImportChanges.vue 的正式接口，避免在本模块复制其实现
import PriceImportChanges from './PriceImportChanges.vue'
// 复用 ./ModelsDevImport.vue 的正式接口，避免在本模块复制其实现
import ModelsDevImport from './ModelsDevImport.vue'
// 复用 ./PriceExplanation.vue 的正式接口，避免在本模块复制其实现
import PriceExplanation from './PriceExplanation.vue'
// 依赖面板按需加载，关闭后继续同一目录和供应商配置。
const ConversionPanel = defineAsyncComponent(() => import('../../views/platform/QuotaEqValuation.vue'))
// 企业和动作权限由外层授权页面传入，供应商入口可携带初始选择。
const props = defineProps({ enterpriseId: { type: Number, required: true }, canDraft: Boolean, canPublish: Boolean, initialProviderId: { type: Number, default: null }, initialProviderName: { type: String, default: '' }, initialAccountId: { type: Number, default: null }, initialAccountName: { type: String, default: '' }, initialScope: { type: String, default: 'provider_default' }, initialTab: { type: String, default: 'originals' }, initialModelCode: { type: String, default: '' }, initialTier: { type: String, default: 'default' } })
// 声明组件可向父级发送的事件，集中表达跨组件副作用
const emit = defineEmits(['published'])
// 经 useRouter 准备 router，供后续状态判断或输出复用
const router = useRouter()
// Ignore late API completions after the enterprise changes or the panel closes.
let contextEpoch = 0
// 定义 StaleContext，封装该类型的数据与行为
class StaleContext extends Error {}
// 经 Object.fromEntries 准备 rates，供后续状态判断或输出复用
const rates = Object.fromEntries(Object.entries(api).map(([name, invoke]) => [name, async (...args) => {
  // 捕获发起时的企业代次，回包必须仍属于当前上下文才能回填。
  const epoch = contextEpoch
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { const value = await invoke(...args); if (epoch !== contextEpoch) throw new StaleContext(); return value }
  // 旧上下文的错误也转换为过期响应，不能污染新企业的提示。
  catch (error) { if (epoch !== contextEpoch) throw new StaleContext(); throw error }
}]))
// 关闭面板立即使在途响应失效，避免异步写回已卸载组件。
onBeforeUnmount(() => { contextEpoch += 1 })
// 文案和管理员入口复用当前会话，避免计费页自建权限状态。
const auth = useAuthStore(), { t } = useI18n(), p = (key, args) => t(`payg.${key}`, args)
// 页签和请求状态在整个工作区共享，跨步骤保留编辑上下文。
const initialAccount = () => props.initialScope === 'account_contract' && props.initialProviderId ? props.initialAccountId || null : null
// 为 initialStep 固定可复用的处理边界，调用时再执行函数体
const initialStep = () => ['originals', 'supplier', 'preview'].includes(props.initialTab) ? props.initialTab : 'originals'
// 将 step 纳入响应式状态，使界面跟随其变化更新；将 busy 纳入响应式状态，使界面跟随其变化更新；将 error 纳入响应式状态，使界面跟随其变化更新；将 settings 纳入响应式状态，使界面跟随其变化更新
const step = ref(initialStep()), busy = ref(false), error = ref(''), settings = ref(null)
// 价格分页独立于倍率规则，刷新目录时可以保留当前选择。
const catalogs = ref([]), catalogId = ref(null), prices = ref([]), pricePage = ref(1), pricePageSize = ref(20), priceTotal = ref(0)
// 供应商与账号共同决定倍率作用域，规则 ID 不能脱离这组身份使用。
const providerId = ref(props.initialProviderId), accountId = ref(initialAccount()), rules = ref([]), ruleId = ref(null)
// 倍率保持十进制文本，空日历表示不启用峰谷调节。
const ruleForm = reactive({ upstream_billing_multiplier: '1', tier_pricing: {}, payg_schedule: { timezone: 'UTC', models: [] } })
// 弹窗、JSON 原文与编辑草稿只存在组件内存，不绑定或保存原文件。
const modelsDevOpen = ref(false), modelsDevMounted = ref(false), templateVariant = ref('Base')
// 将 conversionOpen 纳入响应式状态，使界面跟随其变化更新；将 priceOpen 纳入响应式状态，使界面跟随其变化更新；将 importOpen 纳入响应式状态，使界面跟随其变化更新
const conversionOpen = ref(false), priceOpen = ref(false), importOpen = ref(false)
// 将 lastImport 纳入响应式状态，使界面跟随其变化更新；将 pricePreview 纳入响应式状态，使界面跟随其变化更新；将 publication 纳入响应式状态，使界面跟随其变化更新
const lastImport = ref(null), pricePreview = ref(null), publication = reactive({ catalog: '', rule: '' })
// 切换目录或规则范围后清除上一组发布回执，不能把其他范围的成功展示为当前结果。
watch([catalogId, ruleId, providerId, accountId], () => { publication.catalog = ''; publication.rule = '' }, { flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(modelsDevOpen, open => { if (open) modelsDevMounted.value = true })
// 将 jsonText 纳入响应式状态，使界面跟随其变化更新；将 importResult 纳入响应式状态，使界面跟随其变化更新；将 result 纳入响应式状态，使界面跟随其变化更新；将 modelCache 纳入响应式状态，使界…
const jsonText = ref(''), importResult = ref(null), result = ref(null), modelCache = reactive(new Map())
// 手工价格与试算共用规范档位及用量维度，输入不经浮点转换。
const priceForm = reactive({ modelId: null, tier: 'default', currency: 'USD', rows: [] })
// 固定 dimensions 的成员与顺序，使后续处理有明确输入范围
const dimensions = ['input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_creation_tokens', 'reasoning_tokens', 'image', 'audio_second']
// 原价文档只接受既有三档；Flex/Ultrafast 通过倍率试算，不能向导入接口发送不支持的档位。
const priceTiers = ['default', 'priority', 'batch']
// 固定 tiers 的成员与顺序，使后续处理有明确输入范围
const tiers = ['default', 'priority', 'flex', 'ultrafast', 'batch']
// 将 simulation 纳入响应式状态，使界面跟随其变化更新
const simulation = reactive({ collection_id: null, service_tier: 'default', occurred_at: new Date(), quantities: Object.fromEntries(dimensions.map(key => [key, '0'])) })
// 按钮状态从当前列表投影，避免另存发布状态而与服务端回包脱节。
const selectedCatalog = computed(() => catalogs.value.find(row => row.id === catalogId.value))
// 从响应式依赖派生 selectedRule，避免维护另一份可漂移状态
const selectedRule = computed(() => rules.value.find(row => row.id === ruleId.value))
// 发布选择由已保存草稿决定；未保存的表单不能进入共同事务。
const catalogDraft = computed(() => selectedCatalog.value?.status === 'draft')
// 从响应式依赖派生 ruleDraft，避免维护另一份可漂移状态
const ruleDraft = computed(() => selectedRule.value?.status === 'draft')
// 将 publicationOpen 纳入响应式状态，使界面跟随其变化更新；将 publicationPreview 纳入响应式状态，使界面跟随其变化更新；将 publicationRequest 纳入响应式状态，使界面跟随其变化更新
const publicationOpen = ref(false), publicationPreview = ref(null), publicationRequest = ref(null)
// 任一上下文或草稿内容变化立即撤销发布确认，避免旧弹窗授权新的版本。
watch(() => JSON.stringify([props.enterpriseId, providerId.value, accountId.value, selectedCatalog.value, selectedRule.value, ruleForm]), () => { publicationOpen.value = false; publicationPreview.value = null }, { flush: 'sync' })
// 从响应式依赖派生 publishedScopeRule，避免维护另一份可漂移状态
const publishedScopeRule = computed(() => scopeRules.value.find(row => row.status === 'published'))

// An edited form must be saved before its persisted version can be simulated or published.
const ruleDirty = computed(() => selectedRule.value && (ruleForm.upstream_billing_multiplier !== selectedRule.value.upstream_billing_multiplier || JSON.stringify(ruleForm.tier_pricing) !== JSON.stringify(selectedRule.value.tier_pricing || {}) || JSON.stringify(ruleForm.payg_schedule) !== JSON.stringify(selectedRule.value.payg_schedule || { timezone: 'UTC', models: [] })))
// 仅展示本供应商/账号的普通按量规则，订阅配置不进入此编辑器。
const scopeRules = computed(() => rules.value.filter(row => row.pricing_mode === 'payg' && row.provider_id === providerId.value && row.provider_account_id === accountId.value))
// 从响应式依赖派生 selectedModelOptions，避免维护另一份可漂移状态
const selectedModelOptions = computed(() => modelCache.has(priceForm.modelId) ? [modelCache.get(priceForm.modelId)] : [])
// 远程查询携带企业和供应商条件，未选择供应商时不请求账号列表。
const providerLookup = createLookupLoader('providers', () => ({ enterprise_id: props.enterpriseId }))
// 经 createLookupLoader 准备 scopedAccounts，供后续状态判断或输出复用
const scopedAccounts = createLookupLoader('providerAccounts', () => ({ enterprise_id: props.enterpriseId, provider_id: providerId.value }))
// 为 accountLookup 固定可复用的处理边界，调用时再执行函数体
const accountLookup = query => providerId.value ? scopedAccounts(query) : Promise.resolve({ items: [], total: 0 })
// 经 createLookupLoader 准备 baseModelLookup，供后续状态判断或输出复用
const baseModelLookup = createLookupLoader('modelCollections', () => ({ enterprise_id: props.enterpriseId }))
// 缓存已选模型的可读标签，分页搜索后仍能保存正在编辑的模型。
async function modelLookup(query) { const response = await baseModelLookup(query); response.items.forEach(row => modelCache.set(row.value, row)); return response }
// Use one operation guard and visible error channel; failed publication keeps the editable draft open.
async function run(action) {
  // 写操作串行化，重复点击不能重复创建草稿或重复发布。
  if (busy.value) return false
  // 保存 epoch 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
  const epoch = contextEpoch
  // 同步 busy.value 的阶段状态，使后续读取反映本次处理结果
  busy.value = true; error.value = ''
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { await action(); return epoch === contextEpoch }
  // 业务失败展示统一错误并保留表单；过期上下文错误不向新企业提示。
  catch (exception) { if (!(exception instanceof StaleContext)) { error.value = errorMessage(exception, p('failed')); ElMessage.error(error.value) }; return false }
  // 仅当前代次释放忙碌状态，旧请求结束不能解除新请求的操作锁。
  finally { if (epoch === contextEpoch) busy.value = false }
}
// 整页刷新另有序号，防止同企业的较早刷新覆盖较新列表。
let generation = 0
// 定义异步函数 load，接收 无显式参数
async function load() {
  // 重新读取目标目录前撤销旧差异确认；刷新失败也不能以旧差异授权新写入。
  importResult.value = null
  // 保存 current 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 owner 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
  const current = ++generation, owner = props.enterpriseId
  // 通过 run 完成 PaygBillingWorkspace 此阶段的边界操作
  await run(async () => {
    // 目录和折算设置独立读取，回填前检查本次刷新是否仍有效。
    const [catalogPage, policy] = await Promise.all([rates.rateCatalogs(owner, { per_page: 200 }), rates.quotaEqSettings()])
    // 根据 current、generation 区分处理路径，只推进当前适用的逻辑
    if (current !== generation) return
    // 同步 catalogs.value 的阶段状态，使后续读取反映本次处理结果
    catalogs.value = catalogPage.items; settings.value = policy
    // 尽量保留原选择；原版本消失时先继续草稿，再选当前发布目录。
    if (!catalogs.value.some(row => row.id === catalogId.value)) catalogId.value = catalogs.value.find(row => row.status === 'published')?.id || catalogs.value.find(row => row.status === 'draft')?.id || null
    // 目录确定后再并行加载价格和供应商规则，三个步骤引用同一上下文。
    await Promise.all([loadPrices(), loadRules()])
    // Initial entry restores the current scoped rule without requiring another selection.
    if (!ruleId.value) selectScope()
  })
}
// 定义异步函数 loadPrices，接收 无显式参数
async function loadPrices() {
  // 无目录时清空表格和总数，避免显示上一次选择的原价。
  if (!catalogId.value) { prices.value = []; priceTotal.value = 0; return }
  // 保存 owner 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 id 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 pageNumber 的阶段状态，…
  const owner = props.enterpriseId, id = catalogId.value, pageNumber = pricePage.value, pageSize = pricePageSize.value
  // 请求捕获页码、目录和企业，返回时仍全部一致才允许显示。
  const page = await rates.catalogRates(owner, id, { page: pricePage.value, per_page: pricePageSize.value })
  // 根据 owner、props、enterpriseId、id、catalogId 区分处理路径，只推进当前适用的逻辑
  if (owner !== props.enterpriseId || id !== catalogId.value || pageNumber !== pricePage.value || pageSize !== pricePageSize.value) return
  // 同步 prices.value 的阶段状态，使后续读取反映本次处理结果
  prices.value = page.items; priceTotal.value = page.total
}
// 复制完整当前目录为新草稿并回到第一页，未涉及价格由后端保留。
async function createCatalog() { await run(async () => { const row = await rates.createRateCatalog(props.enterpriseId, { name: p('catalogName') }); catalogs.value.unshift(row); catalogId.value = row.id; pricePage.value = 1; await loadPrices() }) }
// 单项发布仍经过同一预览确认和服务端事务入口。
async function publishCatalog() { await preparePublication('catalog') }
// The file is only held in component memory; previews and saves transmit parsed structured values.
// 4 MiB 与接口输入上限一致；新文件读入后立即撤销此前预览。
async function readFile(event) { await run(async () => { const file = event.target.files?.[0]; if (!file) return; if (file.size > 4 * 1024 * 1024) throw new Error(p('fileTooLarge')); jsonText.value = await file.text(); importResult.value = null }) }
// 示例使用十进制文本与百万 Token 分母，仅填入编辑框供修改。
const templateText = computed(() => {
  // 固定 base 的成员与顺序，使后续处理有明确输入范围
  const base = { model: modelCache.get(priceForm.modelId)?.code || 'collection-code', service_tier: 'default', currency: 'USD', prices: { input_tokens: { price: '2', unit_size: '1000000' }, output_tokens: { price: '8', unit_size: '1000000' } } }
  // 根据 templateVariant、value 区分处理路径，只推进当前适用的逻辑
  if (templateVariant.value === 'Cache') Object.assign(base.prices, { cache_read_tokens: { price: '0.2', unit_size: '1000000' }, cache_creation_tokens: { price: '2.5', unit_size: '1000000' } })
  // 固定 models 的成员与顺序，使后续处理有明确输入范围
  const models = [base]
  // 根据 templateVariant、value 区分处理路径，只推进当前适用的逻辑
  if (templateVariant.value === 'Fast') models.push({ ...base, service_tier: 'priority', prices: { input_tokens: { price: '4', unit_size: '1000000' }, output_tokens: { price: '16', unit_size: '1000000' } } })
  // 将 JSON、stringify、format_version、models 交还调用方，结束本次处理路径
  return JSON.stringify({ format_version: 1, models }, null, 2)
})
// 定义异步函数 sample，接收 无显式参数
async function sample() { if (jsonText.value.trim()) { try { await ElMessageBox.confirm(p('replaceInput'), p('template'), { type: 'warning' }) } catch { return } }; jsonText.value = templateText.value }
// 定义异步函数 copyTemplate，接收 无显式参数
async function copyTemplate() { await run(async () => { await navigator.clipboard.writeText(templateText.value); ElMessage.success(p('templateCopied')) }) }
// 定义函数 downloadTemplate，接收 无显式参数
function downloadTemplate() { const url = URL.createObjectURL(new Blob([templateText.value], { type: 'application/json' })); const link = document.createElement('a'); link.href = url; link.download = 'model-prices.json'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 0) }
// 定义异步函数 onModelsImported，接收 receipt
async function onModelsImported(receipt) { lastImport.value = { catalog_id: receipt.catalog_id, items: receipt.items.flatMap(item => item.changes || []) }; catalogId.value = receipt.catalog_id; modelsDevOpen.value = false; await load(); ElMessage.success(p('reviewDraft')) }
// 弹窗重开、目标版本/状态变化都要求重新预览；原文保留，但迟到预览不能恢复旧确认。
let importGeneration = 0, priceEditorGeneration = 0
// 从响应式依赖派生 catalogIdentity，避免维护另一份可漂移状态
const catalogIdentity = computed(() => JSON.stringify([catalogId.value, selectedCatalog.value?.status, selectedCatalog.value?.version, selectedCatalog.value?.version_no]))
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch([jsonText, catalogIdentity, importOpen], () => { importGeneration++; importResult.value = null; result.value = null }, { flush: 'sync' })
// 目标变化立即清除旧行，并使在途画像结果失效；清空模型绝不能保留上一模型的可保存价格。
watch(() => JSON.stringify([priceForm, catalogIdentity.value, priceOpen.value]), () => { pricePreview.value = null }, { flush: 'sync' })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch([() => priceForm.modelId, () => priceForm.tier, catalogIdentity, priceOpen], () => { priceEditorGeneration++; priceForm.rows = [] }, { flush: 'sync' })
// 只有草稿可作为合并目标，选择发布目录时让后端复制完整新版本。
function importBody(preview) { return { catalog_id: selectedCatalog.value?.status === 'draft' ? catalogId.value : null, preview, document: JSON.parse(jsonText.value) } }
// 预览取得逐项差异与汇总，不关闭弹窗或切换正在维护的目录。
function checkedPreview(receipt) {
  const target = receipt?.target
  if (!target || target.catalog_id === undefined || target.version === undefined) {
    throw new Error(p('missingImportTarget'))
  }
  return receipt
}

async function previewImport() {
  await run(async () => {
    importResult.value = null
    const current = importGeneration
    const receipt = await rates.importCatalogPrices(props.enterpriseId, importBody(true))
    if (current === importGeneration) importResult.value = checkedPreview(receipt)
  })
}
// 仅应用成功才关闭弹窗并刷新目录；失败保留原文便于修正重试。
async function applyImport() { if (!importResult.value) return; const saved = await run(async () => { let receipt
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try { receipt = await rates.importCatalogPrices(props.enterpriseId, { ...importBody(false), expected_target: { ...importResult.value.target } }) }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  catch (failure) {
    // 目录已发布或版本冲突时旧差异不能继续授权应用；保留原文以便重新选目标并预览。
    if (failure?.response?.status === 409) importResult.value = null
    // 将此路径的失败交给调用方处理，避免按成功状态继续推进
    throw failure
  }
  // 同步 lastImport.value 的阶段状态，使后续读取反映本次处理结果
  lastImport.value = receipt; catalogId.value = receipt.catalog_id; importOpen.value = false; ElMessage.success(p('importCounts', receipt)) }); if (saved) await load() }
// 定义异步函数 openPrice，接收 row
async function openPrice(row) {
  // 切换目标先清除旧维度和档位，新增价格不能携带上一行的值。
  priceForm.rows = []; priceForm.modelId = row?.collection_id || null; priceForm.tier = row?.service_tier || 'default'
  // 现有价格直接补齐模型 code，不要求用户再次搜索才能保存。
  if (row) modelCache.set(row.collection_id, { value: row.collection_id, code: row.model_code, label: row.model_code })
  // 同步 priceOpen.value 的阶段状态，使后续读取反映本次处理结果
  priceOpen.value = true
  // 已有价格立即加载完整画像维度；新增条目等待操作者选择模型。
  if (row) await run(loadPriceEditor)
}
// 定义异步函数 loadPriceEditor，接收 无显式参数
async function loadPriceEditor() {
  // 未选择模型时不查询画像或价格，避免请求无归属的计价单位。
  if (!priceForm.modelId) return
  // 保存 id 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 tier 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 current 的阶段状态，供 Pa…
  const id = priceForm.modelId, tier = priceForm.tier, current = priceEditorGeneration
  // 同步 priceForm.rows 的阶段状态，使后续读取反映本次处理结果
  priceForm.rows = []
  // 保存 priceData 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
  const priceData = catalogId.value ? await rates.catalogRates(props.enterpriseId, catalogId.value, { collection_id: id, per_page: 200 }) : { items: [] }
  // 根据 current、priceEditorGeneration、id、priceForm、modelId 区分处理路径，只推进当前适用的逻辑
  if (current !== priceEditorGeneration || id !== priceForm.modelId || tier !== priceForm.tier) return
  // 经 priceData.items.filter 准备 existing，供后续状态判断或输出复用
  const existing = priceData.items.filter(row => row.service_tier === tier)
  // 同步 priceForm.currency 的阶段状态，使后续读取反映本次处理结果
  priceForm.currency = existing[0]?.currency || 'USD'
  // 同步 priceForm.rows 的阶段状态，使后续读取反映本次处理结果
  priceForm.rows = dimensions.map(dimension => { const old = existing.find(item => item.usage_dimension === dimension); return { dimension, price: old?.price_amount ?? '', unit_size: old?.unit_size || (dimension.endsWith('_tokens') ? '1000000' : '1') } })
}
// 手工维护复用 JSON 部分合并，空白维度不提交以保留未修改价格。
async function savePrice() {
  // 根据 props、canDraft、priceForm、modelId、rows 区分处理路径，只推进当前适用的逻辑
  if (!props.canDraft || !priceForm.modelId || !priceForm.rows.length || selectedCatalog.value?.status === 'retired') return
  // 通过 run 完成 PaygBillingWorkspace 此阶段的边界操作
  await run(async () => {
    // 固定 document 的成员与顺序，使后续处理有明确输入范围
    const document = { format_version: 1, models: [{ model: modelCache.get(priceForm.modelId)?.code, service_tier: priceForm.tier, currency: priceForm.currency, prices: Object.fromEntries(priceForm.rows.map(row => [row.dimension, { price: row.price === '' ? null : row.price, unit_size: row.unit_size }])) }] }
    // 固定 body 的成员与顺序，使后续处理有明确输入范围
    const body = { catalog_id: selectedCatalog.value?.status === 'draft' ? catalogId.value : null, document }
    // 根据 pricePreview、value 区分处理路径，只推进当前适用的逻辑
    if (!pricePreview.value) {
      // 经 JSON.stringify 准备 identity，供后续状态判断或输出复用
      const identity = JSON.stringify([priceForm, catalogIdentity.value, priceOpen.value])
      // 经 rates.importCatalogPrices 准备 receipt，供后续状态判断或输出复用
      const receipt = await rates.importCatalogPrices(props.enterpriseId, { ...body, preview: true })
      // 根据 identity、JSON、stringify、priceForm、catalogIdentity 区分处理路径，只推进当前适用的逻辑
      if (identity === JSON.stringify([priceForm, catalogIdentity.value, priceOpen.value])) pricePreview.value = checkedPreview(receipt)
      // 在此路径提前结束，避免继续执行后续不适用步骤
      return
    }
    // 预留 receipt 的阶段状态，由实际命中的处理路径决定其内容
    let receipt
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try { receipt = await rates.importCatalogPrices(props.enterpriseId, { ...body, preview: false, expected_target: { ...pricePreview.value.target } }) }
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    catch (failure) { if (failure?.response?.status === 409) pricePreview.value = null; throw failure }
    // 同步 lastImport.value 的阶段状态，使后续读取反映本次处理结果
    lastImport.value = receipt; catalogId.value = receipt.catalog_id; priceOpen.value = false; importResult.value = null; result.value = null
    // 经 rates.rateCatalogs 准备 page，供后续状态判断或输出复用
    const page = await rates.rateCatalogs(props.enterpriseId, { per_page: 200 }); catalogs.value = page.items
    // 通过 loadPrices 完成 PaygBillingWorkspace 此阶段的边界操作
    await loadPrices()
  })
}
// 定义异步函数 loadRules，接收 无显式参数
async function loadRules() {
  // 未选择供应商时清空规则，避免跨供应商误发布。
  if (!providerId.value) { rules.value = []; return }
  // 保存 owner 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 provider 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 account 的阶段…
  const owner = props.enterpriseId, provider = providerId.value, account = accountId.value
  // 服务端先筛选再分页，回包还需匹配当前企业、供应商和账号。
  const page = await rates.pricingRules(owner, { provider_id: provider, provider_account_id: accountId.value || undefined, scope_type: accountId.value ? 'account_contract' : 'provider_default', per_page: 200 })
  // 根据 owner、props、enterpriseId、provider、providerId 区分处理路径，只推进当前适用的逻辑
  if (owner === props.enterpriseId && provider === providerId.value && account === accountId.value) rules.value = page.items
}
// 换供应商同时清除账号覆盖，不能沿用原供应商下的账号身份。
async function changeProvider() { accountId.value = null; ruleId.value = null; await run(async () => { await loadRules(); selectScope() }) }
// 切换默认或账号作用域后重选有效版本，防止遗留旧规则 ID。
async function changeScope() { ruleId.value = null; await run(async () => { await loadRules(); selectScope() }) }
// 从当前有效规则复制草稿并清除试算，无有效版本时使用中性配置。
function selectScope() { const current = scopeRules.value.find(row => row.status === 'published'); ruleId.value = current?.id || null; ruleForm.upstream_billing_multiplier = current?.upstream_billing_multiplier || '1'; ruleForm.tier_pricing = JSON.parse(JSON.stringify(current?.tier_pricing || {})); ruleForm.payg_schedule = JSON.parse(JSON.stringify(current?.payg_schedule || { timezone: 'UTC', models: [] })); result.value = null }
// 深拷贝日历后再编辑，防止直接改写列表中的已保存规则投影。
function openRule() { const row = selectedRule.value; if (!row) return; ruleForm.upstream_billing_multiplier = row.upstream_billing_multiplier; ruleForm.tier_pricing = JSON.parse(JSON.stringify(row.tier_pricing || {})); ruleForm.payg_schedule = JSON.parse(JSON.stringify(row.payg_schedule || { timezone: 'UTC', models: [] })); result.value = null }
// 权限通过才创建独立草稿；账号只发送倍率，不复制供应商日历。
async function saveRule() { if (!props.canDraft || !providerId.value) return; await run(async () => { const row = await rates.createPricingRule(props.enterpriseId, { provider_id: providerId.value, provider_account_id: accountId.value, scope_type: accountId.value ? 'account_contract' : 'provider_default', upstream_billing_multiplier: ruleForm.upstream_billing_multiplier, tier_pricing: accountId.value ? null : ruleForm.tier_pricing, payg_schedule: accountId.value ? { timezone: 'UTC', models: [] } : ruleForm.payg_schedule }); rules.value.unshift(row); ruleId.value = row.id; openRule(); step.value = 'preview'; result.value = null }) }
// 仅试算已保存规则，并把用户所选本地时间转换为明确 UTC 时点。
const simulationIdentity = computed(() => JSON.stringify([props.enterpriseId, providerId.value, accountId.value, ruleId.value, catalogIdentity.value, ruleForm, simulation]))
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(simulationIdentity, () => { result.value = null }, { flush: 'sync' })
// 定义异步函数 simulate，接收 无显式参数
async function simulate() { if (auth.isAdmin || ruleDirty.value || !simulation.collection_id) return; await run(async () => { result.value = null; const identity = simulationIdentity.value; const response = await rates.simulatePricingRule(props.enterpriseId, ruleId.value, { ...simulation, occurred_at: toUtcIsoString(simulation.occurred_at), catalog_id: catalogId.value }); if (identity === simulationIdentity.value) result.value = response.valuation }) }
// 主操作默认选择全部已保存草稿，显式单项操作不夹带另一项。
async function preparePublication(kind) {
  // 根据 props、canPublish、busy、value 区分处理路径，只推进当前适用的逻辑
  if (!props.canPublish || busy.value) return
  // 保存 catalog 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用；保存 rule 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
  const catalog = kind !== 'rule' && catalogDraft.value, rule = kind !== 'catalog' && ruleDraft.value
  // 根据 catalog、rule、ruleDirty、value 区分处理路径，只推进当前适用的逻辑
  if ((!catalog && !rule) || (rule && ruleDirty.value)) return
  // 通过 run 完成 PaygBillingWorkspace 此阶段的边界操作
  await run(async () => {
    // 保存 identity 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
    const identity = simulationIdentity.value
    // 固定 request 的成员与顺序，使后续处理有明确输入范围
    const request = { provider_id: providerId.value || null, provider_account_id: accountId.value || null, catalog_id: catalog ? catalogId.value : null, rule_id: rule ? ruleId.value : null }
    // 经 rates.previewPricingPublication 准备 preview，供后续状态判断或输出复用
    const preview = await rates.previewPricingPublication(props.enterpriseId, request)
    // 预览期间任何编辑或选择变化都要求重新获取服务端快照。
    if (identity !== simulationIdentity.value) return
    // 同步 publicationRequest.value 的阶段状态，使后续读取反映本次处理结果
    publicationRequest.value = request; publicationPreview.value = preview; publicationOpen.value = true
  })
}
// 两项发布只发一个写请求；只有事务成功返回后才能显示任一成功状态。
async function confirmPublication() {
  // 根据 publicationPreview、value、props、canPublish、busy 区分处理路径，只推进当前适用的逻辑
  if (!publicationPreview.value || !props.canPublish || busy.value) return
  // 固定 request 的成员与顺序，使后续处理有明确输入范围；保存 epoch 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
  const request = { ...publicationRequest.value, preview_key: publicationPreview.value.preview_key }, epoch = contextEpoch
  // 经 run 准备 ok，供后续状态判断或输出复用
  const ok = await run(async () => {
    // 预留 receipt 的阶段状态，由实际命中的处理路径决定其内容
    let receipt
    // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
    try { receipt = await rates.publishPricingPublication(props.enterpriseId, request) }
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    catch (failure) {
      // 旧企业迟到的失败不得覆盖新企业发布状态。
      if (epoch !== contextEpoch) throw failure
      // 有明确业务拒绝回包才声明均未发布；网络断开或服务器故障需刷新核实结果。
      const rejected = failure?.response?.status >= 400 && failure?.response?.status < 500
      // 经 p 准备 message，供后续状态判断或输出复用
      const message = p(rejected ? 'publicationRejected' : 'publicationUncertain')
      // 根据 request、catalog_id 区分处理路径，只推进当前适用的逻辑
      if (request.catalog_id) publication.catalog = message
      // 根据 request、rule_id 区分处理路径，只推进当前适用的逻辑
      if (request.rule_id) publication.rule = message
      // 将此路径的失败交给调用方处理，避免按成功状态继续推进
      throw failure
    }
    // 同步 publicationOpen.value 的阶段状态，使后续读取反映本次处理结果
    publicationOpen.value = false; publicationPreview.value = null
    // 先写完整回执，再通知父组件刷新；两项共享服务端生效时间。
    for (const kind of ['catalog', 'rule']) {
      // 保存 row 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
      const row = receipt[kind]
      // 根据 row 区分处理路径，只推进当前适用的逻辑
      if (!row) continue
      // 同步 publication[kind] 的阶段状态，使后续读取反映本次处理结果
      publication[kind] = p('publishedVersionAt', { version: row.version_no, time: receipt.published_at })
      // 根据 kind 区分处理路径，只推进当前适用的逻辑
      if (kind === 'catalog') catalogs.value = catalogs.value.map(old => old.id === row.id ? row : old.status === 'published' ? { ...old, status: 'retired' } : old)
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      else rules.value = rules.value.map(old => old.id === row.id ? row : old.status === 'published' ? { ...old, status: 'retired' } : old)
    }
    // 返回两项明细供既有父级刷新钩子消费，不进行第二次发布调用。
    for (const kind of ['catalog', 'rule']) if (receipt[kind]) emit('published', { kind, enterpriseId: props.enterpriseId, providerId: providerId.value, accountId: accountId.value, id: receipt[kind].id, version: receipt[kind].version_no })
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(p('published'))
  })
  // 服务端明确拒绝时不可能部分发布；传输中断则结果未知，不能谎称未提交。
  if (!ok && epoch === contextEpoch) { publicationOpen.value = false; publicationPreview.value = null }
}
// 规则单项仍要求已保存；最终确认会列出当前供应商或账号范围。
async function publishRule() { await preparePublication('rule') }
// 定义异步函数 openPolicy，接收 无显式参数
async function openPolicy() {
  // 保存 model 的阶段状态，供 PaygBillingWorkspace 后续判断与输出使用
  let model = modelCache.get(simulation.collection_id)?.code || props.initialModelCode
  // 根据 model、simulation、collection_id 区分处理路径，只推进当前适用的逻辑
  if (!model && simulation.collection_id) { const page = await modelLookup({ collection_id: simulation.collection_id }); model = page.items.find(row => row.value === simulation.collection_id)?.code }
  // 经 router.push 累积本轮成员，让后续处理使用完整列表
  router.push({ path: '/model-provider-center', query: { tab: 'tier-policy', enterprise_id: props.enterpriseId, provider_id: providerId.value, ...(accountId.value ? { account_id: accountId.value } : {}), ...(model ? { model } : {}), tier: simulation.service_tier } })
}
// 定义异步函数 loadInitialModel，接收 无显式参数
async function loadInitialModel() {
  // 根据 props、initialModelCode 区分处理路径，只推进当前适用的逻辑
  if (!props.initialModelCode) return
  // 通过 run 完成 PaygBillingWorkspace 此阶段的边界操作
  await run(async () => { const page = await modelLookup({ keyword: props.initialModelCode }); const model = page.items.find(row => row.code === props.initialModelCode); if (model) simulation.collection_id = model.value })
}
// Clearing context also clears previews; a previous tenant's asynchronous read cannot populate the new one.
watch(() => [props.enterpriseId, props.initialProviderId, props.initialAccountId, props.initialScope, props.initialTab, props.initialModelCode, props.initialTier], () => { contextEpoch += 1; busy.value = false; catalogId.value = null; providerId.value = props.initialProviderId; accountId.value = initialAccount(); step.value = initialStep(); ruleId.value = null; result.value = null; importResult.value = null; jsonText.value = ''; lastImport.value = null; prices.value = []; rules.value = []; catalogs.value = []; modelCache.clear(); priceForm.modelId = null; priceForm.rows = []; simulation.collection_id = null; ruleForm.upstream_billing_multiplier = '1'; ruleForm.tier_pricing = {}; modelsDevOpen.value = false; modelsDevMounted.value = false; publication.catalog = ''; publication.rule = ''; simulation.service_tier = tiers.includes(props.initialTier) ? props.initialTier : 'default'; ruleForm.payg_schedule = { timezone: 'UTC', models: [] }; priceOpen.value = false; importOpen.value = false; load().then(loadInitialModel) }, { immediate: true, flush: 'sync' })
</script>

<style scoped>
/* Keep the working context visible while forms and tables adapt to the available panel width. */
.billing-workspace { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(0, 1fr); /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
/* 按钮允许换行，窄屏仍可访问全部配置操作。 */
.workspace-toolbar { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 16px 0; }
/* 下拉和长说明限制在容器宽度内，避免横向溢出隐藏发布入口。 */
.workspace-toolbar .el-select { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: min(260px, 100%); /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 100%; }
/* 将下列呈现约束限定到 .workspace-toolbar > span，避免影响其他区域 */
.workspace-toolbar > span { /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 表单按可用宽度自动分列，嵌入供应商弹窗时也可完整填写。 */
.form-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(auto-fit, minmax(min(200px, 100%), 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 18px; }
/* 试算结果与输入区留白分隔，避免把金额输出误当成可编辑字段。 */
.result { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 20px; }
</style>

<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer :title="t('contentSafety.title')" :subtitle="t('contentSafety.subtitle')" :error-message="errorMessage" @retry="loadAll">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="enterpriseId"
        class="enterprise-select"
        :load-options="enterpriseLookup"
        :placeholder="t('contentSafety.enterpriseId')"
      />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" :loading="loading" :disabled="!hasEnterprise" @click="loadAll">{{ t('common.refresh') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" :disabled="auth.isAdmin || !workspaceReady || !contentSafetyAllowed" @click="saveDraft">{{ t('contentSafety.saveDraft') }}</el-button>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="success" :loading="publishing" :disabled="auth.isAdmin || !workspaceReady || !state.has_draft || !contentSafetyAllowed" @click="publishDraft">{{ t('contentSafety.publish') }}</el-button>
    </template>

    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="status-grid">
      <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.activeVersion') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ workspaceReady ? `v${state.active_version}` : '—' }}</strong></el-card>
      <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.cacheVersion') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ workspaceReady ? `v${state.cache_version}` : '—' }}</strong></el-card>
      <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.draftStatus') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ draftStatus }}</strong></el-card>
      <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.cacheStatus') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong :class="{ danger: workspaceReady && state.cache?.consistent === false }">{{ cacheStatus }}</strong></el-card>
    </div>

    <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !hasEnterprise 时显示 --><el-empty v-if="!hasEnterprise" :description="t('contentSafety.selectEnterpriseHelp')" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 workspaceStatus === 'loading' 时显示 --><el-alert v-else-if="workspaceStatus === 'loading'" :title="t('contentSafety.loadingWorkspace')" type="info" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 workspaceReady && state.active_version === 0 时显示 --><el-alert v-else-if="workspaceReady && state.active_version === 0" :title="t('contentSafety.unpublishedHelp')" type="info" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 auth.isAdmin 时显示 --><el-alert v-if="auth.isAdmin" :title="t('collections.readOnly')" type="info" :closable="false" />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('contentSafety.outputDeferred')" type="info" :closable="false" show-icon />
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !contentSafetyAllowed 时显示 --><el-alert v-if="!contentSafetyAllowed" :title="licenseGate.reason('security.content_safety')" type="warning" :closable="false" show-icon class="license-alert" />

    <!-- 协调各标签页的选择状态，按当前选择组织内容；在 workspaceReady 时显示；绑定 activeTab；处理 tab-change 事件 --><el-tabs v-if="workspaceReady" :key="enterpriseId" v-model="activeTab" class="workspace-tabs" @tab-change="handleTabChange">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.tabs.policy')" name="policy">
        <!-- 用 fieldset 组织此区域的内容层级与展示边界 --><fieldset class="license-editor" :disabled="auth.isAdmin || !contentSafetyAllowed">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
          <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="policy-grid">
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.enabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 workspace.policy.enabled --><el-switch v-model="workspace.policy.enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.input')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 workspace.policy.input_validation_enabled --><el-switch v-model="workspace.policy.input_validation_enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.regex')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 workspace.policy.regex_enabled --><el-switch v-model="workspace.policy.regex_enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.cel')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 workspace.policy.cel_enabled --><el-switch v-model="workspace.policy.cel_enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.localModel')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 workspace.policy.local_llm_enabled --><el-switch v-model="workspace.policy.local_llm_enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.cloud')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 workspace.policy.cloud_enabled --><el-switch v-model="workspace.policy.cloud_enabled" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.defaultAction')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 workspace.policy.default_action --><el-select v-model="workspace.policy.default_action"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in detectionActions 重复渲染 --><el-option v-for="item in detectionActions" :key="item" :label="actionLabel(item)" :value="item" /></el-select></el-form-item>
            <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="span-2 policy-help">{{ t('contentSafety.defaultActionHelp') }}</p>
            <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="span-2 policy-help">{{ t('contentSafety.maskingHelp') }}</p>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.failureMode')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 workspace.policy.llm_failure_mode --><el-select v-model="workspace.policy.llm_failure_mode"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="continue" value="continue" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="block" value="block" /></el-select></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.cloudFailureMode')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 workspace.policy.cloud_failure_mode --><el-select v-model="workspace.policy.cloud_failure_mode"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="continue" value="continue" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="block" value="block" /></el-select></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.combineStrategy')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 workspace.policy.cloud_combine_strategy --><el-select v-model="workspace.policy.cloud_combine_strategy"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="or" value="or" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="and" value="and" /></el-select></el-form-item>
            <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="span-2 policy-help">{{ t('contentSafety.providerFailureHelp') }}</p>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.accountPool')">
              <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 workspace.policy.local_account_pool_id --><LazyRemoteSelect
                :key="`content-safety-pool-${enterpriseId || 'none'}`"
                v-model="workspace.policy.local_account_pool_id"
                :load-options="accountPoolLookup"
                :placeholder="t('contentSafety.fields.accountPool')"
                :disabled="!workspace.policy.local_llm_enabled"
              />
            </el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.fields.providerModel')">
              <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 workspace.policy.local_collection_id --><LazyRemoteSelect
                :key="`content-safety-provider-model-${enterpriseId || 'none'}`"
                v-model="workspace.policy.local_collection_id"
                :load-options="providerModelLookup"
                :placeholder="t('contentSafety.fields.providerModel')"
                :disabled="!workspace.policy.local_llm_enabled"
              />
            </el-form-item>
            <!-- 策略数值不可清空；输入范围和精度与保存门禁保持一致。 -->
            <el-form-item :label="t('contentSafety.fields.maxChars')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 workspace.policy.max_content_chars --><NumericInput v-model="workspace.policy.max_content_chars" required :min="1" :max="1000000" :precision="0" /><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.maxCharsHint') }}</span></el-form-item>
            <!-- 将超时字段的标签与 NumericInput 作为一组，限定毫秒输入在 100 至 120000 之间。 --><el-form-item :label="t('contentSafety.fields.timeout')"><NumericInput v-model="workspace.policy.llm_timeout_ms" required :min="100" :max="120000" :precision="0" /></el-form-item>
            <!-- 将温度标签与 NumericInput 作为一组，限定 0 至 2 的值并保留两位小数输入。 --><el-form-item :label="t('contentSafety.fields.temperature')"><NumericInput v-model="workspace.policy.llm_temperature" required :min="0" :max="2" :precision="2" /></el-form-item>
            <!-- 将输出上限标签与 NumericInput 作为一组，限定正整数 Token 数，避免混用货币或额度单位。 --><el-form-item :label="t('contentSafety.fields.maxOutputTokens')"><NumericInput v-model="workspace.policy.llm_max_tokens" required :min="1" :max="2147483647" :precision="0" /></el-form-item>
            <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="span-2 policy-help">{{ t('contentSafety.inferenceParametersHelp') }}</p>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('contentSafety.fields.systemPrompt')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 workspace.policy.system_prompt --><el-input v-model="workspace.policy.system_prompt" type="textarea" :rows="3" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('contentSafety.fields.reviewPrompt')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 workspace.policy.review_prompt --><el-input v-model="workspace.policy.review_prompt" type="textarea" :rows="5" /></el-form-item>
          </el-form>
        </el-card>
        </fieldset>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.tabs.rules')" name="rules">
        <!-- 用 fieldset 组织此区域的内容层级与展示边界 --><fieldset class="license-editor" :disabled="auth.isAdmin || !contentSafetyAllowed">
        <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 ruleTab --><el-tabs v-model="ruleTab" type="border-card">
          <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.ruleTabs.detection')" name="detection">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="table-actions"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="Plus" @click="addDetectionRule">{{ t('common.add') }}</el-button></div>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="workspace.detection_rules" border>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.name')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.name --><el-input v-model="row.name" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.type')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.rule_type --><el-select v-model="row.rule_type"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="regex" value="regex" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="keyword" value="keyword" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.pattern')" min-width="230"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.pattern --><el-input v-model="row.pattern" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.scope')" width="115"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.scope --><el-select v-model="row.scope"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in scopes 重复渲染 --><el-option v-for="item in scopes" :key="item" :label="t(`contentSafety.scopes.${item}`)" :value="item" :disabled="item !== 'input'" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.action')" width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.action --><el-select v-model="row.action"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in ruleActions 重复渲染 --><el-option v-for="item in ruleActions" :key="item" :label="actionLabel(item)" :value="item" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.severity')" width="115"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.severity --><el-select v-model="row.severity"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in severities 重复渲染 --><el-option v-for="item in severities" :key="item" :label="item" :value="item" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.enabled')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 row.enabled --><el-switch v-model="row.enabled" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="70"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="scope"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button circle type="danger" :icon="Delete" @click="workspace.detection_rules.splice(scope.$index, 1)" /></template></el-table-column>
            </el-table>
          </el-tab-pane>
          <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.ruleTabs.masking')" name="masking">
            <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="policy-help">{{ t('contentSafety.maskingHelp') }}</p>
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="table-actions"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="Plus" @click="addMaskingRule">{{ t('common.add') }}</el-button></div>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="workspace.masking_rules" border>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.name')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.name --><el-input v-model="row.name" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.type')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.rule_type --><el-select v-model="row.rule_type"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="regex" value="regex" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="keyword" value="keyword" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.pattern')" min-width="230"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.pattern --><el-input v-model="row.pattern" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.replacement')" min-width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.replacement --><el-input v-model="row.replacement" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.enabled')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 row.is_active --><el-switch v-model="row.is_active" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="70"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="scope"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button circle type="danger" :icon="Delete" @click="workspace.masking_rules.splice(scope.$index, 1)" /></template></el-table-column>
            </el-table>
          </el-tab-pane>
          <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.ruleTabs.cel')" name="cel">
            <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="policy-help">{{ t('contentSafety.celActionHelp') }}</p>
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="table-actions"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="Plus" @click="addCelRule">{{ t('common.add') }}</el-button></div>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="workspace.cel_rules" border>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.name')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.name --><el-input v-model="row.name" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column label="CEL" min-width="300"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.expression --><el-input v-model="row.expression" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.scope')" width="115"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.scope --><el-select v-model="row.scope"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in scopes 重复渲染 --><el-option v-for="item in scopes" :key="item" :label="t(`contentSafety.scopes.${item}`)" :value="item" :disabled="item !== 'input'" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.action')" width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 row.action --><el-select v-model="row.action"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in ruleActions 重复渲染 --><el-option v-for="item in ruleActions" :key="item" :label="actionLabel(item)" :value="item" /></el-select></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.enabled')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 row.enabled --><el-switch v-model="row.enabled" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column width="70"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="scope"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button circle type="danger" :icon="Delete" @click="workspace.cel_rules.splice(scope.$index, 1)" /></template></el-table-column>
            </el-table>
          </el-tab-pane>
          <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.ruleTabs.providers')" name="providers">
            <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="table-actions"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :icon="Plus" @click="addProvider">{{ t('common.add') }}</el-button></div>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="workspace.providers" border>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.provider')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.provider --><el-input v-model="row.provider" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.endpoint')" min-width="260"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.public_config.endpoint --><el-input v-model="row.public_config.endpoint" /></template></el-table-column>
              <!-- 历史缺省超时沿用策略；显式 null 无法运行，清空后须修正。 -->
              <el-table-column :label="t('contentSafety.columns.timeout')" width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 row.public_config.timeout_ms --><NumericInput v-model="row.public_config.timeout_ms" :required="row.public_config.timeout_ms !== undefined" :min="100" :max="120000" :precision="0" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.credential')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="credential-form-item" :error="row.api_key_error"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 row.api_key；处理 input 事件 --><el-input v-model="row.api_key" type="password" show-password :placeholder="row.credential_configured ? t('contentSafety.credentialConfigured') : t('contentSafety.credentialMissing')" @input="row.api_key_error = ''" /></el-form-item></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.enabled')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 row.enabled --><el-switch v-model="row.enabled" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.operation')" width="220"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="scope"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 scope.row.id 时显示；处理 click 事件 --><el-button v-if="scope.row.id" text type="success" @click="saveCredential(scope.row)">{{ t('contentSafety.saveCredential') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 scope.row.id 时显示；处理 click 事件 --><el-button v-if="scope.row.id" text type="primary" :loading="diagnosingId === scope.row.id" @click="diagnose(scope.row)">{{ t('contentSafety.diagnose') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text type="danger" @click="workspace.providers.splice(scope.$index, 1)">{{ t('common.delete') }}</el-button></template></el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
        </fieldset>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.tabs.preview')" name="preview">
        <!-- 用 fieldset 组织此区域的内容层级与展示边界 --><fieldset class="license-editor" :disabled="auth.isAdmin || !contentSafetyAllowed">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="preview-grid">
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never">
            <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
              <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.preview.version')"><!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 previewForm.policy_version --><el-radio-group v-model="previewForm.policy_version"><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="draft">draft</el-radio-button><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="active">active</el-radio-button></el-radio-group></el-form-item>
              <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.preview.stage')"><!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 previewForm.stage --><el-radio-group v-model="previewForm.stage"><!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="input">input</el-radio-button></el-radio-group></el-form-item>
              <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.preview.model')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 previewForm.model --><el-input v-model="previewForm.model" /></el-form-item>
              <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.preview.content')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 previewForm.content --><el-input v-model="previewForm.content" type="textarea" :rows="10" /></el-form-item>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="previewing" @click="runTextPreview">{{ t('contentSafety.preview.runText') }}</el-button>
              <!-- 用 el-upload 组织此区域的内容层级与展示边界 --><el-upload class="file-preview" :auto-upload="false" :limit="1" :on-change="handleFileChange" :on-remove="() => previewFile = null" accept=".txt,.md,.csv,.json"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责 --><el-button>{{ t('contentSafety.preview.selectFile') }}</el-button><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #tip><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="el-upload__tip">{{ t('contentSafety.preview.fileHint') }}</div></template></el-upload>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="!previewFile" :loading="previewing" @click="runFilePreview">{{ t('contentSafety.preview.runFile') }}</el-button>
            </el-form>
          </el-card>
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" :header="t('contentSafety.preview.result')"><!-- 用 ContentSafetyCoverage 组织此区域的内容层级与展示边界；在 previewResult?.coverage 时显示 --><ContentSafetyCoverage v-if="previewResult?.coverage" :coverage="previewResult.coverage" /><!-- 用 pre 组织此区域的内容层级与展示边界 --><pre>{{ previewResult ? JSON.stringify(previewResult, null, 2) : t('contentSafety.preview.empty') }}</pre></el-card>
        </div>
        </fieldset>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.tabs.events')" name="events">
        <!-- 用 ContentIntegrity 组织此区域的内容层级与展示边界 --><ContentIntegrity :enterprise-id="enterpriseId" />
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" class="filter-card">
          <!-- 集中管理此组输入的校验与提交边界 --><el-form inline>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.preview.stage')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 eventFilters.stage --><el-select v-model="eventFilters.stage" clearable><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="input" value="input" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="output" value="output" /></el-select></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.columns.action')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 eventFilters.action --><el-select v-model="eventFilters.action" clearable><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in actions 重复渲染 --><el-option v-for="item in actions" :key="item" :label="actionLabel(item)" :value="item" /></el-select></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.preview.model')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 eventFilters.model --><el-input v-model="eventFilters.model" clearable /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.columns.ruleSource')">
              <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 eventFilters.rule_source --><el-select v-model="eventFilters.rule_source" clearable style="width: 190px">
                <!-- 向所属选择控件声明一个可选值及其展示内容；按 source in ['mask', 'regex', 'cel'] 重复渲染 --><el-option v-for="source in ['mask', 'regex', 'cel']" :key="source" :label="t(`contentSafety.sources.${source}`)" :value="source" />
              </el-select>
            </el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('contentSafety.columns.ruleId')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 eventFilters.rule_id --><NumericInput v-model="eventFilters.rule_id" :min="1" :precision="0" clearable /></el-form-item>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="searchEvents">{{ t('common.search') }}</el-button>
          </el-form>
        </el-card>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="eventsLoading" :data="events.items" border>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.integrity.record')" min-width="160"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ t(`contentSafety.integrity.statuses.${row.integrity?.status || 'legacy_unverified'}`) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" :label="t('contentSafety.columns.time')" min-width="180" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="request_id" :label="t('contentSafety.columns.requestId')" min-width="160" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="request_model" :label="t('contentSafety.preview.model')" min-width="140" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="stage" :label="t('contentSafety.preview.stage')" width="90" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="coverage" :label="t('contentSafety.coverage.title')" min-width="220">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 ContentSafetyCoverage 组织此区域的内容层级与展示边界 --><ContentSafetyCoverage :coverage="row.coverage || { status: 'unknown' }" /></template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="sources" :label="t('contentSafety.columns.sources')" min-width="260">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-space wrap>
                <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；按 source in (row.sources?.length ? row.sources : [row.co… 重复渲染 --><el-tag v-for="source in (row.sources?.length ? row.sources : [row.coverage && row.coverage.status !== 'unknown' ? 'none' : 'unknown'])" :key="source" size="small" type="info">
                  {{ translatedValue(t, 'contentSafety.sources', source) }}
                </el-tag>
              </el-space>
            </template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="action" :label="t('contentSafety.columns.action')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="tagType(row.action)">{{ actionLabel(row.action) }}</el-tag></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="severity" :label="t('contentSafety.columns.severity')" width="100" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="matched_rules" :label="t('contentSafety.columns.matches')" min-width="340">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <div v-for="finding in row.matched_rules || []" :key="`${finding.source}:${finding.rule_id}`" class="event-rule">
                <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
                  {{ translatedValue(t, 'contentSafety.sources', finding.source) }} #{{ finding.rule_id }} · {{ finding.name || t('contentSafety.ruleEvidence.unknownName') }}
                  <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 row.rule_id === finding.rule_id && row.primary_… 时显示 --><el-tag v-if="row.rule_id === finding.rule_id && row.primary_rule_source === finding.source" size="small">{{ t('contentSafety.ruleEvidence.primary') }}</el-tag>
                  <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 finding.outcome === 'error' 时显示 --><el-tag v-if="finding.outcome === 'error'" size="small" type="danger">{{ t('contentSafety.ruleEvidence.error') }}</el-tag>
                </div>
                <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="event-rule-detail">
                  {{ t('contentSafety.ruleEvidence.policyVersion') }}: {{ finding.policy_version ?? t('contentSafety.ruleEvidence.unknownVersion') }}
                  · <!-- 用 span 组织此区域的内容层级与展示边界 --><span :title="finding.config_hash || ''">{{ t('contentSafety.ruleEvidence.configHash') }}: {{ finding.config_hash?.slice(0, 12) || t('contentSafety.ruleEvidence.unknownVersion') }}</span>
                  <!-- 用 ContentSafetyRuleAction 组织此区域的内容层级与展示边界 --><ContentSafetyRuleAction :finding="finding" />
                  <!-- 用 span 组织此区域的内容层级与展示边界；在 finding.severity 时显示 --><span v-if="finding.severity"> · {{ finding.severity }}</span>
                </div>
              </div>
              <!-- 用 span 组织此区域的内容层级与展示边界；在 !row.matched_rules?.length 时显示 --><span v-if="!row.matched_rules?.length">{{ t('contentSafety.ruleEvidence.noRules') }}</span>
            </template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="latency_ms" :label="t('contentSafety.columns.latency')" width="110" />
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 events.page；绑定 events.per_page；处理 change 事件 --><AppPagination v-model:page="events.page" v-model:page-size="events.per_page" :total="events.total" @change="loadEvents" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.tabs.statistics')" name="statistics">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="status-grid statistics-grid">
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.statistics.total') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ statistics.summary.total }}</strong></el-card>
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.statistics.detected') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ statistics.summary.detected }}</strong></el-card>
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.statistics.skipped') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ statistics.summary.skipped }}</strong></el-card>
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.statistics.unknown') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ statistics.summary.unknown }}</strong></el-card>
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.statistics.blockRate') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ percent(statistics.summary.block_rate) }}</strong></el-card>
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('contentSafety.statistics.maskRate') }}</span><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ percent(statistics.summary.mask_rate) }}</strong></el-card>
        </div>
        <!-- 用 p 组织此区域的内容层级与展示边界 --><p>{{ t('contentSafety.statistics.coverageNote') }}</p>
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" class="chart-card"><!-- 用 LineChart 组织此区域的内容层级与展示边界 --><LineChart :data="trendData" :config="{ areaStyle: true }" /></el-card>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="statistics-tables">
          <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" :header="t('contentSafety.statistics.ruleRanking')"><!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="statistics.rule_ranking" size="small"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="rule" :label="t('contentSafety.columns.rule')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="count" :label="t('contentSafety.columns.count')" width="100" /></el-table></el-card>
          <!-- 用 ContentSafetyProviderStatistics 组织此区域的内容层级与展示边界 --><ContentSafetyProviderStatistics :providers="statistics.providers" :unattributed-failures="statistics.provider_unattributed_failures" />
        </div>
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.reviewUsage.title')" name="reviewUsage">
        <!-- 用 ContentSafetyReviewUsage 组织此区域的内容层级与展示边界；在 activeTab === 'reviewUsage' 时显示 --><ContentSafetyReviewUsage v-if="activeTab === 'reviewUsage'" :enterprise-id="enterpriseId" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('contentSafety.tabs.versions')" name="versions">
        <!-- 用 el-card 组织此区域的内容层级与展示边界 --><el-card shadow="never" class="cache-card">
          <!-- 用 el-descriptions 组织此区域的内容层级与展示边界 --><el-descriptions :column="2" border>
            <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.activeVersion')">v{{ state.active_version }}</el-descriptions-item>
            <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.cacheVersion')">v{{ state.cache_version }}</el-descriptions-item>
            <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.lastPublished')">{{ state.cache?.last_published_at || '-' }}</el-descriptions-item>
            <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('contentSafety.lastRefreshed')">{{ state.cache?.last_refreshed_at || '-' }}</el-descriptions-item>
          </el-descriptions>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button class="cache-refresh" :disabled="auth.isAdmin" :loading="refreshingCache" @click="refreshCache">{{ t('contentSafety.refreshCache') }}</el-button>
        </el-card>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="state.history" border>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="version" :label="t('contentSafety.activeVersion')" width="120" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="published_at" :label="t('contentSafety.lastPublished')" min-width="180" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="checksum" label="SHA-256" min-width="260" show-overflow-tooltip />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('contentSafety.columns.operation')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text type="warning" :disabled="auth.isAdmin || row.version === state.active_version" @click="rollback(row)">{{ t('contentSafety.rollback') }}</el-button></template></el-table-column>
        </el-table>
        <!-- 用 el-card 组织此区域的内容层级与展示边界；在 state.diff?.length 时显示 --><el-card v-if="state.diff?.length" shadow="never" class="diff-card" :header="t('contentSafety.diffTitle')">
          <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；按 path in state.diff 重复渲染 --><el-tag v-for="path in state.diff" :key="path" class="diff-tag" effect="plain">{{ path }}</el-tag>
        </el-card>
      </el-tab-pane>
    </el-tabs>
  </PageContainer>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../utils/display.js 的正式接口，避免在本模块复制其实现
import { formatPercent, translatedValue } from '../../utils/display.js'
// 复用 ../../utils/requestLifecycle.js 的正式接口，避免在本模块复制其实现
import { createRequestLifecycle } from '../../utils/requestLifecycle.js'
/**
 * 内容安全运营：工作区配置、预检、发布/回滚、供应商诊断。
 * 预检超时 120s；发布可带 Idempotency-Key。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
// 复用 ./ContentSafetyRuleAction.vue 的正式接口，避免在本模块复制其实现
import ContentSafetyRuleAction from './ContentSafetyRuleAction.vue'
// 复用 ./ContentIntegrity.vue 的正式接口，避免在本模块复制其实现
import ContentIntegrity from './ContentIntegrity.vue'
// 复用 ./ContentSafetyReviewUsage.vue 的正式接口，避免在本模块复制其实现
import ContentSafetyReviewUsage from './ContentSafetyReviewUsage.vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Delete, Plus, Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/contentSafety 的正式接口，避免在本模块复制其实现
import { contentSafety } from '../../api/contentSafety'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { enterpriseLookup, lookupLoaders } from '../../api/lookups'
// 复用 ../../composables/useI18n 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/NumericInput.vue 的正式接口，避免在本模块复制其实现
import NumericInput from '../../components/common/NumericInput.vue'
// 在序列化或数值转换前检查当前原文，避免错误字段沿用旧值。
import { validateNumericFields } from '../../utils/numericInput.js'
// 复用 ../../components/dashboard/LineChart.vue 的正式接口，避免在本模块复制其实现
import LineChart from '../../components/dashboard/LineChart.vue'
// 复用 ./ContentSafetyCoverage.vue 的正式接口，避免在本模块复制其实现
import ContentSafetyCoverage from './ContentSafetyCoverage.vue'
// 复用 ./ContentSafetyProviderStatistics.vue 的正式接口，避免在本模块复制其实现
import ContentSafetyProviderStatistics from './ContentSafetyProviderStatistics.vue'
// 复用 ../../composables/useLicensingCapabilities 的正式接口，避免在本模块复制其实现
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'

// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 页面只按后端返回的组件能力展示编辑入口，原有安全执行继续运行。
const licenseGate = useLicensingCapabilities()
// 从响应式依赖派生 contentSafetyAllowed，避免维护另一份可漂移状态
const contentSafetyAllowed = computed(() => licenseGate.allowed('security.content_safety'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const { enterpriseId, enterpriseQuery: scope, scopeBody } = useEnterpriseScope(auth, t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const lifecycle = createRequestLifecycle()
// 初始化或更新当前状态，供后续渲染和交互使用。
const workspaceStatus = ref('idle')
// 初始化或更新当前状态，供后续渲染和交互使用。
const hasEnterprise = computed(() => Number.isSafeInteger(Number(enterpriseId.value)) && Number(enterpriseId.value) > 0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const workspaceReady = computed(() => hasEnterprise.value && workspaceStatus.value === 'ready' && Number(state.enterprise_id) === Number(enterpriseId.value))
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const publishing = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const refreshingCache = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const previewing = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const eventsLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const diagnosingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeTab = ref('policy')
// 初始化或更新当前状态，供后续渲染和交互使用。
const ruleTab = ref('detection')
// 初始化或更新当前状态，供后续渲染和交互使用。
const previewFile = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const previewResult = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const actions = ['allow', 'block', 'mask', 'warn', 'log']
// 初始化或更新当前状态，供后续渲染和交互使用。
const detectionActions = ['allow', 'block', 'warn', 'log']
// 初始化或更新当前状态，供后续渲染和交互使用。
const ruleActions = ['inherit', ...detectionActions]
// 初始化或更新当前状态，供后续渲染和交互使用。
const severities = ['low', 'medium', 'high', 'critical']
// 初始化或更新当前状态，供后续渲染和交互使用。
const scopes = ['input', 'output', 'both']
/** 处理 emptyWorkspace 相关的页面状态与交互。 */
const emptyWorkspace = () => ({ policy: {}, detection_rules: [], masking_rules: [], cel_rules: [], providers: [] })
/** 处理 emptyState 相关的页面状态与交互。 */
const emptyState = () => ({ enterprise_id: null, active_version: 0, cache_version: 0, draft_revision: 0, has_draft: false, history: [], cache: {}, diff: [] })
/** 处理 emptyEvents 相关的页面状态与交互。 */
const emptyEvents = () => ({ items: [], total: 0, page: 1, per_page: 20 })
/** 处理 emptyStatistics 相关的页面状态与交互。 */
const emptyStatistics = () => ({ summary: { total: 0, detected: 0, skipped: 0, unknown: 0, block_rate: 0, mask_rate: 0, actions: {} }, trend: [], rule_ranking: [], providers: [], provider_unattributed_failures: { cloud: 0, local_llm: 0 } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const workspace = reactive(emptyWorkspace())
// 初始化或更新当前状态，供后续渲染和交互使用。
const state = reactive(emptyState())
// 初始化或更新当前状态，供后续渲染和交互使用。
const previewForm = reactive({ stage: 'input', model: 'preview-model', protocol: 'openai_chat', policy_version: 'draft', content: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const eventFilters = reactive({ stage: '', action: '', model: '', rule_source: '', rule_id: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const events = reactive(emptyEvents())
// 初始化或更新当前状态，供后续渲染和交互使用。
const statistics = reactive(emptyStatistics())
// 初始化或更新当前状态，供后续渲染和交互使用。
const pendingStatus = computed(() => !hasEnterprise.value ? t('contentSafety.selectEnterprise') : t(workspaceStatus.value === 'error' ? 'contentSafety.loadFailed' : 'contentSafety.loadingWorkspace'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const draftStatus = computed(() => !workspaceReady.value ? pendingStatus.value : t(state.has_draft ? 'contentSafety.changed' : state.active_version === 0 ? 'contentSafety.unpublished' : 'contentSafety.synced'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const cacheStatus = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!workspaceReady.value) return pendingStatus.value
  // 根据当前状态选择对应的界面或交互分支。
  if (state.active_version === 0 && state.cache_version === 0) return t('contentSafety.notApplicable')
  // 根据当前状态选择对应的界面或交互分支。
  if (state.cache?.consistent === true) return t('contentSafety.invalidationSent')
  // 结束当前分支并向调用方传递结果或错误。
  return t(state.cache?.consistent === false ? 'contentSafety.inconsistent' : 'contentSafety.statusUnknown')
})
/** 处理 scopedLookup 相关的页面状态与交互。 */
const scopedLookup = loader => options => loader({ ...options, enterprise_id: enterpriseId.value || undefined })
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountPoolLookup = scopedLookup(lookupLoaders.accountPools)
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerModelLookup = scopedLookup(lookupLoaders.modelCollections)

// 依赖 admin 选中的企业：所有读写都带同一作用域

// 从响应式依赖派生 trendData，避免维护另一份可漂移状态
const trendData = computed(() => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const dates = [...new Set(statistics.trend.map(item => item.date))]
  // 结束当前分支并向调用方传递结果或错误。
  return { dates, series: actions.map(action => ({ name: actionLabel(action), values: dates.map(date => statistics.trend.find(item => item.date === date && item.action === action)?.count || 0) })) }
})

/** 仅允许将已加载企业的配置提交到同一企业。 */
function scopedBody(body) {
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin || !workspaceReady.value) return null
  // 结束当前分支并向调用方传递结果或错误。
  return scopeBody(body)
}

/** 企业变化或同通道新请求开始后，旧响应不得再修改页面或触发后续操作。 */
async function runScoped(channel, request, { apply, busy, failed } = {}) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!hasEnterprise.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const token = lifecycle.begin(channel)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const selected = Number(enterpriseId.value)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const isCurrent = () => lifecycle.isCurrent(token) && selected === Number(enterpriseId.value)
  // 根据当前状态选择对应的界面或交互分支。
  if (busy) busy.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await request(isCurrent)
    // 根据当前状态选择对应的界面或交互分支。
    if (isCurrent()) await apply?.(result)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!isCurrent() || error === 'cancel' || error === 'close') return
    // 根据当前状态选择对应的界面或交互分支。
    if (failed) failed(error)
    // 根据当前状态选择对应的界面或交互分支。
    else errorMessage.value = error?.message || t('contentSafety.loadFailed')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据当前状态选择对应的界面或交互分支。
    if (isCurrent() && busy) busy.value = false
  }
}

/** 处理 replaceWorkspace 相关的页面状态与交互。 */
function replaceWorkspace(value) { Object.assign(workspace, emptyWorkspace(), JSON.parse(JSON.stringify(value || emptyWorkspace()))); workspace.providers.forEach(item => { item.public_config ||= {} }) }
/** 处理 resetControlCenter 相关的页面状态与交互。 */
function resetControlCenter() {
  // 通过 lifecycle.reset 完成 ContentSafetyOperations 此阶段的边界操作
  lifecycle.reset()
  // 同步 workspaceStatus.value 的阶段状态，使后续读取反映本次处理结果
  workspaceStatus.value = 'idle'
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const busy of [loading, saving, publishing, refreshingCache, previewing, eventsLoading]) busy.value = false
  // 同步 diagnosingId.value 的阶段状态，使后续读取反映本次处理结果
  diagnosingId.value = null
  // 通过 replaceWorkspace 完成 ContentSafetyOperations 此阶段的边界操作
  replaceWorkspace()
  // 通过 Object.assign 完成 ContentSafetyOperations 此阶段的边界操作
  Object.assign(state, emptyState())
  // 通过 Object.assign 完成 ContentSafetyOperations 此阶段的边界操作
  Object.assign(events, emptyEvents())
  // 通过 Object.assign 完成 ContentSafetyOperations 此阶段的边界操作
  Object.assign(statistics, emptyStatistics())
  // 同步 previewFile.value 的阶段状态，使后续读取反映本次处理结果
  previewFile.value = null
  // 同步 previewResult.value 的阶段状态，使后续读取反映本次处理结果
  previewResult.value = null
  // 同步 previewForm.content 的阶段状态，使后续读取反映本次处理结果
  previewForm.content = ''
  // 通过 Object.assign 完成 ContentSafetyOperations 此阶段的边界操作
  Object.assign(eventFilters, { stage: '', action: '', model: '', rule_source: '', rule_id: null })
}
/** 处理 handleEnterpriseChange 相关的页面状态与交互。 */
async function handleEnterpriseChange() {
  // 通过 resetControlCenter 完成 ContentSafetyOperations 此阶段的边界操作
  resetControlCenter()
  // 根据当前状态选择对应的界面或交互分支。
  if (hasEnterprise.value) await loadAll()
}
/** 处理 actionLabel 相关的页面状态与交互。 */
function actionLabel(value) { return translatedValue(t, 'contentSafety.actions', value) }
/** 处理 tagType 相关的页面状态与交互。 */
function tagType(value) { return value === 'block' ? 'danger' : value === 'mask' || value === 'warn' ? 'warning' : value === 'allow' ? 'success' : 'info' }
/** 处理 percent 相关的页面状态与交互。 */
function percent(value) { return formatPercent(value || 0) }

/** 处理 loadWorkspace 相关的页面状态与交互。 */
async function loadWorkspace() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!hasEnterprise.value) return
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 同步 workspaceStatus.value 的阶段状态，使后续读取反映本次处理结果
  workspaceStatus.value = 'loading'
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('workspace', () => contentSafety.workspace(scope.value), {
    apply: data => {
      // 根据当前状态选择对应的界面或交互分支。
      if (Number(data.enterprise_id) !== Number(enterpriseId.value)) throw new Error(t('contentSafety.workspaceScopeMismatch'))
      // 通过 Object.assign 完成 ContentSafetyOperations 此阶段的边界操作
      Object.assign(state, data)
      // 通过 replaceWorkspace 完成 ContentSafetyOperations 此阶段的边界操作
      replaceWorkspace(data.draft)
      // 同步 workspaceStatus.value 的阶段状态，使后续读取反映本次处理结果
      workspaceStatus.value = 'ready'
    },
    failed: error => { workspaceStatus.value = 'error'; errorMessage.value = error?.message || t('contentSafety.loadFailed') },
  })
}
/** 处理 loadEvents 相关的页面状态与交互。 */
async function loadEvents() {
  // 非法规则 ID 不能变成另一条规则或退回无筛选查询，分页和刷新同样经过门禁。
  if (!validateNumericFields([{ value: eventFilters.rule_id, min: 1 }], t, ElMessage.warning)) return
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('events', () => contentSafety.events({
      ...scope.value, page: events.page, per_page: events.per_page,
      stage: eventFilters.stage || undefined, action: eventFilters.action || undefined, model: eventFilters.model || undefined,
      rule_source: eventFilters.rule_source || undefined, rule_id: eventFilters.rule_id || undefined,
    }), { apply: data => Object.assign(events, data), busy: eventsLoading })
}
/** 更换规则筛选后从第一页查询，避免沿用旧页码造成空结果。 */
function searchEvents() {
  // 同步 events.page 的阶段状态，使后续读取反映本次处理结果
  events.page = 1
  // 结束当前分支并向调用方传递结果或错误。
  return loadEvents()
}
/** 处理 loadStatistics 相关的页面状态与交互。 */
async function loadStatistics() {
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('statistics', () => contentSafety.statistics(scope.value), { apply: data => Object.assign(statistics, data) })
}
/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() {
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('all', () => Promise.all([loadWorkspace(), loadEvents(), loadStatistics()]), { busy: loading })
}
/** 处理 saveDraft 相关的页面状态与交互。 */
async function saveDraft() {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 编辑权撤回后仍可读取策略历史与安全事件，但不能写入新商业配置。
  if (!await licenseGate.ensure('security.content_safety')) return ElMessage.warning(licenseGate.reason('security.content_safety'))
  // 未加载或跨企业切换中的工作区沿用原有禁止保存语义。
  if (!workspaceReady.value) return
  // 检查整个待保存工作区，包括未展示的供应行；保留温度 0 与可缺省的供应超时。
  const fields = [
    { value: workspace.policy.max_content_chars, min: 1, max: 1000000, required: true, label: t('contentSafety.fields.maxChars') },
    { value: workspace.policy.llm_timeout_ms, min: 100, max: 120000, required: true, label: t('contentSafety.fields.timeout') },
    { value: workspace.policy.llm_temperature, min: 0, max: 2, precision: 2, required: true, label: t('contentSafety.fields.temperature') },
    { value: workspace.policy.llm_max_tokens, min: 1, max: 2147483647, required: true, label: t('contentSafety.fields.maxOutputTokens') },
    ...workspace.providers.map(row => ({ value: row.public_config?.timeout_ms, min: 100, max: 120000, required: row.public_config?.timeout_ms !== undefined, label: t('contentSafety.columns.timeout') })),
  ]
  // 根据 validateNumericFields、fields、t、ElMessage、warning 区分处理路径，只推进当前适用的逻辑
  if (!validateNumericFields(fields, t, ElMessage.warning)) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ expected_draft_revision: state.draft_revision, workspace: JSON.parse(JSON.stringify(workspace)), comment: t('contentSafety.audit.saveDraft') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('save', () => contentSafety.saveWorkspace(body), {
    busy: saving, apply: async () => { ElMessage.success(t('contentSafety.draftSaved')); await loadWorkspace() },
  })
}
// 发布工作区：带幂等键，成功后整页重载
async function publishDraft() {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 页面状态是提示；后端再次验权后才会发布策略。
  if (!await licenseGate.ensure('security.content_safety')) return ElMessage.warning(licenseGate.reason('security.content_safety'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ expected_active_version: state.active_version, comment: t('contentSafety.audit.publish') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('publish', async isCurrent => {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('contentSafety.confirmPublish'), t('common.confirm'))
    // 根据当前状态选择对应的界面或交互分支。
    if (isCurrent() && workspaceReady.value) return contentSafety.publish(body, `content-safety-${Date.now()}`)
  }, { busy: publishing, apply: async result => { if (result) { ElMessage.success(t('contentSafety.published')); await loadAll() } } })
}
/** 按目标版本回滚内容安全配置，并刷新当前版本状态。 */
async function rollback(row) {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ target_version: row.version, expected_active_version: state.active_version, comment: t('contentSafety.audit.rollback') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('rollback', async isCurrent => {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('contentSafety.confirmRollback', { version: row.version }), t('common.confirm'))
    // 根据当前状态选择对应的界面或交互分支。
    if (isCurrent() && workspaceReady.value) return contentSafety.rollback(body)
  }, { apply: async result => { if (result) { ElMessage.success(t('contentSafety.rolledBack')); await loadAll() } } })
}
/** 处理 refreshCache 相关的页面状态与交互。 */
async function refreshCache() {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ comment: t('contentSafety.audit.refreshCache') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('cache', () => contentSafety.refreshCache(body), {
    busy: refreshingCache, apply: async () => { ElMessage.success(t('contentSafety.cacheRefreshed')); await loadWorkspace() },
  })
}
// 文本预检超时 120s，只预览不落库
async function runTextPreview() {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 预览可能调用外部模型，组件未授权时不产生外部请求。
  if (!await licenseGate.ensure('security.content_safety')) return ElMessage.warning(licenseGate.reason('security.content_safety'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ ...previewForm, comment: t('contentSafety.audit.textPreview') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 previewResult.value 的阶段状态，使后续读取反映本次处理结果
  previewResult.value = null
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('preview', () => contentSafety.previewText(body), {
    busy: previewing, apply: result => { previewResult.value = result },
    failed: error => { previewResult.value = error.response?.data?.data || null },
  })
}
/** 保存上传组件提供的原始文件，供预览动作读取。 */
function handleFileChange(uploadFile) { previewFile.value = uploadFile.raw }
/** 提交当前文件预览请求，并在无文件时保持空操作。 */
async function runFilePreview() {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 文件预览与文本预览使用同一准入能力。
  if (!await licenseGate.ensure('security.content_safety')) return ElMessage.warning(licenseGate.reason('security.content_safety'))
  // 根据当前状态选择对应的界面或交互分支。
  if (!workspaceReady.value || !previewFile.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const form = new FormData()
  // 通过 form.append 完成 ContentSafetyOperations 此阶段的边界操作
  form.append('file', previewFile.value)
  // 通过 form.append 完成 ContentSafetyOperations 此阶段的边界操作
  form.append('stage', previewForm.stage)
  // 通过 form.append 完成 ContentSafetyOperations 此阶段的边界操作
  form.append('model', previewForm.model)
  // 通过 form.append 完成 ContentSafetyOperations 此阶段的边界操作
  form.append('protocol', previewForm.protocol)
  // 通过 form.append 完成 ContentSafetyOperations 此阶段的边界操作
  form.append('policy_version', previewForm.policy_version)
  // 通过 form.append 完成 ContentSafetyOperations 此阶段的边界操作
  form.append('comment', t('contentSafety.audit.filePreview'))
  // 根据当前状态选择对应的界面或交互分支。
  if (auth.isAdmin) form.append('enterprise_id', String(enterpriseId.value))
  // 同步 previewResult.value 的阶段状态，使后续读取反映本次处理结果
  previewResult.value = null
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('preview', () => contentSafety.previewFile(form), {
    busy: previewing, apply: result => { previewResult.value = result },
    failed: error => { previewResult.value = error.response?.data?.data || null },
  })
}
/** 处理 diagnose 相关的页面状态与交互。 */
async function diagnose(row) {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 外部供应商诊断会发起计费请求，先检查最新页面授权。
  if (!await licenseGate.ensure('security.content_safety')) return ElMessage.warning(licenseGate.reason('security.content_safety'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ comment: t('contentSafety.audit.diagnose') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body || !workspace.providers.includes(row)) return
  // 同步 diagnosingId.value 的阶段状态，使后续读取反映本次处理结果
  diagnosingId.value = row.id
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped('diagnose', () => contentSafety.diagnoseProvider(row.id, body), {
    apply: result => { diagnosingId.value = null; ElMessage.success(`${result.status}: ${result.latency_ms} ms`) },
    failed: error => { diagnosingId.value = null; errorMessage.value = error?.message || t('contentSafety.loadFailed') },
  })
}
/** 处理 saveCredential 相关的页面状态与交互。 */
async function saveCredential(row) {
  // 根据 auth、isAdmin 区分处理路径，只推进当前适用的逻辑
  if (auth.isAdmin) return
  // 凭据轮换是内容安全供应商配置变更。
  if (!await licenseGate.ensure('security.content_safety')) return ElMessage.warning(licenseGate.reason('security.content_safety'))
  // 根据当前状态选择对应的界面或交互分支。
  if (!workspaceReady.value || !workspace.providers.includes(row)) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const apiKey = String(row.api_key || '').trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (!apiKey) {
    // 同步 row.api_key_error 的阶段状态，使后续读取反映本次处理结果
    row.api_key_error = t('common.pleaseInput', { field: 'API Key' })
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = scopedBody({ api_key: apiKey, comment: t('contentSafety.audit.credential') })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 通过 runScoped 完成 ContentSafetyOperations 此阶段的边界操作
  await runScoped(`credential:${row.id}`, () => contentSafety.updateProviderCredential(row.id, body), {
    apply: () => {
      // 同步 row.api_key 的阶段状态，使后续读取反映本次处理结果
      row.api_key = ''
      // 同步 row.api_key_error 的阶段状态，使后续读取反映本次处理结果
      row.api_key_error = ''
      // 同步 row.credential_configured 的阶段状态，使后续读取反映本次处理结果
      row.credential_configured = true
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('contentSafety.credentialSaved'))
    },
  })
}
/** 处理 addDetectionRule 相关的页面状态与交互。 */
function addDetectionRule() { if (!contentSafetyAllowed.value) return; workspace.detection_rules.push({ name: `rule-${workspace.detection_rules.length + 1}`, description: '', rule_type: 'keyword', pattern: '', scope: 'input', action: 'block', category: '', severity: 'medium', priority: 0, enabled: true }) }
/** 处理 addMaskingRule 相关的页面状态与交互。 */
function addMaskingRule() { if (!contentSafetyAllowed.value) return; workspace.masking_rules.push({ name: `mask-${workspace.masking_rules.length + 1}`, rule_type: 'regex', pattern: '', replacement: '****', mask_mode: 'full', priority: 0, is_active: true }) }
/** 处理 addCelRule 相关的页面状态与交互。 */
function addCelRule() { if (!contentSafetyAllowed.value) return; workspace.cel_rules.push({ name: `cel-${workspace.cel_rules.length + 1}`, description: '', expression: '', scope: 'input', action: 'block', severity: 'medium', priority: 0, enabled: true }) }
/** 处理 addProvider 相关的页面状态与交互。 */
function addProvider() { if (!contentSafetyAllowed.value) return; workspace.providers.push({ provider: `provider-${workspace.providers.length + 1}`, public_config: { tier: 'cloud', endpoint: '', timeout_ms: 30000 }, enabled: false }) }
/** 处理 handleTabChange 相关的页面状态与交互。 */
function handleTabChange(tab) { if (tab === 'events') loadEvents(); if (tab === 'statistics') loadStatistics() }

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(enterpriseId, handleEnterpriseChange, { flush: 'sync' })
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(async () => { await licenseGate.refresh(); await loadAll() })
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => lifecycle.reset())
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.policy-help { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 13px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 16px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
/* 将下列呈现约束限定到 .license-alert，避免影响其他区域 */
.license-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 12px; }
/* 将下列呈现约束限定到 .license-editor，避免影响其他区域 */
.license-editor { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 0; }
/* 将下列呈现约束限定到 .event-rule + .event-rule，避免影响其他区域 */
.event-rule + .event-rule { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 10px; }
/* 将下列呈现约束限定到 .event-rule-detail，避免影响其他区域 */
.event-rule-detail { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-wrap: anywhere; }
/* 将下列呈现约束限定到 .enterprise-select，避免影响其他区域 */
.enterprise-select{/* 约束元素尺寸，使此区域遵守容器的空间分配 */width:240px}/* 将下列呈现约束限定到 .status-grid，避免影响其他区域 */.status-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(4,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:14px;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .status-grid :deep(.el-card__body)，避免影响其他区域 */.status-grid :deep(.el-card__body){/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 约束元素尺寸，使此区域遵守容器的空间分配 */min-height:92px;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */flex-direction:column;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:center;/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:8px}/* 将下列呈现约束限定到 .status-grid span，避免影响其他区域 */.status-grid span{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--el-text-color-secondary)}/* 将下列呈现约束限定到 .status-grid strong，避免影响其他区域 */.status-grid strong{/* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */font-size:24px}/* 将下列呈现约束限定到 .danger，避免影响其他区域 */.danger{/* 用视觉边界区分此元素及其状态，保持组件层级清晰 */color:var(--el-color-danger)}/* 将下列呈现约束限定到 .workspace-tabs，避免影响其他区域 */.workspace-tabs{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:4px}/* 将下列呈现约束限定到 .policy-grid，避免影响其他区域 */.policy-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(2,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:0 18px}/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */.span-2{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-column:span 2}/* 将下列呈现约束限定到 .table-actions，避免影响其他区域 */.table-actions{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:flex;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */justify-content:flex-end;/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:12px}/* 将下列呈现约束限定到 .credential-form-item，避免影响其他区域 */.credential-form-item{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:0}/* 将下列呈现约束限定到 .preview-grid,.statistics-tables，避免影响其他区域 */.preview-grid,.statistics-tables{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */display:grid;/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(2,minmax(0,1fr));/* 统一布局成员之间的间隔，避免各项自行补齐间距 */gap:16px}/* 将下列呈现约束限定到 .preview-grid pre，避免影响其他区域 */.preview-grid pre{/* 约束元素尺寸，使此区域遵守容器的空间分配 */max-height:560px;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */overflow:auto;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */white-space:pre-wrap;/* 定义内容超出可用区域时的呈现边界，保持布局可控 */word-break:break-word}/* 将下列呈现约束限定到 .file-preview，避免影响其他区域 */.file-preview{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:18px 0 10px}/* 将下列呈现约束限定到 .filter-card,.chart-card,.cache-card,.diff-card，避免影响其他区域 */.filter-card,.chart-card,.cache-card,.diff-card{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-bottom:16px}/* 将下列呈现约束限定到 .chart-card，避免影响其他区域 */.chart-card{/* 约束元素尺寸，使此区域遵守容器的空间分配 */height:340px}/* 将下列呈现约束限定到 .chart-card :deep(.el-card__body)，避免影响其他区域 */.chart-card :deep(.el-card__body){/* 约束元素尺寸，使此区域遵守容器的空间分配 */height:300px}/* 将下列呈现约束限定到 .cache-refresh，避免影响其他区域 */.cache-refresh{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:14px}/* 将下列呈现约束限定到 .statistics-grid，避免影响其他区域 */.statistics-grid{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:repeat(3,minmax(0,1fr))}/* 将下列呈现约束限定到 .diff-card，避免影响其他区域 */.diff-card{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin-top:16px}/* 将下列呈现约束限定到 .diff-tag，避免影响其他区域 */.diff-tag{/* 控制与相邻内容的外部间距，维持此布局的对齐关系 */margin:0 8px 8px 0}/* 把下列样式限定在 @media 声明的作用范围内 */@media(max-width:1000px){/* 将下列呈现约束限定到 .status-grid,.policy-grid,.preview-grid,.statistics-tables，避免影响其他区域 */.status-grid,.policy-grid,.preview-grid,.statistics-tables{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-template-columns:1fr}/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */.span-2{/* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */grid-column:auto}}
</style>

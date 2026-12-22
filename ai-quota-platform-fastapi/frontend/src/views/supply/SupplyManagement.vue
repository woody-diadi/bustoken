<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    layout="domain-page"
    :title="t('supply.title')"
    :subtitle="t('supply.description')"
    :initial-loading="initialLoading"
    :busy="loading"
    :error-message="errorMessage"
    @retry="loadAll"
  >
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #before>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <BreadcrumbBar :items="[{ label: t('menu.groups.supply') }, { label: t('supply.title') }]" />
    </template>
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect
        v-if="auth.isAdmin"
        v-model="enterpriseId"
        :load-options="enterpriseLookup"
        :placeholder="t('supply.enterpriseId')"
        class="enterprise-select"
        @change="handleEnterpriseChange"
      />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :aria-label="t('supply.refresh')" @click="loadAll" />
    </template>

    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !canConfigureSupply 时显示 --><el-alert
      v-if="!canConfigureSupply"
      type="info"
      :closable="false"
      show-icon
      :title="t('supply.fe03.readOnlyTitle')"
      :description="t('supply.fe03.readOnlyDescription')"
      class="scope-alert"
    />

    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 tab --><el-tabs v-model="tab" class="supply-tabs">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.tabs.providers')" name="providers">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="filters">
            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 providerFilters.keyword；处理 keyup 事件 --><el-input v-model="providerFilters.keyword" clearable :placeholder="t('supply.fe03.searchProviders')" @keyup.enter="loadProviders" />
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 providerFilters.status；处理 change 事件 --><el-select v-model="providerFilters.status" clearable :placeholder="t('supply.columns.status')" @change="loadProviders">
              <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('supply.options.status.active')" value="active" />
              <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('supply.options.status.inactive')" value="disabled" />
            </el-select>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="loadProviders">{{ t('common.search') }}</el-button>
          </div>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigureSupply 时显示；处理 click 事件 --><el-button v-if="canConfigureSupply" type="primary" :icon="Plus" @click="openProvider()">{{ t('supply.actions.newProvider') }}</el-button>
        </TableToolbar>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="providers" row-key="id" stripe>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('supply.columns.name')" min-width="150" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('supply.columns.code')" min-width="130" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="provider_type" :label="t('supply.columns.type')" min-width="140" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fields.supportedProtocols')" min-width="210"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描；按 protocol in row.adapter_config?.supported_protocols ||… 重复渲染 --><el-tag v-for="protocol in row.adapter_config?.supported_protocols || []" :key="protocol" size="small" effect="plain" class="protocol-tag">{{ valueLabel('clientProtocol', protocol) }}</el-tag><!-- 用 span 组织此区域的内容层级与展示边界；在 !row.adapter_config?.supported_protocols?.length 时显示 --><span v-if="!row.adapter_config?.supported_protocols?.length">-</span></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="api_base_url" :label="t('supply.columns.apiAddress')" min-width="220"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 EllipsisText 组织此区域的内容层级与展示边界 --><EllipsisText :value="row.api_base_url" /></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.scope')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag effect="plain">{{ valueLabel('scope', row.scope) }}</el-tag></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 canConfigureSupply && canMutateRow(row) 时显示；处理 change 事件 --><el-switch v-if="canConfigureSupply && canMutateRow(row)" :model-value="row.status === 'active'" :loading="statusUpdatingKey === `provider:${row.id}`" @change="enabled => toggleProvider(row, enabled)" /><!-- 用 BooleanStatusTag 组织此区域的内容层级与展示边界 --><BooleanStatusTag v-else :active="row.status === 'active'" /></template></el-table-column>
          <!-- 图标按钮不传默认文字插槽，保证圆形图标居中；只读角色保留文字入口。 -->
          <el-table-column :label="t(canConfigureSupply ? 'supply.columns.operation' : 'workspace.models')" width="170" :fixed="canConfigureSupply ? 'right' : false">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 canConfigureSupply && canMutateRow(row) 时显示 --><template v-if="canConfigureSupply && canMutateRow(row)"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Edit" circle :aria-label="t('common.edit')" @click="openProvider(row)" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" circle type="danger" plain :aria-label="t('common.delete')" @click="deleteProvider(row)" /></template>
              <!-- 在交互附近补充说明，减少主界面的持续文案占用 --><el-tooltip :content="configurationHint(row)" placement="top"><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="configuration-action"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigureSupply 时显示；处理 click 事件 --><el-button v-if="canConfigureSupply" :icon="Cpu" circle type="primary" :disabled="!configurationAvailable(row)" :aria-label="t('workspace.models')" @click="openConfiguration(row)" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button v-else link type="primary" :disabled="!configurationAvailable(row)" :aria-label="t('workspace.models')" @click="openConfiguration(row)">{{ t('workspace.configure') }}</el-button></span></el-tooltip>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 providerPage.page；绑定 providerPage.pageSize；处理 change 事件 --><AppPagination v-model:page="providerPage.page" v-model:page-size="providerPage.pageSize" :total="providerPage.total" @change="loadProviders" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.tabs.accounts')" name="accounts">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="filters filters--wide">
            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountFilters.keyword；处理 keyup 事件 --><el-input v-model="accountFilters.keyword" clearable :placeholder="t('supply.fe03.searchAccounts')" @keyup.enter="loadAccounts" />
            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountFilters.providerId；处理 change 事件 --><LazyRemoteSelect v-model="accountFilters.providerId" :load-options="providerLookup" :placeholder="t('supply.filters.provider')" @change="loadAccounts" />
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountFilters.availabilityMode；处理 change 事件 --><el-select v-model="accountFilters.availabilityMode" clearable :placeholder="t('supply.fe03.availabilityMode')" @change="loadAccounts">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in AVAILABILITY_MODES 重复渲染 --><el-option v-for="value in AVAILABILITY_MODES" :key="value" :label="valueLabel('availabilityMode', value)" :value="value" />
            </el-select>
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountFilters.manualStatus；处理 change 事件 --><el-select v-model="accountFilters.manualStatus" clearable :placeholder="t('supply.columns.status')" @change="loadAccounts">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in MANUAL_STATUSES 重复渲染 --><el-option v-for="value in MANUAL_STATUSES" :key="value" :label="valueLabel('manualStatus', value)" :value="value" />
            </el-select>
          </div>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="auth.isAdmin && !enterpriseId" @click="workspaceRouter.push({ name: 'AccountHealthSettings', query: enterpriseQuery })">{{ t('accountHealth.title') }}</el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigureSupply 时显示；处理 click 事件 --><el-button v-if="canConfigureSupply" type="primary" :icon="Plus" @click="openAccount()">{{ t('supply.actions.newAccount') }}</el-button>
          </div>
        </TableToolbar>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 accountGroups.length 时显示 --><div v-if="accountGroups.length" class="account-groups">
          <!-- 用 section 组织此区域的内容层级与展示边界；按 group in accountGroups 重复渲染 --><section v-for="group in accountGroups" :key="group.providerId" class="account-group">
            <!-- Group expansion preserves pagination and avoids replacing the supplier layout. -->
            <div class="account-group__head">
              <!-- 提供原生操作入口，事件与可用状态由此处声明；处理 click 事件 --><button class="account-group__toggle" :aria-expanded="!collapsedProviders[group.providerId]" :aria-label="t(collapsedProviders[group.providerId] ? 'supply.query.expand' : 'supply.query.collapse', { name: group.name })" @click="collapsedProviders[group.providerId] = !collapsedProviders[group.providerId]">{{ collapsedProviders[group.providerId] ? '▸' : '▾' }}</button>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-group__dot" aria-hidden="true" />
              <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong class="account-group__name">{{ group.name }}</strong>
              <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 group.mode 时显示 --><el-tag v-if="group.mode" effect="plain" size="small">{{ valueLabel('availabilityMode', group.mode) }}</el-tag>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="account-group__meta">{{ t('supply.quotaPreview.groupMeta', { count: group.accounts.length }) }}</span>
            </div>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-show="!collapsedProviders[group.providerId]" :data="group.accounts" row-key="id" stripe>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.account')" min-width="180">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <div class="account-name">{{ row.account_label }}</div>
                  <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="account-sub">{{ t('supply.fields.quotaSource') }} · {{ quotaSourceName(row.quota_source_id) }}</div>
                  <!-- 用 div 组织此区域的内容层级与展示边界；在 row.scope === 'system' 时显示 --><div v-if="row.scope === 'system'" class="account-sub">{{ t('supply.fe03.approved') }} · #{{ row.system_zero_cost_approved_by_user_id }}</div>
                </template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('subscriptions.product')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 div 组织此区域的内容层级与展示边界 --><div>{{ row.subscription_product?.name || '-' }}</div><!-- 用 div 组织此区域的内容层级与展示边界；在 row.current_subscription_version 时显示 --><div v-if="row.current_subscription_version" class="account-sub">v{{ row.current_subscription_version.product_version_no }} · {{ row.current_subscription_version.subscription_amount }} {{ row.current_subscription_version.payment_currency }}</div><!-- 用 div 组织此区域的内容层级与展示边界；在 row.pending_subscription_version 时显示 --><div v-if="row.pending_subscription_version" class="account-sub">{{ t('subscriptions.nextCycle') }} v{{ row.pending_subscription_version.product_version_no }}</div></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.credentials')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('authScheme', row.auth_scheme) }}</template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.quota')" min-width="280"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 AccountQuotaMeters 组织此区域的内容层级与展示边界；处理 inspect 事件 --><AccountQuotaMeters :account="row" @inspect="quotaDrawerAccount = row" /></template></el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 canConfigureSupply && canMutateRow(row) && ['en… 时显示；处理 change 事件 --><el-switch v-if="canConfigureSupply && canMutateRow(row) && ['enabled', 'disabled'].includes(row.manual_status)" :model-value="row.manual_status === 'enabled'" :loading="statusUpdatingKey === `account:${row.id}`" @change="enabled => toggleAccount(row, enabled)" /><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag v-else :type="row.manual_status === 'enabled' ? 'success' : 'warning'">{{ valueLabel('manualStatus', row.manual_status) }}</el-tag></template></el-table-column>
              <!-- 六个圆形按钮及间距均留在固定操作栏内，避免模型入口挤出表格。 -->
              <el-table-column :label="t('supply.columns.operation')" width="252" fixed="right">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <div class="account-actions">
                    <!-- 账号入口使用真实供应商 ID，同时保留来源账号和资源归属。 -->
                    <el-tooltip :content="configurationHint(row)" placement="top"><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="configuration-action"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Cpu" circle type="primary" :disabled="!configurationAvailable(row)" :aria-label="t('workspace.models')" @click="openConfiguration({ ...row, id: row.provider_id }, row.id)" /></span></el-tooltip>
                    <!-- 在交互附近补充说明，减少主界面的持续文案占用 --><el-tooltip :content="t('supply.fe03.supplyDetail')" placement="top" :trigger="['hover', 'focus']" :trigger-keys="[]" :show-after="200">
                      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="DataAnalysis" circle :aria-label="t('supply.fe03.supplyDetail')" @click="openSupplyDetail(row)" />
                    </el-tooltip>
                    <!-- 在交互附近补充说明，减少主界面的持续文案占用；在 canConfigureSupply && canFetchQuota(row) 时显示 --><el-tooltip v-if="canConfigureSupply && canFetchQuota(row)" :content="t('supply.actions.queryQuota')" placement="top" :trigger="['hover', 'focus']" :trigger-keys="[]" :show-after="200">
                      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :loading="refreshingAccountId === row.id" :aria-label="t('supply.actions.queryQuota')" @click="refreshAccountQuota(row)" />
                    </el-tooltip>
                    <!-- 在交互附近补充说明，减少主界面的持续文案占用；在 canConfigureSupply && canMutateRow(row) 时显示 --><el-tooltip v-if="canConfigureSupply && canMutateRow(row)" :content="t('common.edit')" placement="top" :trigger="['hover', 'focus']" :trigger-keys="[]" :show-after="200">
                      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Edit" circle :aria-label="t('common.edit')" @click="openAccount(row)" />
                    </el-tooltip>
                    <!-- 在交互附近补充说明，减少主界面的持续文案占用；在 canConfigureSupply && canMutateRow(row) 时显示 --><el-tooltip v-if="canConfigureSupply && canMutateRow(row)" :content="t('common.delete')" placement="top" :trigger="['hover', 'focus']" :trigger-keys="[]" :show-after="200">
                      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" circle type="danger" plain :aria-label="t('common.delete')" @click="deleteAccount(row)" />
                    </el-tooltip>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </section>
        </div>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-else :data="accounts" row-key="id">
          <!-- 无操作栏的账号表保留独立列，但不能将账号主键当成供应商主键。 -->
          <el-table-column :label="t('workspace.models')" width="170"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 在交互附近补充说明，减少主界面的持续文案占用 --><el-tooltip :content="configurationHint(row)" placement="top"><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="configuration-action"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="primary" :disabled="!configurationAvailable(row)" :aria-label="t('workspace.models')" @click="openConfiguration({ ...row, id: row.provider_id }, row.id)">{{ t('workspace.configure') }}</el-button></span></el-tooltip></template></el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 accountPage.page；绑定 accountPage.pageSize；处理 change 事件 --><AppPagination v-model:page="accountPage.page" v-model:page-size="accountPage.pageSize" :total="accountPage.total" @change="loadAccounts" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.tabs.pools')" name="pools">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.counts.pools', { count: poolPage.total }) }}</span>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigureSupply 时显示；处理 click 事件 --><el-button v-if="canConfigureSupply" type="primary" :icon="Plus" @click="openPool()">{{ t('supply.actions.newPool') }}</el-button>
        </TableToolbar>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="pools" row-key="id" stripe>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fields.supportedModels')" min-width="200"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 div 组织此区域的内容层级与展示边界；按 model in row.supported_models || [] 重复渲染 --><div v-for="model in row.supported_models || []" :key="model.remote_model_id">{{ model.remote_model_id }} · {{ model.qualified_account_count }}</div></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('supply.columns.name')" min-width="160" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('supply.columns.code')" min-width="130" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.provider')" min-width="140"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row.provider_id) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="routing_policy" :label="t('supply.columns.routingPolicy')" min-width="150"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('routingPolicy', row.routing_policy) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.status')" width="100"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 canConfigureSupply && canMutateRow(row) 时显示；处理 change 事件 --><el-switch v-if="canConfigureSupply && canMutateRow(row)" :model-value="row.status === 'active'" :loading="statusUpdatingKey === `pool:${row.id}`" @change="enabled => togglePool(row, enabled)" /><!-- 用 BooleanStatusTag 组织此区域的内容层级与展示边界 --><BooleanStatusTag v-else :active="row.status === 'active'" /></template></el-table-column>
          <!-- 调度池始终有操作栏，模型入口归入该栏并跳转到池所属供应商。 -->
          <el-table-column :label="t('supply.columns.operation')" width="212">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Grid" circle @click="openPoolDetail(row)" />
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 canConfigureSupply && canMutateRow(row) 时显示 --><template v-if="canConfigureSupply && canMutateRow(row)"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Edit" circle :aria-label="t('common.edit')" @click="openPool(row)" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" circle type="danger" plain :aria-label="t('common.delete')" @click="deletePool(row)" /></template>
              <!-- 在交互附近补充说明，减少主界面的持续文案占用 --><el-tooltip :content="configurationHint(row)" placement="top"><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="configuration-action"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Cpu" circle type="primary" :disabled="!configurationAvailable(row)" :aria-label="t('workspace.models')" @click="openConfiguration({ ...row, id: row.provider_id })" /></span></el-tooltip>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 poolPage.page；绑定 poolPage.pageSize；处理 change 事件 --><AppPagination v-model:page="poolPage.page" v-model:page-size="poolPage.pageSize" :total="poolPage.total" @change="loadPools" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.fe03.providerCaps')" name="caps">
        <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="filters">
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 capFilters.scopeType；处理 change 事件 --><el-select v-model="capFilters.scopeType" clearable :placeholder="t('supply.fe03.scopeType')" @change="loadCapPolicies">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in PROVIDER_CAP_SCOPE_TYPES 重复渲染 --><el-option v-for="value in PROVIDER_CAP_SCOPE_TYPES" :key="value" :label="valueLabel('capScope', value)" :value="value" />
            </el-select>
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 capFilters.status；处理 change 事件 --><el-select v-model="capFilters.status" clearable :placeholder="t('supply.columns.status')" @change="loadCapPolicies">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 value in PROVIDER_CAP_POLICY_STATUSES 重复渲染 --><el-option v-for="value in PROVIDER_CAP_POLICY_STATUSES" :key="value" :label="valueLabel('capStatus', value)" :value="value" />
            </el-select>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="projectionDrawer = true; loadCapUsage()">{{ t('supply.fe03.projectionQuery') }}</el-button>
          </div>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigureSupply 时显示；处理 click 事件 --><el-button v-if="canConfigureSupply" type="primary" :icon="Plus" @click="openCapPolicy()">{{ t('supply.fe03.newPolicy') }}</el-button>
        </TableToolbar>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="capPolicies" row-key="id" stripe>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fe03.scopeType')" width="130"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('capScope', row.scope_type) }}</template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="scope_id" :label="t('supply.fe03.scopeObject')" width="130" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="version_no" :label="t('supply.columns.version')" width="90" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fe03.ratios')" min-width="260"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="ratio-tags"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描；按 line in row.lines || [] 重复渲染 --><el-tag v-for="line in row.lines || []" :key="line.provider_id" effect="plain">{{ providerName(line.provider_id) }} {{ formatPercentRatio(line.ratio) }}</el-tag></div></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fe03.ratioTotal')" width="120"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="ratioIsOne(row.lines) ? 'success' : 'danger'">{{ formatPercentRatio(row.ratio_total || ratioTotal(row.lines)) }}</el-tag></template></el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="effective_from_cycle_key" :label="t('supply.fe03.effectiveNextCycle')" min-width="170" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.status')" width="110"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag>{{ valueLabel('capStatus', row.status) }}</el-tag></template></el-table-column>
          <!-- 仅草稿有编辑和发布操作；比例策略不提供无关的模型配置入口。 -->
          <el-table-column v-if="canConfigureSupply && capPolicies.some(policy => policy.status === 'draft')" :label="t('supply.columns.operation')" width="160">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 row.status === 'draft' 时显示 --><template v-if="row.status === 'draft'"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text @click="openCapPolicy(row)">{{ t('common.edit') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text type="primary" :disabled="!ratioIsOne(row.lines)" @click="publishCapPolicy(row)">{{ t('supply.fe03.publish') }}</el-button></template>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 capPage.page；绑定 capPage.pageSize；处理 change 事件 --><AppPagination v-model:page="capPage.page" v-model:page-size="capPage.pageSize" :total="capPage.total" @change="loadCapPolicies" />
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" show-icon :title="t('supply.fe03.capInheritanceHelp')" class="section-alert" />
      </el-tab-pane>

      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.tabs.quotaSources')" name="quota-sources">
        <!-- 用 QuotaSourceManager 组织此区域的内容层级与展示边界；处理 changed 事件 --><QuotaSourceManager :sources="quotaSources" :provider-name="providerName" :presets="quotaSourcePresets" :enterprise-id="enterpriseId" :can-configure="canConfigureSupply" @changed="loadQuotaSources" />
      </el-tab-pane>
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('localInference.tab')" name="local-inference">
        <!-- 用 LocalInferencePanel 组织此区域的内容层级与展示边界 --><LocalInferencePanel :enterprise-id="enterpriseId" :can-configure="canConfigureSupply" />
      </el-tab-pane>
    </el-tabs>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 providerDialog --><el-dialog v-model="providerDialog" :title="providerForm.id ? t('supply.dialogs.editProvider') : t('supply.dialogs.newProvider')" width="620px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !providerForm.id 时显示 --><el-form-item v-if="!providerForm.id" class="span-2"><!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 providerForm.creation_mode --><el-segmented v-model="providerForm.creation_mode" :options="providerModeOptions" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !providerForm.id && providerForm.creation_mode … 时显示 --><el-form-item v-if="!providerForm.id && providerForm.creation_mode === 'builtin'" class="span-2" :label="t('subscriptions.builtinProvider')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 providerForm.builtin_provider_code --><el-select v-model="providerForm.builtin_provider_code" filterable><!-- 向所属选择控件声明一个可选值及其展示内容；按 preset in builtinProviderPresets 重复渲染 --><el-option v-for="preset in builtinProviderPresets" :key="preset.code" :label="preset.name" :value="preset.code"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ preset.name }}</span><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="option-hint">{{ preset.provider_code }}</span></el-option></el-select></el-form-item>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 providerForm.id || providerForm.creation_mode =… 时显示 --><template v-if="providerForm.id || providerForm.creation_mode === 'custom'">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-form-item :label="t('supply.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 providerForm.name --><el-input v-model="providerForm.name" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 providerForm.code --><el-input v-model="providerForm.code" :disabled="!!providerForm.id" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.providerType')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 providerForm.provider_type；处理 change 事件 --><el-select v-model="providerForm.provider_type" :disabled="!!providerForm.id" @change="handleProviderTypeChange"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in REMOTE_PROVIDER_TYPES 重复渲染 --><el-option v-for="value in REMOTE_PROVIDER_TYPES" :key="value" :label="valueLabel('providerType', value)" :value="value" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('supply.fields.supportedProtocols')"><!-- 用 el-checkbox-group 组织此区域的内容层级与展示边界；绑定 providerForm.supported_client_types --><el-checkbox-group v-model="providerForm.supported_client_types"><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；按 protocol in CLIENT_PROTOCOLS 重复渲染 --><el-checkbox v-for="protocol in CLIENT_PROTOCOLS" :key="protocol" :value="protocol">{{ valueLabel('clientProtocol', protocol) }}</el-checkbox></el-checkbox-group></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('supply.fields.apiBaseUrl')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 providerForm.api_base_url --><el-input v-model="providerForm.api_base_url" /></el-form-item>
        </template>
        <!-- 超时须填写完整合法整数，错误原文由控件提示并由保存入口拒绝。 -->
        <el-form-item :label="t('supply.fields.requestTimeout')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 providerForm.request_timeout_ms --><NumericInput v-model="providerForm.request_timeout_ms" required :min="100" :max="300000" :precision="0" /></el-form-item>
      </div><!-- 用 el-collapse 组织此区域的内容层级与展示边界；在 providerForm.id || providerForm.creation_mode =… 时显示 --><el-collapse v-if="providerForm.id || providerForm.creation_mode === 'custom'"><!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="t('simplification.advancedProvider')" name="protocol"><!-- 用 ProtocolHeadersEditor 组织此区域的内容层级与展示边界；绑定 providerForm.adapter_config.protocol_headers --><ProtocolHeadersEditor v-model="providerForm.adapter_config.protocol_headers" :disabled="savingProvider" /></el-collapse-item></el-collapse></el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="providerDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="savingProvider" :disabled="savingProvider" @click="saveProvider(false)">{{ t('supply.actions.save') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="savingProvider" :disabled="savingProvider" @click="saveProvider(true)">{{ t('workspace.saveAndConfigure') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 accountDialog --><el-dialog v-model="accountDialog" :title="accountForm.id ? t('supply.dialogs.editAccount') : t('supply.dialogs.newAccount')" width="820px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form ref="accountFormRef" :model="accountForm" :rules="accountRules" label-position="top" scroll-to-error>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.columns.provider')" prop="provider_id"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountForm.provider_id；处理 change 事件 --><LazyRemoteSelect v-model="accountForm.provider_id" :load-options="providerLookup" :selected-options="accountProviderSelectedOptions" :disabled="!!accountForm.id" @change="handleAccountProviderChange" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('supply.fe03.accountPools')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountForm.pool_ids --><LazyRemoteSelect :key="`account-pools-${accountForm.provider_id || 'none'}`" v-model="accountForm.pool_ids" :load-options="accountPoolLookup" :selected-options="accountPoolSelectedOptions" :disabled="!accountForm.provider_id" multiple /></el-form-item>
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accountForm.provider_id 时显示 --><el-alert v-if="accountForm.provider_id" class="span-2" type="info" :closable="false" :title="t('supply.messages.defaultPoolAutoManaged')" />
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.accountLabel')" prop="account_label"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.account_label --><el-input v-model="accountForm.account_label" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.availabilityMode')" prop="availability_mode"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountForm.availability_mode；处理 change 事件 --><el-select v-model="accountForm.availability_mode" @change="handleAccountAvailabilityModeChange"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in AVAILABILITY_MODES 重复渲染 --><el-option v-for="value in AVAILABILITY_MODES" :key="value" :label="valueLabel('availabilityMode', value)" :value="value" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.availability_mode !== 'unlimited' 时显示 --><el-form-item v-if="accountForm.availability_mode !== 'unlimited'" class="span-2" :label="t('supply.fields.quotaSource')" prop="quota_source_id"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountForm.quota_source_id --><el-select v-model="accountForm.quota_source_id" filterable clearable><!-- 向所属选择控件声明一个可选值及其展示内容；按 source in matchingQuotaSources 重复渲染 --><el-option v-for="source in matchingQuotaSources" :key="source.id" :value="source.id" :label="source.name"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ source.name }}</span><!-- 用 span 组织此区域的内容层级与展示边界 --><span class="option-hint">{{ valueLabel('acquisitionMode', source.acquisition_mode) }}</span></el-option></el-select></el-form-item>
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accountForm.availability_mode !== 'unlimited' &… 时显示 --><el-alert v-if="accountForm.availability_mode !== 'unlimited' && !matchingQuotaSources.length" class="span-2" type="warning" :closable="false" :title="t('supply.messages.quotaSourceRequiredHelp')" />
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.scope === 'enterprise' 时显示 --><el-form-item v-if="accountForm.scope === 'enterprise'" :label="t('subscriptions.product')" prop="subscription_product_id">
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountForm.subscription_product_id --><el-select v-model="accountForm.subscription_product_id" filterable :loading="loadingSubscriptionProducts" :disabled="!accountForm.provider_id">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 product in subscriptionProducts 重复渲染 --><el-option v-for="product in subscriptionProducts" :key="product.id" :value="product.id" :label="product.name" :disabled="!isAccountProductAvailable(product)">
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ product.name }}</span>
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="option-hint">
                  <!-- The product label and commercial amount identify ordinary subscriptions. -->
                  <template v-if="product.status !== 'active'"> · {{ t('subscriptions.inactive') }}</template>
                  <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 product.published_version 时显示 --><template v-else-if="product.published_version"> · {{ product.published_version.subscription_amount }} {{ product.published_version.payment_currency }}</template>
                  <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else> · {{ t('subscriptions.unpublished') }}</template>
                </span>
              </el-option>
            </el-select>
          </el-form-item>
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accountFormIsGo && accountForm.scope === 'enter… 时显示 --><el-alert v-if="accountFormIsGo && accountForm.scope === 'enterprise' && accountForm.provider_id && !loadingSubscriptionProducts && !availableAccountProducts.length && (!accountForm.id || accountProductChanged)" class="span-2" type="warning" :closable="false" :title="t('subscriptions.publishRequired')" />
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.id && accountProductChanged 时显示 --><el-form-item v-if="accountForm.id && accountProductChanged" :label="t('subscriptions.activationMode')"><!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 accountForm.activation_mode --><el-segmented v-model="accountForm.activation_mode" :options="accountActivationOptions" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.purchaseTier')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.purchase_tier --><el-input v-model="accountForm.purchase_tier" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.authScheme')" prop="auth_scheme"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountForm.auth_scheme --><el-select v-model="accountForm.auth_scheme" :disabled="!!accountForm.id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ['api_key', 'none'] 重复渲染 --><el-option v-for="value in ['api_key', 'none']" :key="value" :label="valueLabel('authScheme', value)" :value="value" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.auth_scheme === 'api_key' 时显示 --><el-form-item v-if="accountForm.auth_scheme === 'api_key'" :label="t('supply.fields.apiKey')" prop="api_key"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.api_key --><el-input v-model="accountForm.api_key" type="password" show-password autocomplete="new-password" :placeholder="accountForm.id ? t('supply.fe03.apiKeyKeepHint') : ''" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.auth_scheme === 'api_key' 时显示 --><el-form-item v-if="accountForm.auth_scheme === 'api_key'" :label="t('supply.fe03.apiKeyPlacement')" prop="api_key_placement"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountForm.api_key_placement --><el-select v-model="accountForm.api_key_placement"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="Header" value="header" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="Query" value="query" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.auth_scheme === 'api_key' 时显示 --><el-form-item v-if="accountForm.auth_scheme === 'api_key'" :label="t('supply.fe03.apiKeyParameter')" prop="api_key_parameter"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.api_key_parameter --><el-input v-model="accountForm.api_key_parameter" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.auth_scheme === 'api_key' 时显示 --><el-form-item v-if="accountForm.auth_scheme === 'api_key'" :label="t('supply.fe03.apiKeyPrefix')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.api_key_prefix --><el-input v-model="accountForm.api_key_prefix" placeholder="Bearer " /></el-form-item>
          <!-- 并发和优先级均为必填整数；合法优先级 0 保持有效。 -->
          <el-form-item :label="t('supply.fields.maxConcurrency')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 accountForm.max_concurrency --><NumericInput v-model="accountForm.max_concurrency" required :min="1" :precision="0" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.priority')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 accountForm.priority --><NumericInput v-model="accountForm.priority" required :min="0" :precision="0" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.weight')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.weight --><el-input v-model="accountForm.weight" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 accountForm.id 时显示 --><el-form-item v-if="accountForm.id" :label="t('supply.fields.manualStatus')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountForm.manual_status --><el-select v-model="accountForm.manual_status"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in MANUAL_STATUSES 重复渲染 --><el-option v-for="value in MANUAL_STATUSES" :key="value" :label="valueLabel('manualStatus', value)" :value="value" /></el-select></el-form-item>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 accountForm.scope === 'system' 时显示 --><template v-if="accountForm.scope === 'system'">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-form-item class="span-2" :label="t('supply.fe03.zeroCostReason')" prop="system_zero_cost_reason"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.system_zero_cost_reason --><el-input v-model="accountForm.system_zero_cost_reason" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('supply.fe03.zeroCostPurpose')" prop="system_zero_cost_purpose"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountForm.system_zero_cost_purpose --><el-input v-model="accountForm.system_zero_cost_purpose" /></el-form-item>
          </template>
        </div>

        <!-- 用 el-divider 组织此区域的内容层级与展示边界；在 !accountFormIsGo && accountForm.scope === 'ente… 时显示 --><el-divider v-if="!accountFormIsGo && accountForm.scope === 'enterprise' && !accountUsesSubscriptionProduct" content-position="left">{{ accountForm.id ? t('supply.fe03.costProfile') : t('supply.fe03.firstPoolCostProfile') }}</el-divider>
        <!-- 用 div 组织此区域的内容层级与展示边界；在 !accountFormIsGo && accountForm.scope === 'ente… 时显示 --><div v-if="!accountFormIsGo && accountForm.scope === 'enterprise' && !accountUsesSubscriptionProduct" class="form-grid">
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 accountForm.id 时显示 --><el-alert v-if="accountForm.id" class="span-2" type="info" :closable="false" :title="t('supply.fe03.costChangePublishesVersion')" />
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.pricingStrategy')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 costForm.pricing_strategy --><el-select v-model="costForm.pricing_strategy"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="dimension_rates" :label="t('supply.fe03.dimensionRates')" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="statement_only" :label="t('supply.fe03.statementOnly')" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.settlementCurrency')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 costForm.settlement_currency；处理 change 事件 --><el-select v-model="costForm.settlement_currency" filterable allow-create default-first-option @change="normalizeSettlementCurrency"><!-- 向所属选择控件声明一个可选值及其展示内容；按 currency in SETTLEMENT_CURRENCIES 重复渲染 --><el-option v-for="currency in SETTLEMENT_CURRENCIES" :key="currency" :label="currency" :value="currency" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.effectiveFrom')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 costForm.effective_from --><el-date-picker v-model="costForm.effective_from" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.minimumCharge')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 costForm.minimum_charge --><el-input v-model="costForm.minimum_charge" /></el-form-item>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 costForm.pricing_strategy === 'dimension_rates' 时显示 --><template v-if="costForm.pricing_strategy === 'dimension_rates'">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-form-item :label="t('supply.fe03.usageDimension')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 costForm.usage_dimension --><el-input v-model="costForm.usage_dimension" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.dimensionRate')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 costForm.settlement_unit_rate --><el-input v-model="costForm.settlement_unit_rate" /></el-form-item>
            <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.unitSize')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 costForm.unit_size --><el-input v-model="costForm.unit_size" /></el-form-item>
          </template>
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 costForm.pricing_strategy === 'statement_only' 时显示 --><el-alert v-if="costForm.pricing_strategy === 'statement_only'" class="span-2" type="info" :closable="false" :title="t('supply.fe03.statementOnlyHelp')" />
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 !canPublishCost 时显示 --><el-alert v-if="!canPublishCost" class="span-2" type="warning" :closable="false" :title="t('supply.fe03.costPublishRequired')" />
        </div>
      </el-form>
      <!-- 用 el-collapse 组织此区域的内容层级与展示边界；在 accountDialog && accountForm.id && accountForm.… 时显示 --><el-collapse v-if="accountDialog && accountForm.id && accountForm.scope === 'enterprise' && (auth.isAdmin || auth.isEnterpriseOwner)"><!-- 用 el-collapse-item 组织此区域的内容层级与展示边界 --><el-collapse-item :title="t('simplification.advancedAccount')" name="contract"><!-- 用 AccountResponseContract 组织此区域的内容层级与展示边界 --><AccountResponseContract :enterprise-id="Number(accountForm.enterprise_id || enterpriseId)" :account-id="accountForm.id" :base-url="accountForm.base_url || providers.find(row => row.id === accountForm.provider_id)?.api_base_url" /></el-collapse-item></el-collapse>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="accountDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="savingAccount" @click="saveAccount">{{ t('supply.actions.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 poolDialog --><el-dialog v-model="poolDialog" :title="poolForm.id ? t('supply.dialogs.editPool') : t('supply.dialogs.newPool')" width="620px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.columns.provider')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 poolForm.provider_id --><LazyRemoteSelect v-model="poolForm.provider_id" :load-options="providerLookup" :disabled="!!poolForm.id" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.routingPolicy')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 poolForm.routing_policy --><el-select v-model="poolForm.routing_policy"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in ROUTING_POLICIES 重复渲染 --><el-option v-for="value in ROUTING_POLICIES" :key="value" :label="valueLabel('routingPolicy', value)" :value="value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 poolForm.name --><el-input v-model="poolForm.name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.code')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 poolForm.code --><el-input v-model="poolForm.code" :disabled="!!poolForm.id" /></el-form-item>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert class="span-2" :title="t('collections.poolCapabilityHelp')" type="info" :closable="false" />
      </div></el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="poolDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="savePool">{{ t('supply.actions.save') }}</el-button></template>
    </el-dialog>

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 poolDetailDrawer --><el-drawer v-model="poolDetailDrawer" :title="selectedPool?.name" size="min(900px, 96vw)">
      <!-- 用 div 组织此区域的内容层级与展示边界；在 poolAvailability 时显示 --><div v-if="poolAvailability" class="metric-grid">
        <!-- 用 section 组织此区域的内容层级与展示边界 --><section><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ poolAvailability.schedulable_account_count }}</strong><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.fe03.schedulableAccounts') }}</span></section>
        <!-- 用 section 组织此区域的内容层级与展示边界 --><section><!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>—</strong><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.fe03.crossResourceNotSummed') }}</span></section>
      </div>
      <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.fe03.memberships') }}</span><!-- 用 div 组织此区域的内容层级与展示边界；在 canConfigureSupply 时显示 --><div v-if="canConfigureSupply"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 membershipAccountId --><LazyRemoteSelect v-model="membershipAccountId" :load-options="accountLookup" :placeholder="t('supply.fields.account')" /><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!membershipAccountId" @click="addMembership">{{ t('supply.actions.addMember') }}</el-button></div></TableToolbar>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="poolMemberships"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.account')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountName(row.account_id) }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="priority_override" :label="t('supply.fields.priority')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="weight_override" :label="t('supply.fields.weight')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canConfigureSupply 时显示 --><el-table-column v-if="canConfigureSupply" :label="t('supply.columns.status')" width="90"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；处理 change 事件 --><el-switch :model-value="row.enabled" :loading="statusUpdatingKey === `membership:${row.id}`" @change="enabled => toggleMembership(row, enabled)" /></template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canConfigureSupply 时显示 --><el-table-column v-if="canConfigureSupply" :label="t('supply.columns.operation')" width="80"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" circle type="danger" plain :aria-label="t('common.delete')" @click="deleteMembership(row)" /></template></el-table-column></el-table>
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('supply.fe03.nativeWindowDistribution') }}</h3>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="poolAvailability?.window_distribution || []"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="window_type" :label="t('supply.columns.window')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="native_resource_code" :label="t('supply.fe03.nativeResource')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('supply.columns.status')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_count" :label="t('supply.fe03.accountCount')" /></el-table>
    </el-drawer>

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 supplyDetailDrawer --><el-drawer v-model="supplyDetailDrawer" :title="selectedAccount?.account_label" size="min(1080px, 98vw)" destroy-on-close>
      <!-- 加载失败与确实无观测分开显示，避免把接口错误误报为空数据。 -->
      <el-alert v-if="detailError" type="error" :closable="false" :title="detailError" />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert type="info" :closable="false" show-icon :title="t('supply.fe03.threeLayerHelp')" />
      <!-- 协调各标签页的选择状态，按当前选择组织内容；在 !detailError 时显示；绑定 detailTab --><el-tabs v-if="!detailError" v-model="detailTab" v-loading="detailLoading">
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.fe03.rawWindows')" name="windows">
          <!-- 用 el-empty 组织此区域的内容层级与展示边界；在 !detail.windows.length 时显示 --><el-empty v-if="!detail.windows.length" :description="emptyWindowMessage" />
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-else :data="detail.windows" row-key="id">
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="window_type" :label="t('supply.columns.window')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('windowType', row.window_type) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="native_resource_code" :label="t('supply.fe03.nativeResource')" min-width="140" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.fe03.rawValue')" min-width="220"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ quotaWindowValue(row) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="utilization" :label="t('supply.columns.utilization')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatPercentRatio(row.utilization) }}</template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quality" :label="t('supply.columns.quality')" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="observed_at" :label="t('supply.fe03.observedAt')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.observed_at" /></template></el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="reset_at" :label="t('supply.columns.resetTime')" min-width="180"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.reset_at" /></template></el-table-column>
          </el-table>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('supply.fe03.guardrails')" name="guardrails">
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="detail.guardrails" row-key="id"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="window_type" :label="t('supply.columns.window')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="reserve_mode" :label="t('supply.fe03.reserveMode')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="safety_ratio" :label="t('supply.fe03.safetyRatio')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="native_balance_floor" :label="t('supply.fe03.nativeBalanceFloor')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="native_balance_unit" :label="t('supply.fe03.nativeResource')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canConfigureSupply 时显示 --><el-table-column v-if="canConfigureSupply" :label="t('supply.columns.operation')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text @click="openGuardrail(row)">{{ t('common.edit') }}</el-button></template></el-table-column></el-table>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigureSupply 时显示；处理 click 事件 --><el-button v-if="canConfigureSupply" class="top-gap" @click="openGuardrail()">{{ t('supply.fe03.newGuardrail') }}</el-button>
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 guardrailDialog --><el-dialog v-model="guardrailDialog" :title="t('supply.fe03.guardrails')" width="650px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.columns.window')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 guardrailForm.window_type --><el-select v-model="guardrailForm.window_type" :disabled="!!guardrailForm.id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in WINDOW_TYPES 重复渲染 --><el-option v-for="value in WINDOW_TYPES" :key="value" :value="value" :label="valueLabel('windowType', value)" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.reserveMode')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 guardrailForm.reserve_mode --><el-select v-model="guardrailForm.reserve_mode"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in RESERVE_MODES 重复渲染 --><el-option v-for="value in RESERVE_MODES" :key="value" :value="value" :label="value" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.safetyRatio')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 guardrailForm.safety_ratio --><el-input v-model="guardrailForm.safety_ratio" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 guardrailForm.reserve_mode === 'native_balance_… 时显示 --><el-form-item v-if="guardrailForm.reserve_mode === 'native_balance_only'" :label="t('supply.fe03.nativeBalanceFloor')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 guardrailForm.native_balance_floor --><el-input v-model="guardrailForm.native_balance_floor" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 guardrailForm.reserve_mode === 'native_balance_… 时显示 --><el-form-item v-if="guardrailForm.reserve_mode === 'native_balance_only'" :label="t('supply.fe03.nativeResource')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 guardrailForm.native_balance_unit --><el-input v-model="guardrailForm.native_balance_unit" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.fallbackOnly')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 guardrailForm.fallback_only --><el-switch v-model="guardrailForm.fallback_only" /></el-form-item>
      </div></el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="guardrailDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="saveGuardrail">{{ t('supply.actions.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 capPolicyDialog --><el-dialog v-model="capPolicyDialog" :title="t('supply.fe03.providerCaps')" width="780px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.scopeType')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 capForm.scope_type --><el-select v-model="capForm.scope_type" @change="capForm.scope_id = capForm.scope_type === 'enterprise' ? enterpriseId : null" :disabled="!!capForm.id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 value in PROVIDER_CAP_SCOPE_TYPES 重复渲染 --><el-option v-for="value in PROVIDER_CAP_SCOPE_TYPES" :key="value" :value="value" :label="valueLabel('capScope', value)" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.scopeObject')"><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 capForm.scope_type === 'department' 时显示；绑定 capForm.scope_id --><LazyRemoteSelect v-if="capForm.scope_type === 'department'" v-model="capForm.scope_id" :disabled="!!capForm.id" :load-options="departmentLookup" /><!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 capForm.scope_type === 'access_key' 时显示；绑定 capForm.scope_id --><LazyRemoteSelect v-else-if="capForm.scope_type === 'access_key'" v-model="capForm.scope_id" :disabled="!!capForm.id" :load-options="accessKeyLookup" /><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 capForm.scope_id --><el-input v-else v-model="capForm.scope_id" disabled /></el-form-item>
        <!-- 版本号在转换和写入前统一校验，编辑时继续只读。 -->
        <el-form-item :label="t('supply.columns.version')"><!-- 用 NumericInput 组织此区域的内容层级与展示边界；绑定 capForm.version_no --><NumericInput v-model="capForm.version_no" required :min="1" :precision="0" :disabled="!!capForm.id" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fe03.effectiveNextCycle')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 capForm.effective_from_cycle_key --><span>{{ capForm.effective_from_cycle_key || t('supply.fe03.boundaryOnSave') }}</span></el-form-item>
      </div></el-form>
      <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('supply.fe03.ratios') }}</span><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Plus" @click="addCapLine">{{ t('common.add') }}</el-button></TableToolbar>
      <!-- 用 div 组织此区域的内容层级与展示边界；按 (line, index) in capForm.lines 重复渲染 --><div v-for="(line, index) in capForm.lines" :key="line.localId" class="ratio-line">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 line.provider_id --><LazyRemoteSelect v-model="line.provider_id" :load-options="providerLookup" />
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 line.ratio --><el-input v-model="line.ratio" placeholder="0.500000000000" />
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" circle @click="capForm.lines.splice(index, 1)" />
      </div>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :type="capFormRatioValid ? 'success' : 'error'" :closable="false" :title="t('supply.fe03.ratioValidation', { total: formatPercentRatio(capFormRatioTotal) })" class="section-alert" />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="capPolicyDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :disabled="!capFormRatioValid || !capForm.scope_id" :loading="capSaving" @click="saveCapPolicy">{{ t('supply.actions.save') }}</el-button></template>
    </el-dialog>

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 projectionDrawer --><el-drawer v-model="projectionDrawer" :title="t('supply.fe03.projectionQuery')" size="min(1080px, 98vw)">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="filters filters--wide">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 capUsageFilters.accessKeyId --><LazyRemoteSelect v-model="capUsageFilters.accessKeyId" :load-options="accessKeyLookup" :placeholder="t('supply.fe03.accessKey')" />
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 capUsageFilters.departmentId --><LazyRemoteSelect v-model="capUsageFilters.departmentId" :load-options="departmentLookup" :placeholder="t('supply.fe03.department')" />
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 capUsageFilters.cycleKey --><el-date-picker type="datetime" v-model="capUsageFilters.cycleKey" :placeholder="t('supply.fe03.cycleKey')" />
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="loadCapUsage">{{ t('common.search') }}</el-button>
      </div>
      <!-- 用 el-descriptions 组织此区域的内容层级与展示边界；在 capResolution 时显示 --><el-descriptions v-if="capResolution" :column="2" border class="section-block">
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('supply.fe03.inheritanceSource')">{{ capResolution.resolved_from_scope_type ? valueLabel('capScope', capResolution.resolved_from_scope_type) : t('supply.fe03.noPolicy') }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('supply.fe03.inherited')">{{ capResolution.inherited ? t('common.yes') : t('common.no') }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('supply.fe03.policyChecksum')">{{ capResolution.policy?.checksum || '-' }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item :label="t('supply.fe03.effectiveNextCycle')">{{ capResolution.policy?.effective_from_cycle_key || '-' }}</el-descriptions-item>
      </el-descriptions>
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('supply.fe03.projections') }}</h3>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="capProjections"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="access_key_id" :label="t('supply.fe03.accessKey')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="quota_cycle_id" :label="t('supply.fe03.cycleKey')" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.provider')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row.provider_id) }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="settled_quota_eq" label="settled QUOTA-EQ" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="inflight_quota_eq" label="inflight QUOTA-EQ" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="regular_cap_quota_eq" label="regular cap" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="effective_cap_quota_eq" label="effective cap" /></el-table>
      <!-- 用 h3 组织此区域的内容层级与展示边界 --><h3>{{ t('supply.fe03.reservations') }}</h3>
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="capReservations"><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="request_id" label="request" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="attempt_no" label="attempt" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('supply.columns.provider')"><!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ providerName(row.provider_id) }}</template></el-table-column><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="ratio_snapshot" label="ratio" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="settled_quota_eq" label="settled" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="authorized_quota_eq" label="authorized" /><!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" :label="t('supply.columns.status')" /></el-table>
    </el-drawer>

    <!-- 用 AccountQuotaDrawer 组织此区域的内容层级与展示边界；处理 close 事件；处理 changed 事件 --><AccountQuotaDrawer :account="quotaDrawerAccount" :enterprise-id="enterpriseId" :can-refresh="canConfigureSupply" @close="quotaDrawerAccount = null" @changed="loadAccounts" />
  </PageContainer>
</template>

<script setup>
// 复用 ../../components/supply/ProtocolHeadersEditor.vue 的正式接口，避免在本模块复制其实现
import ProtocolHeadersEditor from '../../components/supply/ProtocolHeadersEditor.vue'
// 复用 ../../components/supply/AccountResponseContract.vue 的正式接口，避免在本模块复制其实现
import AccountResponseContract from '../../components/supply/AccountResponseContract.vue'
// Local picker offsets are converted to UTC only at the API boundary.
import { toUtcIsoString } from '../../api/client'
// 引入当前页面所需依赖，保持模块边界清晰。
import { createRequiredRules } from '../../utils/formRules.js'
/**
 * 供应管理：供应商、账号、账号池、额度来源、原生窗口与只读供应商插件。
 * 供应商 cap 配比必须加总为 1；插件凭据仅用于低频额度查询。
 * 依赖 supply/costing API 与 useEnterpriseScope。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref } from 'vue'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRoute, useRouter } from 'vue-router'
// 模型配置图标复用现有圆形操作按钮样式，避免再占用独立列。
import { Cpu, DataAnalysis, Delete, Edit, Grid, Plus, Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../api/costing 的正式接口，避免在本模块复制其实现
import { costing } from '../../api/costing'
// 复用 ../../api/types 的正式接口，避免在本模块复制其实现
import {
  AVAILABILITY_MODES,
  PROVIDER_CAP_POLICY_STATUSES,
  PROVIDER_CAP_SCOPE_TYPES,
  REMOTE_PROVIDER_TYPES,
  RESERVE_MODES,
  SETTLEMENT_CURRENCIES,
  WINDOW_TYPES
} from '../../api/types'
// 引入当前页面所需依赖，保持模块边界清晰。
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ./LocalInferencePanel.vue 的正式接口，避免在本模块复制其实现
import LocalInferencePanel from './LocalInferencePanel.vue'
// 复用 ../../components/supply/AccountQuotaMeters.vue 的正式接口，避免在本模块复制其实现
import AccountQuotaMeters from '../../components/supply/AccountQuotaMeters.vue'
// 复用 ../../components/supply/AccountQuotaDrawer.vue 的正式接口，避免在本模块复制其实现
import AccountQuotaDrawer from '../../components/supply/AccountQuotaDrawer.vue'
// 复用 ../../components/supply/QuotaSourceManager.vue 的正式接口，避免在本模块复制其实现
import QuotaSourceManager from '../../components/supply/QuotaSourceManager.vue'
// 复用 ../../components/EllipsisText.vue 的正式接口，避免在本模块复制其实现
import EllipsisText from '../../components/EllipsisText.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/BooleanStatusTag.vue 的正式接口，避免在本模块复制其实现
import BooleanStatusTag from '../../components/common/BooleanStatusTag.vue'
// 复用 ../../components/common/BreadcrumbBar.vue 的正式接口，避免在本模块复制其实现
import BreadcrumbBar from '../../components/common/BreadcrumbBar.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/NumericInput.vue 的正式接口，避免在本模块复制其实现
import NumericInput from '../../components/common/NumericInput.vue'
// 在序列化或数值转换前检查当前原文，避免错误字段沿用旧值。
import { validateNumericFields } from '../../utils/numericInput.js'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/quotaPreview.js 的正式接口，避免在本模块复制其实现
import { groupAccountsByProvider } from '../../utils/quotaPreview.js'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { formatNumber, translatedValue } from '../../utils/display'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// URL 指定的企业优先；未指定时不把管理员的初始化占位企业作为业务范围。
const { enterpriseId, enterpriseQuery, scopeBody, resetEnterprise } = useEnterpriseScope(auth, t, { initialEnterpriseId: auth.isAdmin ? Number(useRoute().query.enterprise_id) || (Number(auth.enterpriseId) === 1 ? null : auth.enterpriseId) || null : auth.enterpriseId })

// 初始化或更新当前状态，供后续渲染和交互使用。
const MANUAL_STATUSES = ['enabled', 'disabled', 'reauth_required', 'credential_unreadable']
// 初始化或更新当前状态，供后续渲染和交互使用。
const ROUTING_POLICIES = ['priority', 'weighted', 'least_connections', 'smart']
// 初始化或更新当前状态，供后续渲染和交互使用。
const CLIENT_PROTOCOLS = ['openai_chat', 'openai_responses', 'anthropic_messages']
// 初始化或更新当前状态，供后续渲染和交互使用。
const RATIO_SCALE = 12
// 初始化或更新当前状态，供后续渲染和交互使用。
const RATIO_ONE = 10n ** BigInt(RATIO_SCALE)

// 初始化或更新当前状态，供后续渲染和交互使用。
const tab = ref('accounts')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const initialLoading = ref(true)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const providers = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const accounts = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const pools = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const quotaSources = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const quotaSourcePresets = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const builtinProviderPresets = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const subscriptionProducts = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadingSubscriptionProducts = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const capPolicies = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerPage = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountPage = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const poolPage = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const capPage = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerFilters = reactive({ keyword: '', status: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountFilters = reactive({ keyword: '', providerId: Number(useRoute().query.provider_id) || null, availabilityMode: '', manualStatus: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const capFilters = reactive({ scopeType: '', status: '' })

// 初始化或更新当前状态，供后续渲染和交互使用。
const canConfigureSupply = computed(() => auth.hasCapability('supply:manage'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canPublishCost = computed(() => auth.hasCapability('cost:manage'))
/** 处理 valueLabel 相关的页面状态与交互。 */
const valueLabel = (group, value) => translatedValue(t, `supply.options.${group}`, value)
/** 处理 scopedParams 相关的页面状态与交互。 */
const scopedParams = (extra = {}) => ({ ...enterpriseQuery.value, ...extra })
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerLookupCache = new Map()
// 初始化或更新当前状态，供后续渲染和交互使用。
const rawProviderLookup = createLookupLoader('providers', () => scopedParams())
/** 处理 providerLookup 相关的页面状态与交互。 */
const providerLookup = async params => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await rawProviderLookup(params)
  // 通过 result.items.forEach 完成 SupplyManagement 此阶段的边界操作
  result.items.forEach(item => providerLookupCache.set(Number(item.id), item))
  // 结束当前分支并向调用方传递结果或错误。
  return result
}
/** 调度池跟随账号归属；管理员配置系统账号时不带页面选择的企业。 */
const accountPoolParams = (extra = {}) => accountForm.scope === 'system' ? extra : scopedParams({
  ...(auth.isAdmin && accountForm.enterprise_id ? { enterprise_id: accountForm.enterprise_id } : {}), ...extra
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const rawAccountPoolLookup = createLookupLoader('accountPools', () => accountPoolParams({ provider_id: accountForm.provider_id || undefined }))
/** 处理 accountPoolLookup 相关的页面状态与交互。 */
const accountPoolLookup = async (params) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await rawAccountPoolLookup(params)
  // 结束当前分支并向调用方传递结果或错误。
  return { ...result, items: result.items.map(item => ({ ...item, disabled: item.code === 'default' })) }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountLookup = createLookupLoader('providerAccounts', () => scopedParams())
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentLookup = createLookupLoader('departments', () => scopedParams())
// 初始化或更新当前状态，供后续渲染和交互使用。
const accessKeyLookup = createLookupLoader('accessKeys', () => scopedParams())
// 初始化或更新当前状态，供后续渲染和交互使用。
const statusUpdatingKey = ref('')

/** 处理 providerName 相关的页面状态与交互。 */
function providerName(id) { return providers.value.find(item => Number(item.id) === Number(id))?.name || t('supply.accountPool.unknownProvider') }
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountGroups = computed(() => groupAccountsByProvider(accounts.value, providerName))
/** 处理 accountName 相关的页面状态与交互。 */
function accountName(id) { return accounts.value.find(item => Number(item.id) === Number(id))?.account_label || `#${id}` }
/** 处理 quotaSourceName 相关的页面状态与交互。 */
function quotaSourceName(id) { return id ? quotaSources.value.find(item => Number(item.id) === Number(id))?.name || `#${id}` : '-' }
/** 处理 quotaSourceById 相关的页面状态与交互。 */
function quotaSourceById(id) { return quotaSources.value.find(item => Number(item.id) === Number(id)) }
/** 处理 canFetchQuota 相关的页面状态与交互。 */
function canFetchQuota(account) { return quotaSourceById(account.quota_source_id)?.acquisition_mode === 'active_http' }
/** 处理 canMutateRow 相关的页面状态与交互。 */
function canMutateRow(row) { return row?.scope !== 'system' || auth.isAdmin }
/** 处理 formatDecimal 相关的页面状态与交互。 */
function formatDecimal(value) { return value == null || value === '' ? '-' : formatNumber(value) }
/** 处理 quotaWindowValue 相关的页面状态与交互。 */
function quotaWindowValue(row) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const unit = row.unit ? ` ${row.unit}` : ''
  // 根据当前状态选择对应的界面或交互分支。
  if (row.window_type === 'balance' || (row.used_value == null && row.limit_value == null)) {
    // 结束当前分支并向调用方传递结果或错误。
    return `${formatDecimal(row.remaining_value)}${unit}`
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (row.remaining_value != null && row.limit_value != null) {
    // 结束当前分支并向调用方传递结果或错误。
    return `${formatDecimal(row.remaining_value)} / ${formatDecimal(row.limit_value)}${unit}`
  }
  // 结束当前分支并向调用方传递结果或错误。
  return `${formatDecimal(row.used_value)} / ${formatDecimal(row.limit_value)}${unit}`
}
/** 处理 parseRatio 相关的页面状态与交互。 */
function parseRatio(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const text = String(value ?? '').trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (!/^\d+(?:\.\d+)?$/.test(text)) return null
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const [whole, fraction = ''] = text.split('.')
  // 根据当前状态选择对应的界面或交互分支。
  if (fraction.length > RATIO_SCALE) return null
  // 结束当前分支并向调用方传递结果或错误。
  return BigInt(whole) * RATIO_ONE + BigInt(fraction.padEnd(RATIO_SCALE, '0') || '0')
}
/** 处理 scaledRatioText 相关的页面状态与交互。 */
function scaledRatioText(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const sign = value < 0n ? '-' : ''
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const absolute = value < 0n ? -value : value
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const whole = absolute / RATIO_ONE
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const fraction = String(absolute % RATIO_ONE).padStart(RATIO_SCALE, '0').replace(/0+$/, '')
  // 结束当前分支并向调用方传递结果或错误。
  return `${sign}${whole}${fraction ? `.${fraction}` : ''}`
}
/** 处理 ratioTotal 相关的页面状态与交互。 */
function ratioTotal(lines = []) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const values = lines.map(line => parseRatio(line.ratio))
  // 根据当前状态选择对应的界面或交互分支。
  if (values.some(value => value === null)) return ''
  // 结束当前分支并向调用方传递结果或错误。
  return scaledRatioText(values.reduce((sum, value) => sum + value, 0n))
}
/** 处理 ratioIsOne 相关的页面状态与交互。 */
function ratioIsOne(lines = []) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!lines.length) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const providerIds = lines.map(line => String(line.provider_id || ''))
  // 根据当前状态选择对应的界面或交互分支。
  if (providerIds.some(value => !value) || new Set(providerIds).size !== providerIds.length) return false
  // 结束当前分支并向调用方传递结果或错误。
  return parseRatio(ratioTotal(lines)) === RATIO_ONE
}
/** 处理 formatPercentRatio 相关的页面状态与交互。 */
function formatPercentRatio(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scaled = parseRatio(value)
  // 根据当前状态选择对应的界面或交互分支。
  if (scaled === null) return '-'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const basisPoints = (scaled * 10000n + RATIO_ONE / 2n) / RATIO_ONE
  // 结束当前分支并向调用方传递结果或错误。
  return `${basisPoints / 100n}.${String(basisPoints % 100n).padStart(2, '0')}%`
}

/** 处理 loadProviders 相关的页面状态与交互。 */
let providerListSequence = 0, accountListSequence = 0
// 定义异步函数 loadProviders，接收 无显式参数
async function loadProviders() {
  // 保存 sequence 的阶段状态，供 SupplyManagement 后续判断与输出使用；保存 owner 的阶段状态，供 SupplyManagement 后续判断与输出使用
  const sequence = ++providerListSequence, owner = enterpriseId.value
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.providers(scopedParams({ keyword: providerFilters.keyword || undefined, status: providerFilters.status || undefined, page: providerPage.page, per_page: providerPage.pageSize }))
  // 根据 sequence、providerListSequence、owner、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
  if (sequence !== providerListSequence || owner !== enterpriseId.value) return
  // 同步 providers.value 的阶段状态，使后续读取反映本次处理结果
  providers.value = data.items || []
  // 同步 providerPage.total 的阶段状态，使后续读取反映本次处理结果
  providerPage.total = Number(data.total ?? providers.value.length)
}
/** 处理 loadAccounts 相关的页面状态与交互。 */
async function loadAccounts() {
  // 保存 sequence 的阶段状态，供 SupplyManagement 后续判断与输出使用；保存 owner 的阶段状态，供 SupplyManagement 后续判断与输出使用
  const sequence = ++accountListSequence, owner = enterpriseId.value
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.providerAccounts(scopedParams({ keyword: accountFilters.keyword || undefined, provider_id: accountFilters.providerId || undefined, availability_mode: accountFilters.availabilityMode || undefined, manual_status: accountFilters.manualStatus || undefined, page: accountPage.page, per_page: accountPage.pageSize }))
  // 根据 sequence、accountListSequence、owner、enterpriseId、value 区分处理路径，只推进当前适用的逻辑
  if (sequence !== accountListSequence || owner !== enterpriseId.value) return
  // 同步 accounts.value 的阶段状态，使后续读取反映本次处理结果
  accounts.value = data.items || []
  // 同步 accountPage.total 的阶段状态，使后续读取反映本次处理结果
  accountPage.total = Number(data.total ?? accounts.value.length)
}
/** 处理 loadPools 相关的页面状态与交互。 */
async function loadPools() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.accountPools(scopedParams({ page: poolPage.page, per_page: poolPage.pageSize }))
  // 同步 pools.value 的阶段状态，使后续读取反映本次处理结果
  pools.value = data.items || []
  // 同步 poolPage.total 的阶段状态，使后续读取反映本次处理结果
  poolPage.total = Number(data.total ?? pools.value.length)
}
/** 处理 loadQuotaSources 相关的页面状态与交互。 */
async function loadQuotaSources() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.quotaSources(scopedParams())
  // 同步 quotaSources.value 的阶段状态，使后续读取反映本次处理结果
  quotaSources.value = data.items || []
}
/** 处理 loadQuotaSourcePresets 相关的页面状态与交互。 */
async function loadQuotaSourcePresets() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.quotaSourcePresets()
  // 同步 quotaSourcePresets.value 的阶段状态，使后续读取反映本次处理结果
  quotaSourcePresets.value = data.items || []
}
/** 处理 loadBuiltinProviderPresets 相关的页面状态与交互。 */
async function loadBuiltinProviderPresets() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.builtinProviderPresets()
  // 同步 builtinProviderPresets.value 的阶段状态，使后续读取反映本次处理结果
  builtinProviderPresets.value = data.items || []
}
// 初始化或更新当前状态，供后续渲染和交互使用。
let subscriptionProductRequestId = 0
/** 处理 loadSubscriptionProducts 相关的页面状态与交互。 */
async function loadSubscriptionProducts(providerId = accountForm.provider_id) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const requestId = ++subscriptionProductRequestId
  // 同步 subscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
  subscriptionProducts.value = []
  // 根据当前状态选择对应的界面或交互分支。
  if (!providerId || accountForm.scope !== 'enterprise' || (auth.isAdmin && !enterpriseId.value)) return
  // 同步 loadingSubscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
  loadingSubscriptionProducts.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = await supply.subscriptionProducts(scopedParams({ provider_id: providerId, page: 1, per_page: 200 }))
    // 根据当前状态选择对应的界面或交互分支。
    if (requestId !== subscriptionProductRequestId || Number(accountForm.provider_id) !== Number(providerId)) return
    // 同步 subscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
    subscriptionProducts.value = data.items || []
    // 根据当前状态选择对应的界面或交互分支。
    if (accountFormIsGo.value && !accountForm.subscription_product_id && availableAccountProducts.value.length === 1) {
      // 同步 accountForm.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
      accountForm.subscription_product_id = availableAccountProducts.value[0].id
    }
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据当前状态选择对应的界面或交互分支。
    if (requestId === subscriptionProductRequestId) loadingSubscriptionProducts.value = false
  }
}
/** 处理 loadCapPolicies 相关的页面状态与交互。 */
async function loadCapPolicies() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!auth.isLoggedIn || (!enterpriseId.value && auth.isAdmin)) { capPolicies.value = []; capPage.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await supply.providerUsageCapPolicies(scopedParams({ scope_type: capFilters.scopeType || undefined, status: capFilters.status || undefined, page: capPage.page, per_page: capPage.pageSize }))
  // 同步 capPolicies.value 的阶段状态，使后续读取反映本次处理结果
  capPolicies.value = data.items || []
  // 同步 capPage.total 的阶段状态，使后续读取反映本次处理结果
  capPage.total = Number(data.total ?? capPolicies.value.length)
}
/** 处理 loadAll 相关的页面状态与交互。 */
async function loadAll() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try { await Promise.all([loadProviders(), loadAccounts(), loadPools(), loadQuotaSources(), loadQuotaSourcePresets(), loadBuiltinProviderPresets(), loadCapPolicies()]) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { errorMessage.value = getErrorMessage(error, t('common.loadFailedDescription')) }
  // 统一处理异步操作失败和资源收尾。
  finally { loading.value = false; initialLoading.value = false }
}
/** 处理 handleEnterpriseChange 相关的页面状态与交互。 */
async function handleEnterpriseChange() {
  // 同步 accountFilters.providerId 的阶段状态，使后续读取反映本次处理结果
  accountFilters.providerId = null
  // 同步 accountDialog.value 的阶段状态，使后续读取反映本次处理结果
  accountDialog.value = false; providerDialog.value = false
  // 通过 workspaceRouter.replace 完成 SupplyManagement 此阶段的边界操作
  workspaceRouter.replace({ query: { enterprise_id: enterpriseId.value || undefined } })
  // 企业选择变化后关闭旧详情并使其在途响应失效，避免跨企业状态串用。
  selectedAccount.value = null
  // 同步 supplyDetailDrawer.value 的阶段状态，使后续读取反映本次处理结果
  supplyDetailDrawer.value = false
  // 同步 detailRequestSequence 的阶段状态，使后续读取反映本次处理结果
  detailRequestSequence += 1
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const page of [providerPage, accountPage, poolPage, capPage]) page.page = 1
  // 同步 subscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
  subscriptionProducts.value = []
  // 通过 loadAll 完成 SupplyManagement 此阶段的边界操作
  await loadAll()
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const providerDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const savingProvider = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerForm = reactive({ id: null, enterprise_id: null, creation_mode: 'builtin', builtin_provider_code: null, name: '', code: '', provider_type: 'openai_api', api_base_url: '', supported_client_types: ['openai_chat', 'openai_responses'], adapter_config: {}, request_timeout_ms: 30000 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerModeOptions = computed(() => [
  { label: t('subscriptions.builtinProvider'), value: 'builtin' },
  { label: t('subscriptions.customProvider'), value: 'custom' }
])
// 初始化或更新当前状态，供后续渲染和交互使用。
const PROVIDER_PROTOCOL_DEFAULTS = Object.freeze({
  openai_api: ['openai_chat', 'openai_responses'],
  anthropic_api: ['anthropic_messages'],
  opencode_go: ['openai_chat', 'openai_responses', 'anthropic_messages']
})
/** 处理 handleProviderTypeChange 相关的页面状态与交互。 */
function handleProviderTypeChange(providerType) {
  // 同步 providerForm.supported_client_types 的阶段状态，使后续读取反映本次处理结果
  providerForm.supported_client_types = [...(PROVIDER_PROTOCOL_DEFAULTS[providerType] || [])]
}
/** 处理 openProvider 相关的页面状态与交互。 */
function openProvider(row = null) {
  // 通过 Object.assign 完成 SupplyManagement 此阶段的边界操作
  Object.assign(providerForm, row ? { ...row, adapter_config: JSON.parse(JSON.stringify(row.adapter_config || {})), creation_mode: 'custom', builtin_provider_code: row.builtin_provider_code || null, supported_client_types: [...(row.adapter_config?.supported_protocols || [])] } : { id: null, enterprise_id: enterpriseId.value, creation_mode: 'builtin', builtin_provider_code: null, name: '', code: '', provider_type: 'openai_api', api_base_url: '', supported_client_types: ['openai_chat', 'openai_responses'], adapter_config: {}, request_timeout_ms: 30000 })
  // 同步 providerDialog.value 的阶段状态，使后续读取反映本次处理结果
  providerDialog.value = true
}
// 模型配置跳转保留被点击资源的企业归属，不借用页面上其他企业的筛选值。
const workspaceRouter = useRouter()
/** 企业工作区只接收同企业供应商，系统资源不能通过企业筛选值伪装归属。 */
function configurationAvailable(row) {
  // 账号、池和来源携带 provider_scope_key；供应商自身使用 scope_key。
  const owner = Number(row.enterprise_id), scope = row.provider_scope_key || row.scope_key
  // 缺失企业或明确属于其他 scope 的资源不能进入企业配置页。
  return Number.isInteger(owner) && owner > 0 && row.scope !== 'system' && (!scope || scope === `enterprise:${owner}`)
}
/** 禁用入口仍给出原因，避免用户只能看到不可点击的图标。 */
function configurationHint(row) {
  // 可用入口描述其用途，系统资源说明当前工作区的企业限制。
  return t(configurationAvailable(row) ? 'workspace.models' : 'workspace.enterpriseOnly')
}
/** Continue onboarding with a provider and optional source account already selected. */
function openConfiguration(provider, accountId = null) {
  // 同时保护保存后跳转和表格入口，禁止向目标页传入不受支持的资源上下文。
  if (!configurationAvailable(provider) || !Number.isInteger(Number(provider.id)) || Number(provider.id) <= 0) return
  // 调用方显式传入供应商主键，账号主键仅用于选中来源账号。
  workspaceRouter.push({ path: '/provider-configuration', query: { provider_id: provider.id, enterprise_id: provider.enterprise_id, ...(accountId ? { account_id: accountId } : {}) } })
}
// 定义 saveProvider 的前端行为与交互边界。
async function saveProvider(configure = false) {
  // 非法原文、超界和空必填字段在任何请求及 Number 转换前拒绝。
  if (!validateNumericFields([
    { value: providerForm.request_timeout_ms, min: 100, max: 300000, required: true, label: t('supply.fields.requestTimeout') }
  ], t, ElMessage.warning)) return
  // 根据当前状态选择对应的界面或交互分支。
  if (savingProvider.value) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!providerForm.id && providerForm.creation_mode === 'builtin' && !providerForm.builtin_provider_code) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(t('common.pleaseSelect', { field: t('subscriptions.builtinProvider') }))
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 savingProvider.value 的阶段状态，使后续读取反映本次处理结果
  savingProvider.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const payload = !providerForm.id && providerForm.creation_mode === 'builtin'
      ? { enterprise_id: providerForm.enterprise_id ?? enterpriseId.value, builtin_provider_code: providerForm.builtin_provider_code, request_timeout_ms: providerForm.request_timeout_ms }
      : { ...providerForm, enterprise_id: providerForm.enterprise_id ?? enterpriseId.value, adapter_config: { ...(providerForm.adapter_config || {}), supported_protocols: [...providerForm.supported_client_types] } }
    // 在 SupplyManagement 此阶段完成表达式求值，保留其声明的副作用
    delete payload.id
    // 在 SupplyManagement 此阶段完成表达式求值，保留其声明的副作用
    delete payload.creation_mode
    // 在 SupplyManagement 此阶段完成表达式求值，保留其声明的副作用
    delete payload.builtin_provider_code
    // 在 SupplyManagement 此阶段完成表达式求值，保留其声明的副作用
    delete payload.supported_client_types
    // 根据当前状态选择对应的界面或交互分支。
    if (!providerForm.id && providerForm.creation_mode === 'builtin') payload.builtin_provider_code = providerForm.builtin_provider_code
    // 初始化或更新当前状态，供后续渲染和交互使用。
    let savedProvider
    // 根据当前状态选择对应的界面或交互分支。
    if (providerForm.id) savedProvider = await supply.updateProvider(providerForm.id, payload)
    // 根据当前状态选择对应的界面或交互分支。
    else {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const scopedPayload = scopeBody(payload)
      // 根据当前状态选择对应的界面或交互分支。
      if (!scopedPayload) return
      // 同步 savedProvider 的阶段状态，使后续读取反映本次处理结果
      savedProvider = await supply.createProvider(scopedPayload)
    }
    // 同步 providerDialog.value 的阶段状态，使后续读取反映本次处理结果
    providerDialog.value = false
    // 根据当前状态选择对应的界面或交互分支。
    if (configure === true) openConfiguration(savedProvider || { id: providerForm.id, enterprise_id: payload.enterprise_id })
    // 通过 Promise.all 完成 SupplyManagement 此阶段的边界操作
    await Promise.all([loadProviders(), loadPools(), loadQuotaSources()])
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // The Axios interceptor already shows the server/network error; absorb the rejection here.
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 savingProvider.value 的阶段状态，使后续读取反映本次处理结果
    savingProvider.value = false
  }
}
// 定义 toggleProvider 的前端行为与交互边界。
async function toggleProvider(row, enabled) {
  // 同步 statusUpdatingKey.value 的阶段状态，使后续读取反映本次处理结果
  statusUpdatingKey.value = `provider:${row.id}`
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 supply.updateProvider 完成 SupplyManagement 此阶段的边界操作
    await supply.updateProvider(row.id, { enterprise_id: row.enterprise_id, status: enabled ? 'active' : 'disabled' })
    // 通过 loadProviders 完成 SupplyManagement 此阶段的边界操作
    await loadProviders()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('supply.messages.statusUpdated'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { statusUpdatingKey.value = '' }
}
/** 处理 deleteProvider 相关的页面状态与交互。 */
async function deleteProvider(row) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('supply.messages.deleteConfirm', { name: row.name }), t('common.delete'), { type: 'warning' })
  // 统一处理异步操作失败和资源收尾。
  try { await supply.deleteProvider(row.id, scopedParams()); await Promise.all([loadProviders(), loadAccounts(), loadPools(), loadQuotaSources()]); ElMessage.success(t('common.deleted')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const accountDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const savingAccount = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountFormRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountForm = reactive({})
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountFormIsGo = computed(() => accountForm.provider_type === 'opencode_go')
// 初始化或更新当前状态，供后续渲染和交互使用。
const originalSubscriptionProductId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountUsesSubscriptionProduct = computed(() => Number(accountForm.subscription_product_id) > 0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountProductChanged = computed(() => Boolean(accountForm.id) && Number(accountForm.subscription_product_id || 0) !== Number(originalSubscriptionProductId.value || 0))
/** 账号只能新绑定已启用且具有已发布商业版本的产品。 */
function isAccountProductAvailable(product) {
  // 结束当前分支并向调用方传递结果或错误。
  return product?.status === 'active' && product.published_version?.status === 'published'
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const availableAccountProducts = computed(() => subscriptionProducts.value.filter(isAccountProductAvailable))
/** 保留已有绑定的普通编辑；新增或切换产品时校验发布状态。 */
function validateAccountProduct(_rule, value, callback) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!value || (accountForm.id && !accountProductChanged.value)) return callback()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const product = subscriptionProducts.value.find(item => Number(item.id) === Number(value))
  // 根据当前状态选择对应的界面或交互分支。
  if (isAccountProductAvailable(product)) return callback()
  // 通过 callback 完成 SupplyManagement 此阶段的边界操作
  callback(new Error(t(product && product.status !== 'active' ? 'subscriptions.inactive' : 'subscriptions.publishRequired')))
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountActivationOptions = computed(() => [
  { label: t('subscriptions.nextCycle'), value: 'next_cycle' },
  { label: t('subscriptions.immediate'), value: 'immediate' }
])
// 初始化或更新当前状态，供后续渲染和交互使用。
const costForm = reactive({})
/** 处理 requiredInputRule 相关的页面状态与交互。 */
const { requiredInputRule, requiredSelectRule } = createRequiredRules(t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountRules = computed(() => ({
  scope: [requiredSelectRule(t('supply.columns.scope'))],
  provider_id: [requiredSelectRule(t('supply.columns.provider'))],
  account_label: [requiredInputRule(t('supply.fields.accountLabel'))],
  availability_mode: [requiredSelectRule(t('supply.fe03.availabilityMode'))],
  quota_source_id: accountForm.availability_mode === 'unlimited' ? [] : [requiredSelectRule(t('supply.fields.quotaSource'))],
  auth_scheme: [requiredSelectRule(t('supply.fields.authScheme'))],
  subscription_product_id: accountForm.scope === 'enterprise' ? [
    ...(accountFormIsGo.value ? [requiredSelectRule(t('subscriptions.product'))] : []),
    { validator: validateAccountProduct, trigger: 'change' }
  ] : [],
  api_key: accountForm.auth_scheme === 'api_key' && !accountForm.id ? [requiredInputRule(t('supply.fields.apiKey'))] : [],
  api_key_placement: accountForm.auth_scheme === 'api_key' ? [requiredSelectRule(t('supply.fe03.apiKeyPlacement'))] : [],
  api_key_parameter: accountForm.auth_scheme === 'api_key' ? [requiredInputRule(t('supply.fe03.apiKeyParameter'))] : [],
  system_zero_cost_reason: accountForm.scope === 'system' ? [requiredInputRule(t('supply.fe03.zeroCostReason'))] : [],
  system_zero_cost_purpose: accountForm.scope === 'system' ? [requiredInputRule(t('supply.fe03.zeroCostPurpose'))] : []
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const costFormSnapshot = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadedCostEffectiveFrom = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountProviderSelectedOptions = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!accountForm.provider_id) return []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const provider = providers.value.find(item => Number(item.id) === Number(accountForm.provider_id))
  // 根据当前状态选择对应的界面或交互分支。
  if (provider) return [{ ...provider, value: provider.id, label: provider.name }]
  // 根据当前状态选择对应的界面或交互分支。
  if (accountForm.provider_name) return [{ value: accountForm.provider_id, label: accountForm.provider_name }]
  // 结束当前分支并向调用方传递结果或错误。
  return accountForm.id ? [{ value: accountForm.provider_id, label: providerName(accountForm.provider_id) }] : []
})
// 依赖当前账号：只展示匹配该账号的额度来源
const matchingQuotaSources = computed(() => quotaSources.value.filter(source =>
  Number(source.provider_id) === Number(accountForm.provider_id) &&
  source.resource_mode === accountForm.availability_mode &&
  source.scope === 'enterprise' && Number(source.enterprise_id) === Number(accountForm.enterprise_id || enterpriseId.value)
))
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountPoolSelectedOptions = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
let accountPoolRequestId = 0
/** 将账户池记录转换为远程选择器使用的选项对象。 */
function accountPoolOption(pool) {
  // 结束当前分支并向调用方传递结果或错误。
  return { ...pool, value: pool.id, label: pool.name, disabled: pool.code === 'default' }
}
/** 处理 resetCostForm 相关的页面状态与交互。 */
function resetCostForm() {
  // 通过 Object.assign 完成 SupplyManagement 此阶段的边界操作
  Object.assign(costForm, { cost_mode: 'payg', pricing_strategy: 'dimension_rates', settlement_currency: 'CNY', effective_from: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), minimum_charge: '0', usage_dimension: 'input_tokens', settlement_unit_rate: '0', unit_size: '1000000', subscription_fee_amount: '0', billing_interval: 'monthly', billing_interval_count: 1, billing_cycle_anchor_at: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), billing_timezone: 'Asia/Shanghai' })
  // 同步 costFormSnapshot.value 的阶段状态，使后续读取反映本次处理结果
  costFormSnapshot.value = ''
  // 同步 loadedCostEffectiveFrom.value 的阶段状态，使后续读取反映本次处理结果
  loadedCostEffectiveFrom.value = ''
}

/** 处理 toPickerDateTime 相关的页面状态与交互。 */
function toPickerDateTime(value) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!value) return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const date = new Date(value)
  // 根据当前状态选择对应的界面或交互分支。
  if (Number.isNaN(date.getTime())) return value
  // 结束当前分支并向调用方传递结果或错误。
  return date.toISOString().replace(/\.\d{3}Z$/, 'Z')
}
/** 处理 costFormSignature 相关的页面状态与交互。 */
function costFormSignature() {
  // 结束当前分支并向调用方传递结果或错误。
  return JSON.stringify(costVersionPayload())
}
/** 处理 costFormChanged 相关的页面状态与交互。 */
function costFormChanged() {
  // 结束当前分支并向调用方传递结果或错误。
  return Boolean(costFormSnapshot.value) && costFormSignature() !== costFormSnapshot.value
}
/** 处理 replacementCostPayload 相关的页面状态与交互。 */
function replacementCostPayload() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const payload = costVersionPayload()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = new Date(payload.effective_from)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const previous = loadedCostEffectiveFrom.value ? new Date(loadedCostEffectiveFrom.value) : null
  // 根据当前状态选择对应的界面或交互分支。
  if (!payload.effective_from || Number.isNaN(current.getTime()) || (previous && current.getTime() <= previous.getTime())) {
    // 同步 payload.effective_from 的阶段状态，使后续读取反映本次处理结果
    payload.effective_from = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z')
  }
  // 结束当前分支并向调用方传递结果或错误。
  return payload
}
/** 处理 loadAccountCostForm 相关的页面状态与交互。 */
async function loadAccountCostForm(account) {
  // 通过 resetCostForm 完成 SupplyManagement 此阶段的边界操作
  resetCostForm()
  // 根据当前状态选择对应的界面或交互分支。
  if (!account?.id || account.scope !== 'enterprise') {
    // 同步 costFormSnapshot.value 的阶段状态，使后续读取反映本次处理结果
    costFormSnapshot.value = costFormSignature()
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const data = await costing.costVersions(account.id, scopedParams({ page: 1, per_page: 50 }))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const versions = data.items || []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const current = versions.find(item => item.status === 'active') || versions[0]
  // 根据当前状态选择对应的界面或交互分支。
  if (!current) {
    // 同步 costFormSnapshot.value 的阶段状态，使后续读取反映本次处理结果
    costFormSnapshot.value = costFormSignature()
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 loadedCostEffectiveFrom.value 的阶段状态，使后续读取反映本次处理结果
  loadedCostEffectiveFrom.value = current.effective_from || ''
  // 通过 Object.assign 完成 SupplyManagement 此阶段的边界操作
  Object.assign(costForm, {
    cost_mode: current.cost_mode || 'payg',
    pricing_strategy: current.pricing_strategy || (current.cost_mode === 'subscription' ? null : 'dimension_rates'),
    settlement_currency: current.settlement_currency || 'CNY',
    effective_from: toPickerDateTime(current.effective_from),
    minimum_charge: current.minimum_charge ?? '0',
    usage_dimension: 'input_tokens',
    settlement_unit_rate: '0',
    unit_size: '1000000',
    subscription_fee_amount: current.subscription_fee_amount ?? '0',
    billing_interval: current.billing_interval || 'monthly',
    billing_interval_count: current.billing_interval_count || 1,
    billing_cycle_anchor_at: toPickerDateTime(current.billing_cycle_anchor_at),
    billing_timezone: current.billing_timezone || 'Asia/Shanghai'
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (current.pricing_strategy === 'dimension_rates') {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const rates = await costing.costVersionRateLines(account.id, current.id, scopedParams({ page: 1, per_page: 1 }))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const line = (rates.items || [])[0]
    // 根据当前状态选择对应的界面或交互分支。
    if (line) {
      // 同步 costForm.usage_dimension 的阶段状态，使后续读取反映本次处理结果
      costForm.usage_dimension = line.usage_dimension || 'input_tokens'
      // 同步 costForm.settlement_unit_rate 的阶段状态，使后续读取反映本次处理结果
      costForm.settlement_unit_rate = String(line.settlement_unit_rate ?? '0')
      // 同步 costForm.unit_size 的阶段状态，使后续读取反映本次处理结果
      costForm.unit_size = String(line.unit_size ?? '1000000')
    }
  }
  // 同步 costFormSnapshot.value 的阶段状态，使后续读取反映本次处理结果
  costFormSnapshot.value = costFormSignature()
}
/** 处理 normalizeSettlementCurrency 相关的页面状态与交互。 */
function normalizeSettlementCurrency(value) {
  // 同步 costForm.settlement_currency 的阶段状态，使后续读取反映本次处理结果
  costForm.settlement_currency = String(value || '').trim().toUpperCase()
}
/** 处理 handleAccountScopeChange 相关的页面状态与交互。 */
function handleAccountScopeChange() {
  // 同步 accountForm.provider_id 的阶段状态，使后续读取反映本次处理结果
  accountForm.provider_id = null
  // 同步 accountForm.provider_type 的阶段状态，使后续读取反映本次处理结果
  accountForm.provider_type = null
  // 同步 accountForm.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
  accountForm.subscription_product_id = null
  // 同步 originalSubscriptionProductId.value 的阶段状态，使后续读取反映本次处理结果
  originalSubscriptionProductId.value = null
  // 同步 subscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
  subscriptionProducts.value = []
  // 同步 accountForm.quota_source_id 的阶段状态，使后续读取反映本次处理结果
  accountForm.quota_source_id = null
  // 同步 accountForm.pool_ids 的阶段状态，使后续读取反映本次处理结果
  accountForm.pool_ids = []
  // 同步 accountPoolSelectedOptions.value 的阶段状态，使后续读取反映本次处理结果
  accountPoolSelectedOptions.value = []
}
/** 处理 handleAccountProviderChange 相关的页面状态与交互。 */
async function handleAccountProviderChange(providerId) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const provider = providerLookupCache.get(Number(providerId)) || providers.value.find(item => Number(item.id) === Number(providerId))
  // 同步 accountForm.provider_type 的阶段状态，使后续读取反映本次处理结果
  accountForm.provider_type = provider?.provider_type || null
  // 同步 accountForm.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
  accountForm.subscription_product_id = null
  // 同步 subscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
  subscriptionProducts.value = []
  // 根据当前状态选择对应的界面或交互分支。
  accountForm.auth_scheme = 'api_key'
  // 企业默认配置只为新选择的供应商预填，不改变已保存账号。
  const defaultSource = quotaSources.value.find(source => Number(source.provider_id) === Number(providerId) && source.is_default && Number(source.enterprise_id) === Number(accountForm.enterprise_id || enterpriseId.value))
  // 根据 defaultSource 区分处理路径，只推进当前适用的逻辑
  if (defaultSource) accountForm.availability_mode = defaultSource.resource_mode
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const requestId = ++accountPoolRequestId
  // 同步 accountForm.pool_ids 的阶段状态，使后续读取反映本次处理结果
  accountForm.pool_ids = []
  // 同步 accountForm.quota_source_id 的阶段状态，使后续读取反映本次处理结果
  accountForm.quota_source_id = defaultSource?.id || null
  // 同步 accountPoolSelectedOptions.value 的阶段状态，使后续读取反映本次处理结果
  accountPoolSelectedOptions.value = []
  // 通过 loadSubscriptionProducts 完成 SupplyManagement 此阶段的边界操作
  await loadSubscriptionProducts(providerId)
  // 根据当前状态选择对应的界面或交互分支。
  if (!providerId) return
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const data = await supply.accountPools(accountPoolParams({ provider_id: providerId, page: 1, per_page: 200 }))
    // 根据当前状态选择对应的界面或交互分支。
    if (requestId !== accountPoolRequestId || Number(accountForm.provider_id) !== Number(providerId)) return
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const defaultPool = (data.items || []).find(pool => pool.code === 'default')
    // 根据当前状态选择对应的界面或交互分支。
    if (defaultPool) {
      // 同步 accountForm.pool_ids 的阶段状态，使后续读取反映本次处理结果
      accountForm.pool_ids = [defaultPool.id]
      // 同步 accountPoolSelectedOptions.value 的阶段状态，使后续读取反映本次处理结果
      accountPoolSelectedOptions.value = [accountPoolOption(defaultPool)]
    }
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (requestId === accountPoolRequestId) ElMessage.error(getErrorMessage(error, t('supply.fe03.poolLoadFailed')))
  }
}
/** 处理 handleAccountAvailabilityModeChange 相关的页面状态与交互。 */
function handleAccountAvailabilityModeChange() { accountForm.quota_source_id = null }
/** 处理 openAccount 相关的页面状态与交互。 */
async function openAccount(row = null) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const selectedProductId = row?.subscription_product_id ?? row?.subscription_product?.id ?? null
  // 通过 Object.assign 完成 SupplyManagement 此阶段的边界操作
  Object.assign(accountForm, row ? { ...row, subscription_product_id: selectedProductId, activation_mode: 'next_cycle', api_key: '', api_key_placement: row.api_key_placement || 'header', api_key_parameter: row.api_key_parameter || 'Authorization', api_key_prefix: row.api_key_prefix ?? 'Bearer ', pool_ids: [] } : { id: null, enterprise_id: enterpriseId.value, scope: 'enterprise', provider_id: null, provider_type: null, subscription_product_id: null, activation_mode: 'next_cycle', quota_source_id: null, account_label: '', availability_mode: 'quota_windows', purchase_tier: '', auth_scheme: 'api_key', api_key: '', api_key_placement: 'header', api_key_parameter: 'Authorization', api_key_prefix: 'Bearer ', max_concurrency: 1, priority: 100, weight: '1.000000', manual_status: 'enabled', evidence_mode: 'response_usage', unknown_usage_sla_seconds: 86400, unknown_usage_policy_version: 'unknown-usage-v1', system_zero_cost_reason: '', system_zero_cost_purpose: '', pool_ids: [] })
  // 同步 originalSubscriptionProductId.value 的阶段状态，使后续读取反映本次处理结果
  originalSubscriptionProductId.value = selectedProductId
  // 同步 subscriptionProducts.value 的阶段状态，使后续读取反映本次处理结果
  subscriptionProducts.value = []
  // 同步 accountPoolSelectedOptions.value 的阶段状态，使后续读取反映本次处理结果
  accountPoolSelectedOptions.value = []
  // 通过 resetCostForm 完成 SupplyManagement 此阶段的边界操作
  resetCostForm()
  // 根据当前状态选择对应的界面或交互分支。
  if (row) {
    // 统一处理异步操作失败和资源收尾。
    try { await loadSubscriptionProducts(row.provider_id) }
    // 统一处理异步操作失败和资源收尾。
    catch (error) { ElMessage.error(getErrorMessage(error, t('subscriptions.loadFailed'))); return }
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (row) {
    // 统一处理异步操作失败和资源收尾。
    try {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const params = row.scope === 'system' ? {} : scopedParams()
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const data = await supply.accountPoolMemberships(row.id, params)
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const membershipPools = (data.items || []).map(item => item.pool).filter(Boolean)
      // 同步 accountForm.pool_ids 的阶段状态，使后续读取反映本次处理结果
      accountForm.pool_ids = membershipPools.map(pool => pool.id)
      // 同步 accountPoolSelectedOptions.value 的阶段状态，使后续读取反映本次处理结果
      accountPoolSelectedOptions.value = membershipPools.map(accountPoolOption)
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch (error) {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(getErrorMessage(error, t('supply.fe03.poolLoadFailed')))
      // 结束当前分支并向调用方传递结果或错误。
      return
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (!accountUsesSubscriptionProduct.value) {
      // 统一处理异步操作失败和资源收尾。
      try {
        // 通过 loadAccountCostForm 完成 SupplyManagement 此阶段的边界操作
        await loadAccountCostForm(row)
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch (error) {
        // 通过 ElMessage.error 展示该操作的反馈信息
        ElMessage.error(getErrorMessage(error, t('supply.fe03.costLoadFailed')))
        // 同步 costFormSnapshot.value 的阶段状态，使后续读取反映本次处理结果
        costFormSnapshot.value = costFormSignature()
      }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else costFormSnapshot.value = costFormSignature()
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 同步 costFormSnapshot.value 的阶段状态，使后续读取反映本次处理结果
    costFormSnapshot.value = costFormSignature()
  }
  // 同步 accountDialog.value 的阶段状态，使后续读取反映本次处理结果
  accountDialog.value = true
}
/** 处理 costVersionPayload 相关的页面状态与交互。 */
function costVersionPayload() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const common = { enterprise_id: enterpriseId.value, cost_mode: costForm.cost_mode, settlement_currency: String(costForm.settlement_currency || '').toUpperCase(), effective_from: toUtcIsoString(costForm.effective_from), formula_version: 'cost-formula-v1' }
  // 根据当前状态选择对应的界面或交互分支。
  if (costForm.cost_mode === 'subscription') return { ...common, pricing_strategy: null, subscription_fee_amount: costForm.subscription_fee_amount, billing_interval: costForm.billing_interval, billing_interval_count: costForm.billing_interval_count, billing_cycle_anchor_at: toUtcIsoString(costForm.billing_cycle_anchor_at), billing_timezone: costForm.billing_timezone, recognition_method: 'billing_cycle', recognition_proration_basis: 'calendar_time' }
  // 结束当前分支并向调用方传递结果或错误。
  return { ...common, pricing_strategy: costForm.pricing_strategy, minimum_charge: costForm.minimum_charge }
}
/** 处理 accountCostProfilePayload 相关的页面状态与交互。 */
function accountCostProfilePayload({ supersede = false } = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const rateLine = costForm.cost_mode === 'payg' && costForm.pricing_strategy === 'dimension_rates'
    ? { enterprise_id: enterpriseId.value, provider_model_id: null, service_tier: 'standard', usage_dimension: costForm.usage_dimension, quantity_unit: costForm.usage_dimension === 'per_request' ? 'request' : 'token', unit_size: costForm.unit_size, settlement_unit_rate: costForm.settlement_unit_rate }
    : null
  // 结束当前分支并向调用方传递结果或错误。
  return {
    version: supersede ? replacementCostPayload() : costVersionPayload(),
    rate_line: rateLine,
    supersede_active: supersede
  }
}
/** 处理 saveAccount 相关的页面状态与交互。 */
async function saveAccount() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!accountFormRef.value || !(await accountFormRef.value.validate().catch(() => false))) return
  // 等待其他表单校验后重新读取当前数字，等待期间的编辑也不能绕过提交门禁。
  if (!validateNumericFields([
    { value: accountForm.max_concurrency, min: 1, required: true, label: t('supply.fields.maxConcurrency') },
    { value: accountForm.priority, min: 0, required: true, label: t('supply.fields.priority') }
  ], t, ElMessage.warning)) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const poolIds = [...new Set((accountForm.pool_ids || []).map(Number).filter(Number.isInteger))]
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const needsPaygCost = !accountFormIsGo.value && accountForm.scope === 'enterprise' && !accountUsesSubscriptionProduct.value && (!accountForm.id || costFormChanged())
  // 根据当前状态选择对应的界面或交互分支。
  if (needsPaygCost && !canPublishCost.value) { ElMessage.error(t('supply.fe03.costPublishRequired')); return }
  // 同步 savingAccount.value 的阶段状态，使后续读取反映本次处理结果
  savingAccount.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const configuration = {
      quota_source_id: accountForm.availability_mode === 'unlimited' ? null : accountForm.quota_source_id,
      pool_ids: poolIds
    }
    // 根据当前状态选择对应的界面或交互分支。
    if (accountForm.id) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const payload = { enterprise_id: accountForm.enterprise_id, account_label: accountForm.account_label, availability_mode: accountForm.availability_mode, purchase_tier: accountForm.purchase_tier || null, manual_status: accountForm.manual_status, max_concurrency: accountForm.max_concurrency, priority: accountForm.priority, weight: accountForm.weight, evidence_mode: accountForm.evidence_mode, unknown_usage_sla_seconds: accountForm.unknown_usage_sla_seconds, unknown_usage_policy_version: accountForm.unknown_usage_policy_version, ...configuration }
      // 根据当前状态选择对应的界面或交互分支。
      if (accountForm.auth_scheme === 'api_key') {
        // 同步 payload.api_key_placement 的阶段状态，使后续读取反映本次处理结果
        payload.api_key_placement = accountForm.api_key_placement
        // 同步 payload.api_key_parameter 的阶段状态，使后续读取反映本次处理结果
        payload.api_key_parameter = accountForm.api_key_parameter
        // 同步 payload.api_key_prefix 的阶段状态，使后续读取反映本次处理结果
        payload.api_key_prefix = accountForm.api_key_prefix || null
        // 根据当前状态选择对应的界面或交互分支。
        if (accountForm.api_key) payload.api_key = accountForm.api_key
      }
      // 根据当前状态选择对应的界面或交互分支。
      if (accountProductChanged.value) {
        // 同步 payload.subscription_product_id 的阶段状态，使后续读取反映本次处理结果
        payload.subscription_product_id = accountForm.subscription_product_id
        // 同步 payload.activation_mode 的阶段状态，使后续读取反映本次处理结果
        payload.activation_mode = accountForm.activation_mode
      }
      // 根据当前状态选择对应的界面或交互分支。
      if (needsPaygCost && costFormChanged()) {
        // 同步 payload.cost_profile 的阶段状态，使后续读取反映本次处理结果
        payload.cost_profile = accountCostProfilePayload({ supersede: true })
      }
      // 通过 supply.updateProviderAccount 完成 SupplyManagement 此阶段的边界操作
      await supply.updateProviderAccount(accountForm.id, payload)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const raw = { provider_id: accountForm.provider_id, account_label: accountForm.account_label, availability_mode: accountForm.availability_mode, purchase_tier: accountForm.purchase_tier || null, auth_scheme: accountForm.auth_scheme, api_key: accountForm.api_key || undefined, api_key_placement: accountForm.api_key_placement, api_key_parameter: accountForm.api_key_parameter, api_key_prefix: accountForm.api_key_prefix || null, max_concurrency: accountForm.max_concurrency, priority: accountForm.priority, weight: accountForm.weight, evidence_mode: accountForm.evidence_mode, unknown_usage_sla_seconds: accountForm.unknown_usage_sla_seconds, unknown_usage_policy_version: accountForm.unknown_usage_policy_version, ...configuration }
      // 根据当前状态选择对应的界面或交互分支。
      if (accountUsesSubscriptionProduct.value) raw.subscription_product_id = accountForm.subscription_product_id
      // 根据当前状态选择对应的界面或交互分支。
      if (needsPaygCost) raw.cost_profile = accountCostProfilePayload()
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const body = accountForm.scope === 'system' ? { ...raw, scope: 'system', system_zero_cost_reason: accountForm.system_zero_cost_reason, system_zero_cost_purpose: accountForm.system_zero_cost_purpose } : scopeBody(raw)
      // 初始化或更新当前状态，供后续渲染和交互使用。
      await supply.createProviderAccount(body)
    }
    // 同步 accountDialog.value 的阶段状态，使后续读取反映本次处理结果
    accountDialog.value = false
    // 通过 Promise.all 完成 SupplyManagement 此阶段的边界操作
    await Promise.all([loadAccounts(), loadPools()])
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('supply.fe03.saved'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, t('supply.fe03.saveFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { savingAccount.value = false }
}
/** 处理 toggleAccount 相关的页面状态与交互。 */
async function toggleAccount(row, enabled) {
  // 同步 statusUpdatingKey.value 的阶段状态，使后续读取反映本次处理结果
  statusUpdatingKey.value = `account:${row.id}`
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 supply.updateProviderAccount 完成 SupplyManagement 此阶段的边界操作
    await supply.updateProviderAccount(row.id, { enterprise_id: row.enterprise_id, manual_status: enabled ? 'enabled' : 'disabled' })
    // 通过 loadAccounts 完成 SupplyManagement 此阶段的边界操作
    await loadAccounts()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('supply.messages.statusUpdated'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { statusUpdatingKey.value = '' }
}
/** 处理 deleteAccount 相关的页面状态与交互。 */
async function deleteAccount(row) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('supply.messages.deleteConfirm', { name: row.account_label }), t('common.delete'), { type: 'warning' })
  // 统一处理异步操作失败和资源收尾。
  try { await supply.deleteProviderAccount(row.id, scopedParams()); await Promise.all([loadAccounts(), loadPools()]); ElMessage.success(t('common.deleted')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const refreshingAccountId = ref(null)
/** 处理 refreshAccountQuota 相关的页面状态与交互。 */
async function refreshAccountQuota(row) {
  // 同步 refreshingAccountId.value 的阶段状态，使后续读取反映本次处理结果
  refreshingAccountId.value = row.id
  // 统一处理异步操作失败和资源收尾。
  try { await supply.refreshQuota(row.id, { reason: 'manual' }, { enterprise_id: row.enterprise_id || undefined }); await loadAccounts(); ElMessage.success(t('supply.messages.quotaRefreshed')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('supply.messages.quotaRefreshFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { refreshingAccountId.value = null }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const poolDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const poolForm = reactive({ id: null, enterprise_id: null, provider_id: null, name: '', code: '', routing_policy: 'priority', models: '', status: 'active' })
/** 处理 openPool 相关的页面状态与交互。 */
function openPool(row = null) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const models = Array.isArray(row?.supported_models) ? row.supported_models : []
  // 通过 Object.assign 完成 SupplyManagement 此阶段的边界操作
  Object.assign(poolForm, row ? { ...row, models: models.join(', ') } : { id: null, enterprise_id: enterpriseId.value, provider_id: null, name: '', code: '', routing_policy: 'priority', models: '', status: 'active' })
  // 同步 poolDialog.value 的阶段状态，使后续读取反映本次处理结果
  poolDialog.value = true
}
/** 处理 savePool 相关的页面状态与交互。 */
async function savePool() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  if (!canConfigureSupply.value) return
  // 根据当前状态选择对应的界面或交互分支。
  if (poolForm.id) await supply.updateAccountPool(poolForm.id, { enterprise_id: poolForm.enterprise_id, name: poolForm.name, routing_policy: poolForm.routing_policy, status: poolForm.status })
  // 根据当前状态选择对应的界面或交互分支。
  else { const body = scopeBody({ provider_id: poolForm.provider_id, name: poolForm.name, code: poolForm.code, routing_policy: poolForm.routing_policy }); if (!body) return; await supply.createAccountPool(body) }
  // 同步 poolDialog.value 的阶段状态，使后续读取反映本次处理结果
  poolDialog.value = false
  // 通过 loadPools 完成 SupplyManagement 此阶段的边界操作
  await loadPools()
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('common.saved'))
}
/** 处理 togglePool 相关的页面状态与交互。 */
async function togglePool(row, enabled) {
  // 同步 statusUpdatingKey.value 的阶段状态，使后续读取反映本次处理结果
  statusUpdatingKey.value = `pool:${row.id}`
  // 统一处理异步操作失败和资源收尾。
  try { await supply.updateAccountPool(row.id, { enterprise_id: row.enterprise_id, status: enabled ? 'active' : 'disabled' }); await loadPools(); ElMessage.success(t('supply.messages.statusUpdated')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { statusUpdatingKey.value = '' }
}
/** 处理 deletePool 相关的页面状态与交互。 */
async function deletePool(row) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('supply.messages.deleteConfirm', { name: row.name }), t('common.delete'), { type: 'warning' })
  // 统一处理异步操作失败和资源收尾。
  try { await supply.deleteAccountPool(row.id, scopedParams()); await loadPools(); ElMessage.success(t('common.deleted')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const poolDetailDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedPool = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const poolMemberships = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const poolAvailability = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const membershipAccountId = ref(null)
/** 处理 openPoolDetail 相关的页面状态与交互。 */
async function openPoolDetail(row) { selectedPool.value = row; membershipAccountId.value = null; poolDetailDrawer.value = true; const [memberships, availability] = await Promise.all([supply.poolMemberships(row.id, scopedParams()), supply.poolAvailabilitySummary(row.id, scopedParams())]); poolMemberships.value = memberships.items || []; poolAvailability.value = availability }
/** 处理 addMembership 相关的页面状态与交互。 */
async function addMembership() { await supply.addPoolMembership(selectedPool.value.id, { enterprise_id: enterpriseId.value, account_id: membershipAccountId.value }); await openPoolDetail(selectedPool.value); await loadPools() }
/** 处理 toggleMembership 相关的页面状态与交互。 */
async function toggleMembership(row, enabled) {
  // 同步 statusUpdatingKey.value 的阶段状态，使后续读取反映本次处理结果
  statusUpdatingKey.value = `membership:${row.id}`
  // 统一处理异步操作失败和资源收尾。
  try { await supply.updatePoolMembership(selectedPool.value.id, row.id, { enterprise_id: selectedPool.value.enterprise_id, enabled }); await openPoolDetail(selectedPool.value) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
  // 统一处理异步操作失败和资源收尾。
  finally { statusUpdatingKey.value = '' }
}
/** 处理 deleteMembership 相关的页面状态与交互。 */
async function deleteMembership(row) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('supply.messages.deleteConfirm', { name: accountName(row.account_id) }), t('common.delete'), { type: 'warning' })
  // 统一处理异步操作失败和资源收尾。
  try { await supply.deletePoolMembership(selectedPool.value.id, row.id, scopedParams()); await openPoolDetail(selectedPool.value); await loadPools(); ElMessage.success(t('common.deleted')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { ElMessage.error(getErrorMessage(error, t('common.requestFailed'))) }
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const supplyDetailDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailTab = ref('windows')
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedAccount = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detail = reactive({ windows: [], guardrails: [] })
// 初始化或更新当前状态，供后续渲染和交互使用。
const emptyWindowMessage = computed(() => selectedAccount.value?.availability_mode === 'unlimited' ? t('supply.fe03.unlimitedNoWindow') : selectedAccount.value?.availability_mode === 'prepaid_balance' ? t('supply.fe03.noNativeBalanceObservation') : t('supply.fe03.noRawWindow'))
// 详情查询绑定被点击行而不是当前企业筛选，序号阻止较慢响应覆盖新选择。
const detailLoading = ref(false)
// 将 detailError 纳入响应式状态，使界面跟随其变化更新
const detailError = ref('')
// 保存 detailRequestSequence 的阶段状态，供 SupplyManagement 后续判断与输出使用
let detailRequestSequence = 0
/** 读取所选账号详情；企业上下文始终来自已授权列表行。 */
async function loadSupplyDetail() {
  // 未选行时不发请求，系统账号保持无企业参数，企业账号携带所属企业。
  const row = selectedAccount.value
  // 根据 row 区分处理路径，只推进当前适用的逻辑
  if (!row) return
  // 保存 sequence 的阶段状态，供 SupplyManagement 后续判断与输出使用
  const sequence = ++detailRequestSequence
  // 保存 params 的阶段状态，供 SupplyManagement 后续判断与输出使用
  const params = row.scope !== 'system' && row.enterprise_id != null ? { enterprise_id: row.enterprise_id } : {}
  // 同步 detailLoading.value 的阶段状态，使后续读取反映本次处理结果
  detailLoading.value = true
  // 同步 detailError.value 的阶段状态，使后续读取反映本次处理结果
  detailError.value = ''
  // 同步 detail.windows 的阶段状态，使后续读取反映本次处理结果
  detail.windows = []
  // 同步 detail.guardrails 的阶段状态，使后续读取反映本次处理结果
  detail.guardrails = []
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 两个读取接口共享该行范围，后台仍负责鉴权。
    const [windows, guardrails] = await Promise.all([
      supply.quotaWindows(row.id, params), supply.windowGuardrailPolicies(row.id, params)
    ])
    // 根据 sequence、detailRequestSequence 区分处理路径，只推进当前适用的逻辑
    if (sequence !== detailRequestSequence) return
    // 同步 detail.windows 的阶段状态，使后续读取反映本次处理结果
    detail.windows = windows.items || []
    // 同步 detail.guardrails 的阶段状态，使后续读取反映本次处理结果
    detail.guardrails = guardrails.items || []
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 旧请求失败不得覆盖新账号详情；当前错误明确显示，不伪装为无观测。
    if (sequence === detailRequestSequence) detailError.value = getErrorMessage(error, t('common.loadFailedDescription'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 仅当前读取负责结束加载状态。
    if (sequence === detailRequestSequence) detailLoading.value = false
  }
}
/** 处理 openSupplyDetail 相关的页面状态与交互。 */
async function openSupplyDetail(row) { selectedAccount.value = row; detailTab.value = 'windows'; supplyDetailDrawer.value = true; await loadSupplyDetail() }

// 初始化或更新当前状态，供后续渲染和交互使用。
const guardrailDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const guardrailForm = reactive({})
/** 处理 openGuardrail 相关的页面状态与交互。 */
function openGuardrail(row = null) { Object.assign(guardrailForm, row ? { ...row } : { id: null, window_type: selectedAccount.value.availability_mode === 'prepaid_balance' ? 'balance' : 'monthly', enabled: true, reserve_mode: selectedAccount.value.availability_mode === 'prepaid_balance' ? 'native_balance_only' : 'observed_only', native_balance_floor: null, native_balance_unit: null, safety_ratio: '0.9', fallback_only: true }); guardrailDialog.value = true }
/** 处理 saveGuardrail 相关的页面状态与交互。 */
async function saveGuardrail() { const nativeBalance = guardrailForm.reserve_mode === 'native_balance_only'; const body = { enterprise_id: selectedAccount.value.enterprise_id, window_type: guardrailForm.window_type, enabled: guardrailForm.enabled, reserve_mode: guardrailForm.reserve_mode, native_balance_floor: nativeBalance ? guardrailForm.native_balance_floor : null, native_balance_unit: nativeBalance ? guardrailForm.native_balance_unit : null, safety_ratio: guardrailForm.safety_ratio, fallback_only: guardrailForm.fallback_only }; if (guardrailForm.id) await supply.updateWindowGuardrailPolicy(selectedAccount.value.id, body); else await supply.createWindowGuardrailPolicy(selectedAccount.value.id, body); guardrailDialog.value = false; await loadSupplyDetail() }

// 初始化或更新当前状态，供后续渲染和交互使用。
const capPolicyDialog = ref(false)
const capSaving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const capForm = reactive({ id: null, scope_type: 'enterprise', scope_id: null, version: null, version_no: 1, effective_from_cycle_key: '', lines: [] })
// 初始化或更新当前状态，供后续渲染和交互使用。
let capLineSequence = 0
// 初始化或更新当前状态，供后续渲染和交互使用。
const capFormRatioTotal = computed(() => ratioTotal(capForm.lines))
// 依赖配比行：总和必须为 1 才允许提交容量策略
const capFormRatioValid = computed(() => ratioIsOne(capForm.lines))
// 定义 addCapLine 的前端行为与交互边界。
function addCapLine() { capForm.lines.push({ localId: ++capLineSequence, provider_id: null, ratio: '' }) }
// 定义 openCapPolicy 的前端行为与交互边界。
function openCapPolicy(row = null) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const sameScope = row ? capPolicies.value.filter(item => item.scope_type === row.scope_type && Number(item.scope_id) === Number(row.scope_id)) : []
  // 通过 Object.assign 完成 SupplyManagement 此阶段的边界操作
  Object.assign(capForm, row ? { id: row.id, version: row.version, scope_type: row.scope_type, scope_id: row.scope_id, version_no: row.version_no, effective_from_cycle_key: row.effective_from_cycle_key, lines: (row.lines || []).map(line => ({ ...line, localId: ++capLineSequence })) } : { id: null, scope_type: 'enterprise', scope_id: enterpriseId.value, version_no: Math.max(0, ...sameScope.map(item => Number(item.version_no))) + 1, effective_from_cycle_key: '', lines: [] })
  // 根据当前状态选择对应的界面或交互分支。
  if (!capForm.lines.length) addCapLine()
  // 同步 capPolicyDialog.value 的阶段状态，使后续读取反映本次处理结果
  capPolicyDialog.value = true
}
/** 处理 saveCapPolicy 相关的页面状态与交互。 */
async function saveCapPolicy() {
  // 非法原文、超界和空必填字段在任何请求及 Number 转换前拒绝。
  if (!validateNumericFields([
    { value: capForm.version_no, min: 1, required: true, label: t('supply.columns.version') }
  ], t, ElMessage.warning)) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!capFormRatioValid.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  if (capSaving.value || !capForm.scope_id) return
  const lines = capForm.lines.map(line => ({ provider_id: Number(line.provider_id), ratio: String(line.ratio) }))
  const body = { enterprise_id: enterpriseId.value, lines }
  capSaving.value = true
  try {
    if (capForm.id) {
      await supply.updateProviderUsageCapPolicy(capForm.id, { ...body, version: capForm.version })
    } else {
      await supply.createProviderUsageCapPolicy({
        ...body, scope_type: capForm.scope_type, scope_id: Number(capForm.scope_id), version_no: Number(capForm.version_no)
      })
    }
  } finally { capSaving.value = false }
  capPolicyDialog.value = false
  // 通过 loadCapPolicies 完成 SupplyManagement 此阶段的边界操作
  await loadCapPolicies()
}
/** 处理 publishCapPolicy 相关的页面状态与交互。 */
async function publishCapPolicy(row) {
  if (!ratioIsOne(row.lines)) return
  try {
    await ElMessageBox.confirm(t('supply.fe03.publishNextCyclePrompt', {
      cycle: row.effective_from_cycle_key, version: row.version_no
    }), t('supply.fe03.publish'), { type: 'warning' })
  } catch { return }
  await supply.publishProviderUsageCapPolicy(row.id, {
    enterprise_id: row.enterprise_id, next_cycle_key: row.effective_from_cycle_key, version: row.version
  })
  await loadCapPolicies()
}

const projectionDrawer = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const capUsageFilters = reactive({ accessKeyId: null, departmentId: null, cycleKey: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const capProjections = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const capReservations = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const capResolution = ref(null)
/** 处理 loadCapUsage 相关的页面状态与交互。 */
async function loadCapUsage() { if (!enterpriseId.value && auth.isAdmin) return; const params = scopedParams({ access_key_id: capUsageFilters.accessKeyId || undefined }); const [projections, reservations, resolution] = await Promise.all([supply.providerUsageCapProjections(params), supply.providerUsageCapReservations(params), supply.resolveProviderUsageCapPolicy(scopedParams({ access_key_id: capUsageFilters.accessKeyId || undefined, department_id: capUsageFilters.departmentId || undefined, cycle_key: capUsageFilters.cycleKey ? toUtcIsoString(capUsageFilters.cycleKey) : undefined }))]); capProjections.value = projections.items || []; capReservations.value = reservations.items || []; capResolution.value = resolution }

// Quota details and provider expansion stay local to this page and never fetch per collapsed row.
const quotaDrawerAccount = ref(null)
// 将 collapsedProviders 纳入响应式状态，使界面跟随其变化更新
const collapsedProviders = reactive({})

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadAll)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.enterprise-select { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 230px; }
/* 将下列呈现约束限定到 .scope-alert, .section-alert，避免影响其他区域 */
.scope-alert, .section-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .supply-tabs，避免影响其他区域 */
.supply-tabs { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 将下列呈现约束限定到 .filters，避免影响其他区域 */
.filters { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .filters > *，避免影响其他区域 */
.filters > * { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 180px; }
/* 将下列呈现约束限定到 .filters－wide > *，避免影响其他区域 */
.filters--wide > * { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 210px; }
/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */
.form-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 0 18px; }
/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */
.span-2 { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-column: 1 / -1; }
/* 将下列呈现约束限定到 .inline-fields，避免影响其他区域 */
.inline-fields { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 100%; }
/* 将下列呈现约束限定到 .inline-fields > *，避免影响其他区域 */
.inline-fields > * { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex: 1; }
/* 将下列呈现约束限定到 .inline-fields > span，避免影响其他区域 */
.inline-fields > span { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex: 0; }
/* 将下列呈现约束限定到 .request-preview-card，避免影响其他区域 */
.request-preview-card { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
/* 将下列呈现约束限定到 .request-preview-help，避免影响其他区域 */
.request-preview-help { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 14px; }
/* 将下列呈现约束限定到 .request-preview-code，避免影响其他区域 */
.request-preview-code { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 14px 0 0; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 12px; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ overflow-x: auto; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: var(--radius-md); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg-soft); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-primary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font: 12px/1.6 ui-monospace, SFMono-Regular, Consolas, monospace; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ white-space: pre-wrap; /* 定义内容超出可用区域时的呈现边界，保持布局可控 */ word-break: break-word; }
/* 将下列呈现约束限定到 .source-test-results，避免影响其他区域 */
.source-test-results { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 14px; }
/* 将下列呈现约束限定到 .option-hint，避免影响其他区域 */
.option-hint { /* 固定此区域的 float 呈现规则，保持组件样式契约一致 */ float: right; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 18px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); }
/* 将下列呈现约束限定到 .account-groups，避免影响其他区域 */
.account-groups { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 8px; }
/* 将下列呈现约束限定到 .account-group，避免影响其他区域 */
.account-group { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 将下列呈现约束限定到 .account-group__head，避免影响其他区域 */
.account-group__head {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-wrap: wrap;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 10px;
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 10px 8px 8px;
}
/* 将下列呈现约束限定到 .account-group__toggle，避免影响其他区域 */
.account-group__toggle { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 26px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 26px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 0; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: transparent; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 18px; /* 约束此区域的指针与选择行为，使交互范围符合用途 */ cursor: pointer; }
/* 将下列呈现约束限定到 .account-group__toggle:focus-visible，避免影响其他区域 */
.account-group__toggle:focus-visible { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ outline: 2px solid var(--el-color-primary); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 4px; }
/* 将下列呈现约束限定到 .account-group__dot，避免影响其他区域 */
.account-group__dot {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 8px;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  height: 8px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  border-radius: 50%;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  background: var(--el-color-primary);
}
/* 将下列呈现约束限定到 .account-group__name，避免影响其他区域 */
.account-group__name { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 650; }
/* 将下列呈现约束限定到 .account-group__meta，避免影响其他区域 */
.account-group__meta { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .account-name，避免影响其他区域 */
.account-name { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .account-sub，避免影响其他区域 */
.account-sub { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 2px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 12px; }
/* 将下列呈现约束限定到 .account-actions，避免影响其他区域 */
.account-actions { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 6px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: nowrap; }
/* 将下列呈现约束限定到 .account-actions :deep(.el-button)，避免影响其他区域 */
.account-actions :deep(.el-button) { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 32px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ height: 32px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex: 0 0 32px; }
/* 紧凑账号操作栏使用 gap 控制间距，覆盖其他表格的按钮相邻外边距。 */
.account-actions > .configuration-action { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 0; }
/* 包装层让禁用按钮也能显示原因，并与相邻操作按钮保持间距。 */
.configuration-action { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: inline-flex; /* 固定此区域的 vertical-align 呈现规则，保持组件样式契约一致 */ vertical-align: middle; }
/* 将下列呈现约束限定到 .el-button + .configuration-action，避免影响其他区域 */
.el-button + .configuration-action { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 12px; }
/* 将下列呈现约束限定到 .ratio-tags，避免影响其他区域 */
.ratio-tags { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 6px; }
/* 将下列呈现约束限定到 .ratio-line，避免影响其他区域 */
.ratio-line { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr 180px auto; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 10px; }
/* 将下列呈现约束限定到 .metric-grid，避免影响其他区域 */
.metric-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 14px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 20px; }
/* 将下列呈现约束限定到 .metric-grid section，避免影响其他区域 */
.metric-grid section { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 4px; /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 18px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--app-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: var(--radius-lg); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ background: var(--app-card-bg); }
/* 将下列呈现约束限定到 .metric-grid strong，避免影响其他区域 */
.metric-grid strong { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 24px; }
/* 将下列呈现约束限定到 .metric-grid span，避免影响其他区域 */
.metric-grid span { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); }
/* 将下列呈现约束限定到 .section-block，避免影响其他区域 */
.section-block { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 18px 0; }
/* 将下列呈现约束限定到 .top-gap，避免影响其他区域 */
.top-gap { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
/* 将下列呈现约束限定到 h3，避免影响其他区域 */
h3 { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 24px 0 12px; /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-size: 15px; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 760px) {
  /* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */
  .form-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; }
  /* 将下列呈现约束限定到 .span-2，避免影响其他区域 */
  .span-2 { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-column: auto; }
  /* 将下列呈现约束限定到 .ratio-line，避免影响其他区域 */
  .ratio-line { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; }
  /* 将下列呈现约束限定到 .metric-grid，避免影响其他区域 */
  .metric-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; }
}
</style>

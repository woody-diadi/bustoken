<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer
    layout="domain-page"
    :title="pageTitle"
    :subtitle="pageDescription"
    :busy="loading"
    :error-message="loadError"
    @retry="loadCurrentTab"
  >
    <!-- Recover the original money request before starting another operation. -->
    <QuotaMutationRecovery @completed="finishQuotaMutation" />
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
      <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
      <LazyRemoteSelect
        v-if="auth.isAdmin && !isEmployee"
        v-model="enterpriseId"
        class="enterprise-input"
        :load-options="enterpriseLookup"
        :placeholder="t('quotaGovernance.enterpriseId')"
        @change="handleEnterpriseChange"
      />
      <!-- 用 FilterActions 组织此区域的内容层级与展示边界；处理 search 事件；处理 reset 事件 --><FilterActions @search="applyAccountFilters" @reset="resetAccountFilters">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle :title="t('quotaGovernance.refresh')" :aria-label="t('quotaGovernance.refresh')" @click="loadCurrentTab" />
      </FilterActions>
    </template>

    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
      class="unit-note"
      type="info"
      :closable="false"
      show-icon
      :title="t('quotaGovernance.quotaEqNote')"
    />

    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 isEmployee 时显示 --><template v-if="isEmployee">
      <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert class="key-security-note" type="info" :closable="false" show-icon :title="t('quotaGovernance.myKeysSecurityNote')" />
        <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 class="section-heading">{{ t('quotaGovernance.sections.pendingClaims') }}</h2>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="pendingIssuances" v-loading="loading">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('quotaGovernance.columns.name')" min-width="150" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.primaryScope')" width="120">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('keyScope', issuanceScope(row)) }}</template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.subject')" min-width="150">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ issuanceSubject(row) }}</template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.authorizedQuota')" min-width="140">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatQuotaEq(row.allocated_quota_eq) }}</template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.claimExpiresAt')" min-width="180">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.claim_expires_at" /></template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.operation')" width="110">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-button link type="primary" :loading="claimingId === row.id" @click="claimIssuance(row)">{{ t('quotaGovernance.actions.claimKey') }}</el-button>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 issuancePagination.page；绑定 issuancePagination.pageSize；处理 size-change 事件；处… --><AppPagination
          v-model:page="issuancePagination.page"
          v-model:page-size="issuancePagination.pageSize"
          :page-sizes="[20, 50, 100]"
          :total="issuancePagination.total"
          @size-change="issuancePagination.page = 1"
          @change="loadEmployeeData"
        />
      </section>

      <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
        <!-- 用 h2 组织此区域的内容层级与展示边界 --><h2 class="section-heading">{{ t('quotaGovernance.sections.issuedKeys') }}</h2>
        <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="ownKeys" v-loading="loading">
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('quotaGovernance.columns.name')" min-width="150" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="key_prefix" :label="t('quotaGovernance.columns.keyPrefix')" min-width="120" />
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.primaryScope')" width="120">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('keyScope', row.scope_type) }}</template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.subject')" min-width="150">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ keySubject(row) }}</template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.client')" min-width="210">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ clientTypesLabel(row.allowed_client_types) }}</template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.availableQuota')" min-width="140">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <span v-if="keyBalance(row) === null">-</span>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>{{ formatQuotaEq(keyBalance(row)) }}</span>
            </template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.expiresAt')" min-width="170">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.expires_at" /></template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.status')" width="110">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="keyStatusTagType(row.status)">{{ valueLabel('keyStatus', row.status) }}</el-tag></template>
          </el-table-column>
          <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.operation')" width="100">
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
              <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
              <el-button v-if="['active', 'disabled'].includes(row.status)" link type="primary" :loading="rotatingId === row.id" @click="rotateOwnKey(row)">{{ t('quotaGovernance.actions.rotate') }}</el-button>
            </template>
          </el-table-column>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
        </el-table>
        <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 keyPagination.page；绑定 keyPagination.pageSize；处理 size-change 事件；处理 change 事件 --><AppPagination
          v-model:page="keyPagination.page"
          v-model:page-size="keyPagination.pageSize"
          :page-sizes="[20, 50, 100]"
          :total="keyPagination.total"
          @size-change="keyPagination.page = 1"
          @change="loadEmployeeData"
        />
      </section>
    </template>

    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 tab；处理 tab-change 事件 --><el-tabs v-model="tab" @tab-change="handleTabChange">
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('quotaGovernance.tabs.accounts')" name="accounts">
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="filter-band">
            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountFilters.keyword；处理 keyup 事件 --><el-input v-model="accountFilters.keyword" clearable :placeholder="t('quotaGovernance.filters.keyword')" @keyup.enter="applyAccountFilters" />
            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountFilters.departmentId；处理 change 事件 --><LazyRemoteSelect
              :key="`account-department-${enterpriseId || 'all'}`"
              v-model="accountFilters.departmentId"
              :load-options="departmentLookup"
              :placeholder="t('quotaGovernance.filters.department')"
              @change="applyAccountFilters"
            />
            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountFilters.projectId；处理 change 事件 --><LazyRemoteSelect
              :key="`account-project-${enterpriseId || 'all'}`"
              v-model="accountFilters.projectId"
              :load-options="projectLookup"
              :placeholder="t('quotaGovernance.filters.project')"
              @change="applyAccountFilters"
            />
            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountFilters.ownerUserId；处理 change 事件 --><LazyRemoteSelect
              :key="`account-owner-${enterpriseId || 'all'}`"
              v-model="accountFilters.ownerUserId"
              :load-options="employeeLookup"
              :placeholder="t('quotaGovernance.filters.employee')"
              @change="applyAccountFilters"
            />
            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 accountFilters.accessKeyId；处理 change 事件 --><LazyRemoteSelect
              :key="`account-key-${enterpriseId || 'all'}`"
              v-model="accountFilters.accessKeyId"
              :load-options="accessKeyLookup"
              :placeholder="t('quotaGovernance.filters.accessKey')"
              @change="applyAccountFilters"
            />
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountFilters.scopeType；处理 change 事件 --><el-select v-model="accountFilters.scopeType" clearable :placeholder="t('quotaGovernance.filters.scope')" @change="applyAccountFilters">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in QUOTA_ACCOUNT_SCOPE_TYPES 重复渲染 --><el-option v-for="item in QUOTA_ACCOUNT_SCOPE_TYPES" :key="item" :label="valueLabel('scope', item)" :value="item" />
            </el-select>
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountFilters.status；处理 change 事件 --><el-select v-model="accountFilters.status" clearable :placeholder="t('quotaGovernance.filters.status')" @change="applyAccountFilters">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in QUOTA_ACCOUNT_STATUSES 重复渲染 --><el-option v-for="item in QUOTA_ACCOUNT_STATUSES" :key="item" :label="valueLabel('accountStatus', item)" :value="item" />
            </el-select>
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 accountFilters.cycle；处理 change 事件 --><el-select v-model="accountFilters.cycle" clearable :placeholder="t('quotaGovernance.filters.cycle')" @change="applyAccountFilters">
              <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="with" :label="t('quotaGovernance.filters.cycleWith')" />
              <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option value="without" :label="t('quotaGovernance.filters.cycleWithout')" />
            </el-select>
            <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 accountFilters.lowBalance；处理 change 事件 --><el-checkbox v-model="accountFilters.lowBalance" class="low-balance-check" @change="applyAccountFilters">{{ t('quotaGovernance.filters.lowBalance') }}</el-checkbox>
          </section>
          <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.accounts', { count: accountPagination.total }) }}</span>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManageQuota 时显示；处理 click 事件 --><el-button v-if="canManageQuota" type="primary" :icon="Plus" @click="openAllocateDialog">
              {{ t('quotaGovernance.actions.allocate') }}
            </el-button>
          </TableToolbar>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="visibleAccounts" v-loading="loading">
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="code" :label="t('quotaGovernance.columns.code')" min-width="130" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('quotaGovernance.columns.name')" min-width="170" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.scope')" width="130">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('scope', row.scope_type) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.subject')" min-width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ subjectLabel(row) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.parentAccount')" min-width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountLabel(row.parent_quota_account_id) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.balance')" min-width="320">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <span v-if="balanceOf(row.id) === undefined" class="balance-loading">{{ t('common.loading') }}</span>
                <!-- 用 div 组织此区域的内容层级与展示边界；在 balanceOf(row.id) 时显示 --><div v-else-if="balanceOf(row.id)" class="balance-cell">
                  <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.values.credited') }} {{ formatQuotaEq(balanceOf(row.id).credited_quota_eq) }}</span>
                  <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.values.debited') }} {{ formatQuotaEq(balanceOf(row.id).debited_quota_eq) }}</span>
                  <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.values.reserved') }} {{ formatQuotaEq(balanceOf(row.id).reserved_quota_eq) }}</span>
                  <!-- 用 span 组织此区域的内容层级与展示边界 --><span class="balance-available">{{ t('quotaGovernance.values.available') }} {{ formatQuotaEq(balanceOf(row.id).available_quota_eq) }}</span>
                </div>
                <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else>-</span>
              </template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.status')" width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <el-tag :type="accountStatusTagType(row.status)">{{ valueLabel('accountStatus', row.status) }}</el-tag>
                <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 balanceOf(row.id)?.overdrawn 时显示 --><el-tag v-if="balanceOf(row.id)?.overdrawn" type="danger" class="state-tag">{{ t('quotaGovernance.values.overdrawn') }}</el-tag>
                <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 isAccountWarning(row) 时显示 --><el-tag v-else-if="isAccountWarning(row)" type="warning" class="state-tag">{{ t('quotaGovernance.values.lowBalance') }}</el-tag>
              </template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.operation')" width="240">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <el-button v-if="canManageQuota && row.status === 'active'" link type="primary" @click="openAdjustDialog(row)">{{ t('quotaGovernance.actions.adjust') }}</el-button>
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManageQuota && row.status === 'active' && ro… 时显示；处理 click 事件 --><el-button v-if="canManageQuota && row.status === 'active' && row.parent_quota_account_id" link type="primary" @click="openReclaimDialog(row)">{{ t('quotaGovernance.actions.reclaim') }}</el-button>
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button v-if="isDepartmentHead && row.scope_type === 'access_key' && row.status === 'active' && row.parent_quota_account_id" link type="primary" @click="openKeyTopUp(row)">{{ t('quotaGovernance.actions.allocate') }}</el-button>
                <el-button link type="primary" @click="viewAccountTransactions(row)">{{ t('quotaGovernance.actions.viewTransactions') }}</el-button>
              </template>
            </el-table-column>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
          </el-table>
          <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 accountPagination.page；绑定 accountPagination.pageSize；处理 size-change 事件；处理 … --><AppPagination
            v-model:page="accountPagination.page"
            v-model:page-size="accountPagination.pageSize"
            :page-sizes="[20, 50, 100]"
            :total="accountPagination.total"
            @size-change="accountPagination.page = 1"
            @change="loadAccounts"
          />
        </el-tab-pane>

        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('quotaGovernance.tabs.transactions')" name="transactions">
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="filter-band is-transactions">
            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 transactionFilters.accountId；处理 change 事件 --><LazyRemoteSelect
              :key="`txn-account-${enterpriseId || 'all'}`"
              v-model="transactionFilters.accountId"
              :load-options="quotaAccountLookup"
              :selected-options="transactionAccountSelection"
              :placeholder="t('quotaGovernance.filters.account')"
              @change="applyTransactionFilters"
            />
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 transactionFilters.type；处理 change 事件 --><el-select v-model="transactionFilters.type" clearable :placeholder="t('quotaGovernance.filters.transactionType')" @change="applyTransactionFilters">
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in QUOTA_TRANSACTION_TYPES 重复渲染 --><el-option v-for="item in QUOTA_TRANSACTION_TYPES" :key="item" :label="valueLabel('txnType', item)" :value="item" />
            </el-select>
          </section>
          <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.transactions', { count: transactionPagination.total }) }}</span>
          </TableToolbar>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="transactions" v-loading="loading">
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="occurred_at" :label="t('quotaGovernance.columns.occurredAt')" min-width="180">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.occurred_at" /></template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="transaction_no" :label="t('quotaGovernance.columns.transactionNo')" min-width="170" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.transactionType')" width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="txnTypeTagType(row.transaction_type)">{{ valueLabel('txnType', row.transaction_type) }}</el-tag></template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.sourceAccount')" min-width="160">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountLabel(row.source_quota_account_id) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.targetAccount')" min-width="160">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountLabel(row.target_quota_account_id) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.amount')" min-width="130">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatQuotaEq(row.quota_eq_amount) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.reason')" min-width="170">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ row.operation_reason?.name || '-' }}</span><!-- 用 small 组织此区域的内容层级与展示边界；在 row.operation_reason?.code 时显示 --><small v-if="row.operation_reason?.code"> ({{ row.operation_reason.code }})</small><!-- 用 div 组织此区域的内容层级与展示边界；在 row.note 时显示 --><div v-if="row.note">{{ row.note }}</div></template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.exemption')" min-width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <el-tag v-if="row.provider_cap_exempt" type="warning" class="state-tag">{{ t('quotaGovernance.values.providerCapExempt') }}</el-tag>
                <!-- 用紧凑标签区分记录状态或类别，便于快速扫描；在 row.assessment_exempt 时显示 --><el-tag v-if="row.assessment_exempt" type="info" class="state-tag">{{ t('quotaGovernance.values.assessmentExempt') }}</el-tag>
                <!-- 用 span 组织此区域的内容层级与展示边界；在 !row.provider_cap_exempt && !row.assessment_exe… 时显示 --><span v-if="!row.provider_cap_exempt && !row.assessment_exempt">-</span>
              </template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.actor')" min-width="120">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ actorLabel(row) }}</template>
            </el-table-column>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
          </el-table>
          <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 transactionPagination.page；绑定 transactionPagination.pageSize；处理 size-chang… --><AppPagination
            v-model:page="transactionPagination.page"
            v-model:page-size="transactionPagination.pageSize"
            :page-sizes="[20, 50, 100]"
            :total="transactionPagination.total"
            @size-change="transactionPagination.page = 1"
            @change="loadTransactions"
          />
        </el-tab-pane>

        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('quotaGovernance.tabs.cycles')" name="cycles">
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
            <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.policies', { count: policyPagination.total }) }}</span>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManageQuota 时显示；处理 click 事件 --><el-button v-if="canManageQuota" type="primary" :icon="Plus" @click="openPolicyDialog()">{{ t('quotaGovernance.actions.createPolicy') }}</el-button>
            </TableToolbar>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="cyclePolicies" v-loading="loading">
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.account')" min-width="180">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountLabel(row.quota_account_id) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.fundingAccount')" min-width="170">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.funding_quota_account_id ? accountLabel(row.funding_quota_account_id) : t('quotaGovernance.values.externalCredit') }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.period')" width="110">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('policyPeriod', row.period_type) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="timezone" :label="t('quotaGovernance.columns.timezone')" min-width="130" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.allocation')" min-width="130">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatQuotaEq(row.allocation_quota_eq) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.queueEnabled')" width="100">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 BooleanStatusTag 组织此区域的内容层级与展示边界 --><BooleanStatusTag :active="row.queue_enabled" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.enabled')" width="90">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 BooleanStatusTag 组织此区域的内容层级与展示边界 --><BooleanStatusTag :active="row.enabled" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.nextCycleAt')" min-width="180">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.next_cycle_at" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canManageQuota 时显示 --><el-table-column v-if="canManageQuota" :label="t('quotaGovernance.columns.operation')" width="90">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <el-button link type="primary" @click="openPolicyDialog(row)">{{ t('common.edit') }}</el-button>
                </template>
              </el-table-column>
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
            </el-table>
            <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 policyPagination.page；绑定 policyPagination.pageSize；处理 size-change 事件；处理 ch… --><AppPagination
              v-model:page="policyPagination.page"
              v-model:page-size="policyPagination.pageSize"
              :page-sizes="[20, 50, 100]"
              :total="policyPagination.total"
              @size-change="policyPagination.page = 1"
              @change="loadPolicies"
            />
          </section>

          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
            <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.cycles', { count: cyclePagination.total }) }}</span>
              <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 cycleFilters.accountId；处理 change 事件 --><LazyRemoteSelect
                :key="`cycle-account-${enterpriseId || 'all'}`"
                v-model="cycleFilters.accountId"
                class="cycle-account-filter"
                :load-options="quotaAccountLookup"
                :selected-options="cycleAccountSelection"
                :placeholder="t('quotaGovernance.filters.account')"
                @change="loadCycles"
              />
            </TableToolbar>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="cycles" v-loading="loading">
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="cycle_key" :label="t('quotaGovernance.columns.cycleKey')" min-width="170" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.account')" min-width="160">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountLabel(row.quota_account_id) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.periodRange')" min-width="210">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.period_start" /> ~ <!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.period_end" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.cycleAmounts')" min-width="260">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <div class="balance-cell">
                    <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.values.credited') }} {{ formatQuotaEq(row.credited_quota_eq) }}</span>
                    <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.values.expired') }} {{ formatQuotaEq(row.expired_quota_eq) }}</span>
                    <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.values.liability') }} {{ formatQuotaEq(row.reservation_liability_quota_eq) }}</span>
                  </div>
                </template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.status')" width="190">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="cycleStatusTagType(row.status)">{{ valueLabel('cycleStatus', row.status) }}</el-tag></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.operation')" width="190">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <el-button link type="primary" @click="viewWaitingRequests(row)">{{ t('quotaGovernance.actions.viewWaiting') }}</el-button>
                  <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canManageQuota && row.status === 'active' 时显示；处理 click 事件 --><el-button v-if="canManageQuota && row.status === 'active'" link type="danger" @click="closeCycle(row)">{{ t('quotaGovernance.actions.closeCycle') }}</el-button>
                </template>
              </el-table-column>
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
            </el-table>
            <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 cyclePagination.page；绑定 cyclePagination.pageSize；处理 size-change 事件；处理 chan… --><AppPagination
              v-model:page="cyclePagination.page"
              v-model:page-size="cyclePagination.pageSize"
              :page-sizes="[20, 50, 100]"
              :total="cyclePagination.total"
              @size-change="cyclePagination.page = 1"
              @change="loadCycles"
            />
          </section>

          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
            <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.waiting', { count: waitingPagination.total }) }}</span>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 waitingCycleFilter 时显示；处理 click 事件 --><el-button v-if="waitingCycleFilter" link type="info" @click="clearWaitingFilter">{{ t('quotaGovernance.actions.clearCycleFilter', { cycle: waitingCycleFilter }) }}</el-button>
            </TableToolbar>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="visibleWaitingRequests" v-loading="loading">
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="request_id" :label="t('quotaGovernance.columns.requestId')" min-width="170" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="sequence_no" :label="t('quotaGovernance.columns.sequenceNo')" width="90" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.accessKey')" min-width="140">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ keyLabel(row.access_key_id) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.state')" width="130">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="waitingStateTagType(row.state)">{{ valueLabel('waitingState', row.state) }}</el-tag></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.deadlineAt')" min-width="180">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.deadline_at" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.releasedAt')" min-width="180">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.released_at" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.failure')" min-width="150">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.failure_message || row.failure_code || '-' }}</template>
              </el-table-column>
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
            </el-table>
            <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 waitingPagination.page；绑定 waitingPagination.pageSize；处理 size-change 事件；处理 … --><AppPagination
              v-model:page="waitingPagination.page"
              v-model:page-size="waitingPagination.pageSize"
              :page-sizes="[20, 50, 100]"
              :total="waitingPagination.total"
              @size-change="waitingPagination.page = 1"
              @change="loadWaitingRequests"
            />
          </section>
        </el-tab-pane>

        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；在 canAuthorizeKeys 时显示 --><el-tab-pane v-if="canAuthorizeKeys" :label="t('quotaGovernance.tabs.keys')" name="keys">
          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
            <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.issuances', { count: issuancePagination.total }) }}</span>
              <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar-actions">
                <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 issuanceFilters.status；处理 change 事件 --><el-select v-model="issuanceFilters.status" clearable :placeholder="t('quotaGovernance.filters.status')" class="issuance-status-filter" @change="applyIssuanceFilters">
                  <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in ACCESS_KEY_ISSUANCE_STATUSES 重复渲染 --><el-option v-for="item in ACCESS_KEY_ISSUANCE_STATUSES" :key="item" :label="valueLabel('issuanceStatus', item)" :value="item" />
                </el-select>
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canAuthorizeKeys 时显示；处理 click 事件 --><el-button v-if="canAuthorizeKeys" type="primary" :icon="Key" @click="openIssuanceDialog">{{ t('quotaGovernance.actions.authorizeKey') }}</el-button>
              </div>
            </TableToolbar>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="issuances" v-loading="loading">
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('quotaGovernance.columns.name')" min-width="150" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.userId')" min-width="130">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ userLabel(row.owner_user_id) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.primaryScope')" width="120">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('keyScope', issuanceScope(row)) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.subject')" min-width="150">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ issuanceSubject(row) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.authorizedQuota')" min-width="140">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ formatQuotaEq(row.allocated_quota_eq) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.status')" width="110">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="issuanceStatusTagType(row.status)">{{ valueLabel('issuanceStatus', row.status) }}</el-tag></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.claimExpiresAt')" min-width="170">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.claim_expires_at" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.operation')" width="180">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <el-button v-if="isOwnIssuance(row) && row.status === 'pending'" link type="primary" :loading="claimingId === row.id" @click="claimIssuance(row)">{{ t('quotaGovernance.actions.claimKey') }}</el-button>
                  <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canAuthorizeKeys && row.status === 'pending' 时显示；处理 click 事件 --><el-button v-if="canAuthorizeKeys && row.status === 'pending'" link type="danger" @click="cancelIssuance(row)">{{ t('quotaGovernance.actions.cancelAuthorization') }}</el-button>
                </template>
              </el-table-column>
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
            </el-table>
            <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 issuancePagination.page；绑定 issuancePagination.pageSize；处理 size-change 事件；处… --><AppPagination
              v-model:page="issuancePagination.page"
              v-model:page-size="issuancePagination.pageSize"
              :page-sizes="[20, 50, 100]"
              :total="issuancePagination.total"
              @size-change="issuancePagination.page = 1"
              @change="loadIssuances"
            />
          </section>

          <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="governance-section">
            <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar><!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ t('quotaGovernance.counts.keys', { count: keyPagination.total }) }}</span></TableToolbar>
            <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table :data="accessKeys" v-loading="loading">
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('quotaGovernance.columns.name')" min-width="150" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="key_prefix" :label="t('quotaGovernance.columns.keyPrefix')" min-width="120" />
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.userId')" min-width="130">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ userLabel(row.owner_user_id) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.primaryScope')" width="120">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ valueLabel('keyScope', row.scope_type) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.subject')" min-width="150">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ keySubject(row) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.client')" min-width="210">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ clientTypesLabel(row.allowed_client_types) }}</template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.createdAt')" min-width="170">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.created_at" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.expiresAt')" min-width="170">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.expires_at" /></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.status')" width="110">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="keyStatusTagType(row.status)">{{ valueLabel('keyStatus', row.status) }}</el-tag></template>
              </el-table-column>
              <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('quotaGovernance.columns.operation')" width="150">
                <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                  <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                  <!-- 排空状态保留手动重试入口，责任结清后才能完成撤销；后端仍拒绝未决退款。 -->
                  <el-button v-if="canRevokeKey(row)" link type="danger" @click="revokeKey(row)">{{ row.status === 'revoking' ? t('quotaGovernance.actions.retryRevoke') : t('quotaGovernance.actions.revoke') }}</el-button>
                  <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 isOwnKey(row) && ['active', 'disabled'].include… 时显示；处理 click 事件 --><el-button v-if="isOwnKey(row) && ['active', 'disabled'].includes(row.status)" link type="primary" :loading="rotatingId === row.id" @click="rotateOwnKey(row)">{{ t('quotaGovernance.actions.rotate') }}</el-button>
                </template>
              </el-table-column>
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
            </el-table>
            <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 keyPagination.page；绑定 keyPagination.pageSize；处理 size-change 事件；处理 change 事件 --><AppPagination
              v-model:page="keyPagination.page"
              v-model:page-size="keyPagination.pageSize"
              :page-sizes="[20, 50, 100]"
              :total="keyPagination.total"
              @size-change="keyPagination.page = 1"
              @change="loadAccessKeys"
            />
          </section>
        </el-tab-pane>
      </el-tabs>
    </template>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 allocateDialog --><el-dialog v-model="allocateDialog" :title="t('quotaGovernance.dialogs.allocate')" width="620px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.sourceAccount')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 allocateForm.sourceId；处理 change 事件 --><span v-if="isDepartmentHead">{{ accountLabel(allocateForm.sourceId) }}</span>
          <LazyRemoteSelect v-else :key="`allocate-source-${enterpriseId || 'all'}`" v-model="allocateForm.sourceId" :load-options="activeQuotaAccountLookup" @change="loadAllocateSourceBalance" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.targetAccount')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 allocateForm.targetId --><span v-if="isDepartmentHead">{{ accountLabel(allocateForm.targetId) }}</span>
          <LazyRemoteSelect v-else :key="`allocate-target-${enterpriseId || 'all'}`" v-model="allocateForm.targetId" :load-options="activeQuotaAccountLookup" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 allocateSourceBalance 时显示 --><el-form-item v-if="allocateSourceBalance" :label="t('quotaGovernance.fields.sourceAvailable')" class="span-2">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ formatQuotaEq(allocateSourceBalance.available_quota_eq) }}</span>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 allocateForm.amount --><el-input v-model="allocateForm.amount" :placeholder="t('quotaGovernance.placeholders.decimal')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.reason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 allocateForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="allocateForm.operationReasonCode" scene="quota_allocation" :enterprise-id="enterpriseId" @change="item => setReasonPolicy(allocateForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 allocateForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="allocateForm.notePolicy !== 'forbidden'" :label="t('quotaGovernance.fields.note')" :required="allocateForm.notePolicy === 'required'" class="span-2"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 allocateForm.note --><el-input v-model="allocateForm.note" type="textarea" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="allocateDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="submitAllocate">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 adjustDialog --><el-dialog v-model="adjustDialog" :title="t('quotaGovernance.dialogs.adjust')" width="620px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.adjustDirection')" class="span-2">
          <!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 adjustForm.direction --><el-segmented v-model="adjustForm.direction" :options="adjustDirectionOptions" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.account')" class="span-2">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 adjustForm.accountId --><LazyRemoteSelect :key="`adjust-account-${enterpriseId || 'all'}`" v-model="adjustForm.accountId" :load-options="activeQuotaAccountLookup" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 adjustForm.amount --><el-input v-model="adjustForm.amount" :placeholder="t('quotaGovernance.placeholders.decimal')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.reason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 adjustForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="adjustForm.operationReasonCode" :scene="adjustForm.direction === 'credit' ? 'quota_adjustment_credit' : 'quota_adjustment_debit'" :enterprise-id="enterpriseId" @change="item => setReasonPolicy(adjustForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 adjustForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="adjustForm.notePolicy !== 'forbidden'" :label="t('quotaGovernance.fields.note')" :required="adjustForm.notePolicy === 'required'" class="span-2"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 adjustForm.note --><el-input v-model="adjustForm.note" type="textarea" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="adjustDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="submitAdjust">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 reclaimDialog --><el-dialog v-model="reclaimDialog" :title="t('quotaGovernance.dialogs.reclaim')" width="620px">
      <!-- Retry the saved payload even when the editable form or cached balance has changed. -->
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.sourceAccount')" class="span-2">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 reclaimForm.sourceId；处理 change 事件 --><LazyRemoteSelect :key="`reclaim-source-${enterpriseId || 'all'}`" v-model="reclaimForm.sourceId" :load-options="activeQuotaAccountLookup" @change="loadReclaimSource" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 reclaimSourceAccount 时显示 --><el-form-item v-if="reclaimSourceAccount" :label="t('quotaGovernance.fields.targetAccount')" class="span-2">
          <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ accountLabel(reclaimSourceAccount.parent_quota_account_id) }}</span>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.amountQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 reclaimForm.amount --><el-input v-model="reclaimForm.amount" :placeholder="t('quotaGovernance.placeholders.decimal')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.reason')" required><!-- 用 OperationReasonSelect 组织此区域的内容层级与展示边界；绑定 reclaimForm.operationReasonCode；处理 change 事件 --><OperationReasonSelect v-model="reclaimForm.operationReasonCode" scene="quota_reclaim" :enterprise-id="enterpriseId" @change="item => setReasonPolicy(reclaimForm, item)" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 reclaimForm.notePolicy !== 'forbidden' 时显示 --><el-form-item v-if="reclaimForm.notePolicy !== 'forbidden'" :label="t('quotaGovernance.fields.note')" :required="reclaimForm.notePolicy === 'required'" class="span-2"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 reclaimForm.note --><el-input v-model="reclaimForm.note" type="textarea" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="reclaimDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="submitReclaim">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 policyDialog --><el-dialog v-model="policyDialog" :title="t(policyEditing ? 'quotaGovernance.dialogs.editPolicy' : 'quotaGovernance.dialogs.createPolicy')" width="680px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !policyEditing 时显示 --><el-form-item v-if="!policyEditing" :label="t('quotaGovernance.fields.account')" class="span-2">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 policyForm.quotaAccountId --><LazyRemoteSelect :key="`policy-account-${enterpriseId || 'all'}`" v-model="policyForm.quotaAccountId" :load-options="quotaAccountLookup" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !policyEditing 时显示 --><el-form-item v-if="!policyEditing" :label="t('quotaGovernance.fields.fundingAccount')" class="span-2">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 policyForm.fundingQuotaAccountId --><LazyRemoteSelect :key="`policy-funding-${enterpriseId || 'all'}`" v-model="policyForm.fundingQuotaAccountId" :load-options="quotaAccountLookup" :placeholder="t('quotaGovernance.placeholders.fundingAccount')" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !policyEditing 时显示 --><el-form-item v-if="!policyEditing" :label="t('quotaGovernance.fields.allocationQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 policyForm.allocationQuotaEq --><el-input v-model="policyForm.allocationQuotaEq" :placeholder="t('quotaGovernance.placeholders.decimal')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.period')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 policyForm.periodType --><el-select v-model="policyForm.periodType" :disabled="Boolean(policyEditing)">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in CYCLE_PERIOD_TYPES 重复渲染 --><el-option v-for="item in CYCLE_PERIOD_TYPES" :key="item" :label="valueLabel('policyPeriod', item)" :value="item" />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.timezone')">
          <!-- 用 BusinessTimezone 组织此区域的内容层级与展示边界 --><BusinessTimezone :enterprise-id="enterpriseId" :timezone="policyEditing?.timezone" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 policyForm.periodType === 'weekly' 时显示 --><el-form-item v-if="policyForm.periodType === 'weekly'" :label="t('quotaGovernance.fields.anchorWeekday')">
          <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 policyForm.anchorWeekday --><el-select v-model="policyForm.anchorWeekday">
            <!-- 向所属选择控件声明一个可选值及其展示内容；按 (day, index) in weekdayOptions 重复渲染 --><el-option v-for="(day, index) in weekdayOptions" :key="index" :label="day" :value="index" />
          </el-select>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 ['monthly', 'quarterly', 'yearly'].includes(pol… 时显示 --><el-form-item v-if="['monthly', 'quarterly', 'yearly'].includes(policyForm.periodType)" :label="t('quotaGovernance.fields.anchorDay')">
          <!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 policyForm.anchorDay --><el-input-number v-model="policyForm.anchorDay" :min="1" :max="31" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 policyForm.periodType === 'yearly' 时显示 --><el-form-item v-if="policyForm.periodType === 'yearly'" :label="t('quotaGovernance.fields.anchorMonth')">
          <!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 policyForm.anchorMonth --><el-input-number v-model="policyForm.anchorMonth" :min="1" :max="12" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.anchorHour')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 policyForm.anchorHour --><el-input-number v-model="policyForm.anchorHour" :min="0" :max="23" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.anchorMinute')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 policyForm.anchorMinute --><el-input-number v-model="policyForm.anchorMinute" :min="0" :max="59" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 policyForm.periodType === 'custom' 时显示 --><el-form-item v-if="policyForm.periodType === 'custom'" :label="t('quotaGovernance.fields.customRrule')" class="span-2">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 policyForm.customRrule --><el-input v-model="policyForm.customRrule" placeholder="FREQ=DAILY;INTERVAL=1" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.queueEnabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 policyForm.queueEnabled --><el-switch v-model="policyForm.queueEnabled" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.enabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 policyForm.enabled --><el-switch v-model="policyForm.enabled" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 !policyEditing 时显示 --><el-form-item v-if="!policyEditing" :label="t('quotaGovernance.fields.nextCycleAt')">
          <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 policyForm.nextCycleAt --><el-date-picker v-model="policyForm.nextCycleAt" type="datetime" />
        </el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="policyDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting" @click="submitPolicy">{{ t('common.confirm') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 issuanceDialog --><el-dialog v-model="issuanceDialog" :title="t('quotaGovernance.dialogs.authorizeKey')" width="680px">
      <QuotaMutationRecovery @completed="finishQuotaMutation" />
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top" class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 issuanceForm.name --><el-input v-model="issuanceForm.name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.userId')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 issuanceForm.ownerUserId --><LazyRemoteSelect
            :key="issuanceOwnerScopeKey"
            v-model="issuanceForm.ownerUserId"
            :load-options="keyOwnerLookup"
            :disabled="!ownerScopeReady"
            :empty-text="t('quotaGovernance.messages.noEligibleOwners')"
          />
          <!-- 用 el-text 组织此区域的内容层级与展示边界；在 !ownerScopeReady 时显示 --><el-text v-if="!ownerScopeReady" class="owner-scope-hint" type="info" size="small">{{ t('quotaGovernance.messages.ownerScopeRequired') }}</el-text>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.primaryScope')" class="span-2">
          <!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 issuanceForm.scopeType --><el-segmented v-model="issuanceForm.scopeType" :options="keyScopeOptions" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.subjectId')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 issuanceForm.scopeType === 'department' 时显示；绑定 issuanceForm.departmentId --><LazyRemoteSelect v-if="issuanceForm.scopeType === 'department'" :key="`issuance-department-${enterpriseId || 'all'}`" v-model="issuanceForm.departmentId" :load-options="departmentLookup" />
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 issuanceForm.projectId --><LazyRemoteSelect v-else :key="`issuance-project-${enterpriseId || 'all'}`" v-model="issuanceForm.projectId" :load-options="activeProjectLookup" />
          <el-text v-if="issuanceForm.scopeType === 'project'" type="info" size="small">{{ t('quotaGovernance.messages.projectActivation') }}</el-text>
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 issuanceForm.scopeType === 'project' 时显示 --><el-form-item v-if="issuanceForm.scopeType === 'project'" :label="t('quotaGovernance.fields.projectDepartmentAllocation')">
          <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 issuanceForm.projectDepartmentAllocationId --><LazyRemoteSelect :key="`issuance-allocation-${enterpriseId || 'all'}-${issuanceForm.projectId || 'none'}`" v-model="issuanceForm.projectDepartmentAllocationId" :load-options="projectAllocationLookup" :disabled="!issuanceForm.projectId" />
        </el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.allocatedQuotaEq')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 issuanceForm.allocatedQuotaEq --><el-input v-model="issuanceForm.allocatedQuotaEq" :placeholder="t('quotaGovernance.placeholders.decimal')" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.claimExpiresAt')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 issuanceForm.claimExpiresAt --><el-date-picker v-model="issuanceForm.claimExpiresAt" type="datetime" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.expiresAt')"><!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 issuanceForm.expiresAt --><el-date-picker v-model="issuanceForm.expiresAt" type="datetime" clearable /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('quotaGovernance.fields.clientProtocol')" class="span-2">
          <!-- 用 el-checkbox-group 组织此区域的内容层级与展示边界；绑定 issuanceForm.allowedClientTypes --><el-checkbox-group v-model="issuanceForm.allowedClientTypes">
            <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；按 item in CLIENT_PROTOCOLS 重复渲染 --><el-checkbox v-for="item in CLIENT_PROTOCOLS" :key="item" :value="item">{{ valueLabel('clientProtocol', item) }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="issuanceDialog = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="submitting || quotaMutation.busy" @click="submitIssuance">{{ t('quotaGovernance.actions.authorizeKey') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 keyOnceDialog --><el-dialog
      v-model="keyOnceDialog"
      :title="t('quotaGovernance.dialogs.keyOnce')"
      width="650px"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
    >
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert class="key-once-alert" type="warning" :closable="false" show-icon :title="t('quotaGovernance.dialogs.keyOnceWarning')" />
      <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑 --><el-input :model-value="issuedKey" type="textarea" :autosize="{ minRows: 3, maxRows: 5 }" readonly />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button @click="copyIssuedKey">{{ t('quotaGovernance.actions.copyKey') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="closeKeyOnceDialog">{{ t('quotaGovernance.actions.recorded') }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// Rules display the owner calendar or their frozen historical snapshot.
import BusinessTimezone from '../../components/BusinessTimezone.vue'
// 引入当前页面所需依赖，保持模块边界清晰。
import { parseScaled } from '../../api/client'
// 复用 ../../utils/operationReasons.js 的正式接口，避免在本模块复制其实现
import { setReasonPolicy, operationReasonPayload as buildOperationReasonPayload } from '../../utils/operationReasons.js'
/**
 * 额度治理主页：额度账户、授权、调拨与审批联动。
 * 资金写操作走 governance + 幂等键；员工模式只读个人视图。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, reactive, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Key, Plus, Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/governance 的正式接口，避免在本模块复制其实现
import { governance } from '../../api/governance'
// 复用 ../../api/client 的正式接口，避免在本模块复制其实现
import {
  formatDecimal,
  isConflictError,
  isRetryableError,
  normalizeDecimalInput,
  normalizePage,
  pageParams,
  toUtcIsoString
} from '../../api/client'
// 引入当前页面所需依赖，保持模块边界清晰。
import {
  ACCESS_KEY_ISSUANCE_STATUSES,
  CYCLE_PERIOD_TYPES,
  QUOTA_ACCOUNT_SCOPE_TYPES,
  QUOTA_ACCOUNT_STATUSES,
  QUOTA_TRANSACTION_TYPES,
  QUOTA_EQ_UNIT
} from '../../api/types'
// 引入当前页面所需依赖，保持模块边界清晰。
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/governance/OperationReasonSelect.vue 的正式接口，避免在本模块复制其实现
import OperationReasonSelect from '../../components/governance/OperationReasonSelect.vue'
// Money retries share a persisted operation with the recovery controls on both pages.
import QuotaMutationRecovery from '../../components/governance/QuotaMutationRecovery.vue'
// 复用 ../../stores/quotaMutation.js 的正式接口，避免在本模块复制其实现
import { useQuotaMutationStore } from '../../stores/quotaMutation.js'
// 复用 ../../components/common/BooleanStatusTag.vue 的正式接口，避免在本模块复制其实现
import BooleanStatusTag from '../../components/common/BooleanStatusTag.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/FilterActions.vue 的正式接口，避免在本模块复制其实现
import FilterActions from '../../components/common/FilterActions.vue'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, enterpriseLookup } from '../../api/lookups'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../composables/useEnterpriseScope 的正式接口，避免在本模块复制其实现
import { useEnterpriseScope } from '../../composables/useEnterpriseScope'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { translatedValue } from '../../utils/display'
// 复用 ./permissions 的正式接口，避免在本模块复制其实现
import { governanceRolePolicy } from './permissions'

// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()
// A single unresolved operation survives dialog close, navigation and page reload.
const quotaMutation = useQuotaMutationStore()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { enterpriseId, enterpriseQuery: query, scopeBody: withEnterprise, resetEnterprise } = useEnterpriseScope(auth, t)

// 初始化或更新当前状态，供后续渲染和交互使用。
const CLIENT_PROTOCOLS = ['openai_chat', 'openai_responses', 'anthropic_messages']
// 初始化或更新当前状态，供后续渲染和交互使用。
const UNIT = QUOTA_EQ_UNIT

// 依赖当前角色：额度/授权/员工只读等能力开关
const rolePolicy = computed(() => governanceRolePolicy(auth.user?.role))
// 初始化或更新当前状态，供后续渲染和交互使用。
const isEmployee = computed(() => rolePolicy.value.employeeMode)
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageTitle = computed(() => t(isEmployee.value ? 'quotaGovernance.myKeysTitle' : 'quotaGovernance.title'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const pageDescription = computed(() => t(isEmployee.value ? 'quotaGovernance.myKeysDescription' : 'quotaGovernance.description', { unit: UNIT }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const canManageQuota = computed(() => rolePolicy.value.canManageQuota)
const isDepartmentHead = computed(() => auth.user?.role === 'department_admin')
// 初始化或更新当前状态，供后续渲染和交互使用。
const canAuthorizeKeys = computed(() => rolePolicy.value.canAuthorizeKeys)
// admin 未选企业时阻断写操作，避免落到错误租户
const needsEnterpriseSelection = computed(() => !isEmployee.value && auth.isAdmin && !enterpriseId.value)

// 初始化或更新当前状态，供后续渲染和交互使用。
const tab = ref('accounts')
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const loadError = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const submitting = ref(false)

// ------------------------------------------------------------------
// 名称目录：任何主体都展示名称，绝不退化为裸 ID（15.1）
// ------------------------------------------------------------------
const accountDirectory = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentNames = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const projectNames = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const userNames = reactive(new Map())
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyDirectory = reactive(new Map()) // access_key_id -> 完整 Key 行
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocationNames = reactive(new Map())

/** 将额度账户列表登记到本地选项缓存以支持表单回显。 */
function registerAccounts(rows) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of rows || []) {
    // 根据当前状态选择对应的界面或交互分支。
    if (row?.id != null) accountDirectory.set(String(row.id), row)
  }
}

/** 处理 registerKeys 相关的页面状态与交互。 */
function registerKeys(rows) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of rows || []) {
    // 根据当前状态选择对应的界面或交互分支。
    if (row?.id != null) keyDirectory.set(String(row.id), row)
  }
}

/** 处理 accountLabel 相关的页面状态与交互。 */
function accountLabel(id) {
  // 根据当前状态选择对应的界面或交互分支。
  if (id === null || id === undefined || id === '') return '—'
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const account = accountDirectory.get(String(id))
  // 结束当前分支并向调用方传递结果或错误。
  return account ? `${account.name}（${account.code}）` : '—'
}

/** 处理 userLabel 相关的页面状态与交互。 */
function userLabel(id) {
  // 根据当前状态选择对应的界面或交互分支。
  if (id === null || id === undefined) return '—'
  // 结束当前分支并向调用方传递结果或错误。
  return userNames.get(String(id)) || '—'
}

/** 处理 keyLabel 相关的页面状态与交互。 */
function keyLabel(id) {
  // 根据当前状态选择对应的界面或交互分支。
  if (id === null || id === undefined) return '—'
  // 结束当前分支并向调用方传递结果或错误。
  return keyDirectory.get(String(id))?.name || '—'
}

/** 处理 subjectLabel 相关的页面状态与交互。 */
function subjectLabel(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!row) return '—'
  // 根据当前状态选择对应的界面或交互分支。
  switch (row.scope_type) {
    // 根据当前状态选择对应的界面或交互分支。
    case 'enterprise': return t('quotaGovernance.values.enterpriseRoot')
    // 根据当前状态选择对应的界面或交互分支。
    case 'department': return departmentNames.get(String(row.department_id)) || row.name
    // 根据当前状态选择对应的界面或交互分支。
    case 'project': return projectNames.get(String(row.project_id)) || row.name
    // 根据当前状态选择对应的界面或交互分支。
    case 'project_manager': return userNames.get(String(row.user_id)) || row.name
    // 根据当前状态选择对应的界面或交互分支。
    case 'project_department': return allocationNames.get(String(row.project_department_allocation_id)) || row.name
    // 根据当前状态选择对应的界面或交互分支。
    case 'access_key': return keyDirectory.get(String(row.access_key_id))?.name || row.name
    // 为未命中已列举状态的输入提供默认处理边界
    default: return row.name || '—'
  }
}

/** 处理 keySubject 相关的页面状态与交互。 */
function keySubject(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!row) return '—'
  // 主体名称由可见 Key 的授权响应提供，员工不需要读取组织或用户目录。
  if (row.subject_name) return row.subject_name
  // 根据当前状态选择对应的界面或交互分支。
  if (row.scope_type === 'department') return departmentNames.get(String(row.department_id)) || '—'
  // 根据当前状态选择对应的界面或交互分支。
  if (row.scope_type === 'project') return projectNames.get(String(row.project_id)) || '—'
  // 结束当前分支并向调用方传递结果或错误。
  return '—'
}

/** 处理 issuanceKey 相关的页面状态与交互。 */
function issuanceKey(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return row?.scope_type ? row : keyDirectory.get(String(row?.access_key_id)) || null
}

/** 处理 issuanceScope 相关的页面状态与交互。 */
function issuanceScope(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return issuanceKey(row)?.scope_type || ''
}

/** 处理 issuanceSubject 相关的页面状态与交互。 */
function issuanceSubject(row) {
  // 待领取授权同样携带主体名称，即使尚未生成可激活的 Key 也可展示。
  if (row?.subject_name) return row.subject_name
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = issuanceKey(row)
  // 根据当前状态选择对应的界面或交互分支。
  if (key) return keySubject(key)
  // 结束当前分支并向调用方传递结果或错误。
  return '—'
}

/** 处理 clientTypesLabel 相关的页面状态与交互。 */
function clientTypesLabel(types) {
  // 结束当前分支并向调用方传递结果或错误。
  return (types || []).map((value) => valueLabel('clientProtocol', value)).join('、') || '-'
}

// ------------------------------------------------------------------
// Decimal 精确比较（仅用于展示级告警/校验，不参与提交运算）
// ------------------------------------------------------------------


/** 处理 isPositiveDecimal 相关的页面状态与交互。 */
function isPositiveDecimal(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scaled = parseScaled(value)
  // 结束当前分支并向调用方传递结果或错误。
  return scaled !== null && scaled > 0n
}

// ------------------------------------------------------------------
// 账户与余额
// ------------------------------------------------------------------
const accounts = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const balances = reactive(new Map()) // accountId -> { loading, data }
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountFilters = reactive({
  keyword: '',
  departmentId: null,
  projectId: null,
  ownerUserId: null,
  accessKeyId: null,
  scopeType: '',
  status: '',
  cycle: '',
  lowBalance: false
})

/** 处理 balanceOf 相关的页面状态与交互。 */
function balanceOf(id) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const entry = balances.get(String(id))
  // 根据当前状态选择对应的界面或交互分支。
  if (!entry) return undefined
  // 结束当前分支并向调用方传递结果或错误。
  return entry.data
}

/** 处理 isAccountWarning 相关的页面状态与交互。 */
function isAccountWarning(row) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const balance = balanceOf(row.id)
  // 根据当前状态选择对应的界面或交互分支。
  if (!balance) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (balance.overdrawn) return false // overdrawn 单独标记
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const available = parseScaled(balance.available_quota_eq)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const credited = parseScaled(balance.credited_quota_eq)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const ratio = parseScaled(row.warning_threshold_ratio)
  // 根据当前状态选择对应的界面或交互分支。
  if (available === null || credited === null || ratio === null) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (credited <= 0n) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scale = 10n ** 12n
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const threshold = (credited * (scale - ratio)) / scale
  // 结束当前分支并向调用方传递结果或错误。
  return available <= threshold
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const visibleAccounts = computed(() => accounts.value)

/** 处理 loadAccounts 相关的页面状态与交互。 */
async function loadAccounts() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { accounts.value = []; accountPagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.quotaAccounts({
    ...query.value,
    ...(accountFilters.keyword.trim() ? { keyword: accountFilters.keyword.trim() } : {}),
    ...(accountFilters.departmentId ? { department_id: accountFilters.departmentId } : {}),
    ...(accountFilters.projectId ? { project_id: accountFilters.projectId } : {}),
    ...(accountFilters.ownerUserId ? { owner_user_id: accountFilters.ownerUserId } : {}),
    ...(accountFilters.accessKeyId ? { access_key_id: accountFilters.accessKeyId } : {}),
    ...(accountFilters.scopeType ? { scope_type: accountFilters.scopeType } : {}),
    ...(accountFilters.status ? { status: accountFilters.status } : {}),
    ...(accountFilters.cycle ? { has_cycle_policy: accountFilters.cycle === 'with' } : {}),
    ...(accountFilters.lowBalance ? { low_balance: true } : {}),
    ...pageParams(accountPagination)
  }))
  // 同步 accounts.value 的阶段状态，使后续读取反映本次处理结果
  accounts.value = result.items
  // 同步 accountPagination.total 的阶段状态，使后续读取反映本次处理结果
  accountPagination.total = result.total
  // 通过 registerAccounts 完成 QuotaGovernance 此阶段的边界操作
  registerAccounts(result.items)
  // 通过 Promise.all 完成 QuotaGovernance 此阶段的边界操作
  await Promise.all(result.items.map(async (row) => {
    // 通过 balances.set 完成 QuotaGovernance 此阶段的边界操作
    balances.set(String(row.id), { loading: true, data: null })
    // 统一处理异步操作失败和资源收尾。
    try {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const detail = await governance.quotaAccountBalance(row.id, query.value)
      // 通过 registerAccounts 完成 QuotaGovernance 此阶段的边界操作
      registerAccounts([detail.account])
      // 通过 balances.set 完成 QuotaGovernance 此阶段的边界操作
      balances.set(String(row.id), { loading: false, data: detail.balance })
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 通过 balances.set 完成 QuotaGovernance 此阶段的边界操作
      balances.set(String(row.id), { loading: false, data: null })
    }
  }))
}

// ------------------------------------------------------------------
// 流水
// ------------------------------------------------------------------
const transactions = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const transactionPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const transactionFilters = reactive({ accountId: null, type: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const transactionAccountSelection = ref([])

/** 按当前企业、项目和时间筛选加载额度流水。 */
async function loadTransactions() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { transactions.value = []; transactionPagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.quotaTransactions({
    ...query.value,
    ...(transactionFilters.accountId ? { quota_account_id: transactionFilters.accountId } : {}),
    ...(transactionFilters.type ? { transaction_type: transactionFilters.type } : {}),
    ...pageParams(transactionPagination)
  }))
  // 同步 transactions.value 的阶段状态，使后续读取反映本次处理结果
  transactions.value = result.items
  // 同步 transactionPagination.total 的阶段状态，使后续读取反映本次处理结果
  transactionPagination.total = result.total
}

/** 处理 viewAccountTransactions 相关的页面状态与交互。 */
function viewAccountTransactions(row) {
  // 同步 transactionFilters.accountId 的阶段状态，使后续读取反映本次处理结果
  transactionFilters.accountId = row.id
  // 同步 transactionAccountSelection.value 的阶段状态，使后续读取反映本次处理结果
  transactionAccountSelection.value = [{ ...row, value: row.id, label: `${row.name}（${row.code}）` }]
  // 同步 transactionPagination.page 的阶段状态，使后续读取反映本次处理结果
  transactionPagination.page = 1
  // 同步 tab.value 的阶段状态，使后续读取反映本次处理结果
  tab.value = 'transactions'
  // 通过 loadTransactions 完成 QuotaGovernance 此阶段的边界操作
  loadTransactions()
}

/** 处理 actorLabel 相关的页面状态与交互。 */
function actorLabel(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (row.actor_type && row.actor_type !== 'user') return valueLabel('actorType', row.actor_type)
  // 结束当前分支并向调用方传递结果或错误。
  return userLabel(row.operator_user_id)
}

// ------------------------------------------------------------------
// 周期策略 / 周期 / 等待队列
// ------------------------------------------------------------------
const cyclePolicies = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const cycles = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const waitingRequests = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const waitingCycleFilter = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const cyclePagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const waitingPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const cycleFilters = reactive({ accountId: null })
// 初始化或更新当前状态，供后续渲染和交互使用。
const cycleAccountSelection = ref([])

/** 处理 loadPolicies 相关的页面状态与交互。 */
async function loadPolicies() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { cyclePolicies.value = []; policyPagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.quotaCyclePolicies({
    ...query.value,
    ...pageParams(policyPagination)
  }))
  // 同步 cyclePolicies.value 的阶段状态，使后续读取反映本次处理结果
  cyclePolicies.value = result.items
  // 同步 policyPagination.total 的阶段状态，使后续读取反映本次处理结果
  policyPagination.total = result.total
}

/** 处理 loadCycles 相关的页面状态与交互。 */
async function loadCycles() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { cycles.value = []; cyclePagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.quotaCycles({
    ...query.value,
    ...(cycleFilters.accountId ? { quota_account_id: cycleFilters.accountId } : {}),
    ...pageParams(cyclePagination)
  }))
  // 同步 cycles.value 的阶段状态，使后续读取反映本次处理结果
  cycles.value = result.items
  // 同步 cyclePagination.total 的阶段状态，使后续读取反映本次处理结果
  cyclePagination.total = result.total
}

/** 处理 loadWaitingRequests 相关的页面状态与交互。 */
async function loadWaitingRequests() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { waitingRequests.value = []; waitingPagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.quotaCycleWaitingRequests({
    ...query.value,
    ...(waitingCycleFilter.value ? { quota_cycle_id: waitingCycleFilter.value } : {}),
    ...pageParams(waitingPagination)
  }))
  // 同步 waitingRequests.value 的阶段状态，使后续读取反映本次处理结果
  waitingRequests.value = result.items
  // 同步 waitingPagination.total 的阶段状态，使后续读取反映本次处理结果
  waitingPagination.total = result.total
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const visibleWaitingRequests = computed(() => waitingRequests.value)

/** 处理 viewWaitingRequests 相关的页面状态与交互。 */
function viewWaitingRequests(row) {
  // 同步 waitingCycleFilter.value 的阶段状态，使后续读取反映本次处理结果
  waitingCycleFilter.value = row.id
  // 同步 waitingPagination.page 的阶段状态，使后续读取反映本次处理结果
  waitingPagination.page = 1
  // 通过 loadWaitingRequests 完成 QuotaGovernance 此阶段的边界操作
  loadWaitingRequests()
}

/** 处理 clearWaitingFilter 相关的页面状态与交互。 */
function clearWaitingFilter() {
  // 同步 waitingCycleFilter.value 的阶段状态，使后续读取反映本次处理结果
  waitingCycleFilter.value = null
  // 同步 waitingPagination.page 的阶段状态，使后续读取反映本次处理结果
  waitingPagination.page = 1
  // 通过 loadWaitingRequests 完成 QuotaGovernance 此阶段的边界操作
  loadWaitingRequests()
}

/** 处理 closeCycle 相关的页面状态与交互。 */
async function closeCycle(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(
      t('quotaGovernance.messages.closeCycleConfirm', { cycle: row.cycle_key }),
      t('common.hint'),
      { type: 'warning' }
    )
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 通过 governance.closeQuotaCycle 完成 QuotaGovernance 此阶段的边界操作
  await governance.closeQuotaCycle(row.id, null, undefined, query.value)
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('quotaGovernance.messages.cycleClosed'))
  // 通过 Promise.all 完成 QuotaGovernance 此阶段的边界操作
  await Promise.all([loadCycles(), loadWaitingRequests()])
}

// ------------------------------------------------------------------
// Key 授权与生命周期
// ------------------------------------------------------------------
const issuances = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const accessKeys = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const issuancePagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyPagination = reactive({ page: 1, pageSize: 20, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const issuanceFilters = reactive({ status: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const claimingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const rotatingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyOnceDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const issuedKey = ref('')

/** 处理 loadIssuances 相关的页面状态与交互。 */
async function loadIssuances() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { issuances.value = []; issuancePagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.accessKeyIssuances({
    ...query.value,
    ...(issuanceFilters.status ? { status: issuanceFilters.status } : {}),
    ...pageParams(issuancePagination)
  }))
  // 同步 issuances.value 的阶段状态，使后续读取反映本次处理结果
  issuances.value = result.items
  // 同步 issuancePagination.total 的阶段状态，使后续读取反映本次处理结果
  issuancePagination.total = result.total
}

/** 处理 loadAccessKeys 相关的页面状态与交互。 */
async function loadAccessKeys() {
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) { accessKeys.value = []; keyPagination.total = 0; return }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.accessKeys({ ...query.value, ...pageParams(keyPagination) }))
  // 同步 accessKeys.value 的阶段状态，使后续读取反映本次处理结果
  accessKeys.value = result.items
  // 同步 keyPagination.total 的阶段状态，使后续读取反映本次处理结果
  keyPagination.total = result.total
  // 通过 registerKeys 完成 QuotaGovernance 此阶段的边界操作
  registerKeys(result.items)
}

/** 处理 isOwnKey 相关的页面状态与交互。 */
function isOwnKey(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return row?.owner_user_id != null && String(row.owner_user_id) === String(auth.user?.id)
}

/** 处理 isOwnIssuance 相关的页面状态与交互。 */
function isOwnIssuance(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return row?.owner_user_id != null && String(row.owner_user_id) === String(auth.user?.id)
}

// ------------------------------------------------------------------
// 员工模式（我的 Key）
// ------------------------------------------------------------------
const pendingIssuances = computed(() => issuances.value)
// 初始化或更新当前状态，供后续渲染和交互使用。
const ownKeys = computed(() => accessKeys.value)
// 初始化或更新当前状态，供后续渲染和交互使用。
const ownKeyAccounts = ref(new Map()) // access_key_id -> balance available

// 定义 keyBalance 的前端行为与交互边界。
function keyBalance(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return ownKeyAccounts.value.get(String(row.id)) ?? null
}

/** 处理 loadEmployeeData 相关的页面状态与交互。 */
async function loadEmployeeData() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
  loadError.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const [issuanceResult, keyResult] = await Promise.all([
      governance.accessKeyIssuances({ status: 'pending', ...pageParams(issuancePagination) }),
      governance.accessKeys(pageParams(keyPagination))
    ])
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const issuancePage = normalizePage(issuanceResult)
    // 同步 issuances.value 的阶段状态，使后续读取反映本次处理结果
    issuances.value = issuancePage.items
    // 同步 issuancePagination.total 的阶段状态，使后续读取反映本次处理结果
    issuancePagination.total = issuancePage.total
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const keyPage = normalizePage(keyResult)
    // 同步 accessKeys.value 的阶段状态，使后续读取反映本次处理结果
    accessKeys.value = keyPage.items
    // 同步 keyPagination.total 的阶段状态，使后续读取反映本次处理结果
    keyPagination.total = keyPage.total
    // 通过 registerKeys 完成 QuotaGovernance 此阶段的边界操作
    registerKeys(keyPage.items)
    // 通过 loadEmployeeKeyBalances 完成 QuotaGovernance 此阶段的边界操作
    await loadEmployeeKeyBalances(keyPage.items)
    // 员工使用 Key/授权响应内的主体名称，不预取无权限的用户和组织目录。
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
    loadError.value = error?.message || t('common.loadFailed')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

// 员工视图按 Key 补余额，避免一次拉全量账户
async function loadEmployeeKeyBalances(keys) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!keys.length) { ownKeyAccounts.value = new Map(); return }
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = normalizePage(await governance.quotaAccounts({ scope_type: 'access_key', page: 1, per_page: 100 }))
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const byKeyId = new Map()
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const account of result.items) {
      // 根据当前状态选择对应的界面或交互分支。
      if (account.access_key_id != null) byKeyId.set(String(account.access_key_id), account)
    }
    // 通过 registerAccounts 完成 QuotaGovernance 此阶段的边界操作
    registerAccounts(result.items)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const entries = await Promise.all(keys.map(async (key) => {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const account = byKeyId.get(String(key.id))
      // 根据当前状态选择对应的界面或交互分支。
      if (!account) return [String(key.id), null]
      // 统一处理异步操作失败和资源收尾。
      try {
        // 初始化或更新当前状态，供后续渲染和交互使用。
        const detail = await governance.quotaAccountBalance(account.id, {})
        // 结束当前分支并向调用方传递结果或错误。
        return [String(key.id), detail.balance?.available_quota_eq ?? null]
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch {
        // 结束当前分支并向调用方传递结果或错误。
        return [String(key.id), null]
      }
    }))
    // 同步 ownKeyAccounts.value 的阶段状态，使后续读取反映本次处理结果
    ownKeyAccounts.value = new Map(entries)
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 同步 ownKeyAccounts.value 的阶段状态，使后续读取反映本次处理结果
    ownKeyAccounts.value = new Map()
  }
}

// ------------------------------------------------------------------
// 目录缓存（名称解析，best-effort；无权限时静默降级）
// ------------------------------------------------------------------
let cachesPrimed = false
// 定义 primeCaches 的前端行为与交互边界。
async function primeCaches() {
  // 兼容其他刷新入口：员工禁止通过名称缓存触发管理目录请求。
  if (isEmployee.value) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const safe = (promise) => promise.catch(() => ({ items: [] }))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const enterpriseParam = auth.isAdmin && enterpriseId.value ? { enterprise_id: Number(enterpriseId.value) } : {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const [departments, projects, users, keys] = await Promise.all([
    safe(governance.departments(enterpriseParam)),
    safe(governance.projects({ ...enterpriseParam, page: 1, per_page: 100 })),
    safe(createLookupLoader('users', () => enterpriseParam)({ page: 1, pageSize: 100 })),
    isEmployee.value ? Promise.resolve({ items: [] }) : safe(governance.accessKeys({ ...enterpriseParam, page: 1, per_page: 100 }))
  ])
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of departments.items || []) departmentNames.set(String(row.id), row.name)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of projects.items || []) projectNames.set(String(row.id), row.name)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const row of users.items || []) userNames.set(String(row.id), row.label || row.username)
  // 通过 registerKeys 完成 QuotaGovernance 此阶段的边界操作
  registerKeys(keys.items)
  // 同步 cachesPrimed 的阶段状态，使后续读取反映本次处理结果
  cachesPrimed = true
}

// ------------------------------------------------------------------
// 远程选择器
// ------------------------------------------------------------------
const quotaAccountLookup = createLookupLoader('quotaAccounts', () => ({
  ...(auth.isAdmin && enterpriseId.value ? { enterprise_id: Number(enterpriseId.value) } : {})
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeQuotaAccountLookup = async (requestParams = {}) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = await quotaAccountLookup({ ...requestParams, status: 'active' })
  // 通过 registerAccounts 完成 QuotaGovernance 此阶段的边界操作
  registerAccounts(result.items)
  // 结束当前分支并向调用方传递结果或错误。
  return result
}
// 初始化或更新当前状态，供后续渲染和交互使用。
const departmentLookup = createLookupLoader('departments', () => ({ enterprise_id: enterpriseId.value || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const employeeLookup = createLookupLoader('users', () => ({ enterprise_id: enterpriseId.value || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeProjectLookup = createLookupLoader('projects', () => ({ enterprise_id: enterpriseId.value || undefined, active_only: true }))
const projectLookup = createLookupLoader('projects', () => ({ enterprise_id: enterpriseId.value || undefined }))
// 初始化或更新当前状态，供后续渲染和交互使用。
const accessKeyLookup = createLookupLoader('accessKeys', () => ({ enterprise_id: enterpriseId.value || undefined }))

// 初始化或更新当前状态，供后续渲染和交互使用。
const OWNER_ROLE_LABELS = {
  employee: 'roles.employee',
  department_admin: 'roles.departmentAdmin'
}

/** 处理 keyOwnerLookup 相关的页面状态与交互。 */
const keyOwnerLookup = async ({ keyword = '', page = 1, pageSize = 20 } = {}) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (!ownerScopeReady.value) return { items: [], total: 0 }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = normalizePage(await governance.accessKeyOwnerCandidates({
    ...query.value,
    scope_type: issuanceForm.scopeType,
    ...(issuanceForm.scopeType === 'department'
      ? { department_id: Number(issuanceForm.departmentId) }
      : {
          project_id: Number(issuanceForm.projectId),
          project_department_allocation_id: Number(issuanceForm.projectDepartmentAllocationId)
        }),
    ...(keyword.trim() ? { keyword: keyword.trim() } : {}),
    page,
    per_page: pageSize
  }))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const items = result.items.map((row) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const roleLabel = t(OWNER_ROLE_LABELS[row.role] || row.role)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const reason = row.unavailable_reason
      ? t(`quotaGovernance.ownerUnavailable.${row.unavailable_reason}`)
      : ''
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const label = `${row.username} · ${roleLabel}${reason ? ` — ${reason}` : ''}`
    // 通过 userNames.set 完成 QuotaGovernance 此阶段的边界操作
    userNames.set(String(row.id), row.username)
    // 结束当前分支并向调用方传递结果或错误。
    return { ...row, value: row.id, label, disabled: !row.eligible }
  })
  // 结束当前分支并向调用方传递结果或错误。
  return { items, total: result.total }
}

/** 处理 projectAllocationLookup 相关的页面状态与交互。 */
const projectAllocationLookup = async ({ keyword = '', page = 1, pageSize = 20 } = {}) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const projectId = Number(issuanceForm.projectId)
  // 根据当前状态选择对应的界面或交互分支。
  if (!projectId) return { items: [], total: 0 }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const [allocationResult, departmentResult] = await Promise.all([
    governance.projectDepartmentAllocations(projectId, {
      ...query.value,
      ...(keyword.trim() ? { keyword: keyword.trim() } : {}),
      status: 'active',
      page,
      per_page: pageSize
    }),
    departmentLookup({ keyword, page: 1, pageSize: 100 })
  ])
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const allocationPage = normalizePage(allocationResult)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const names = new Map((departmentResult.items || []).map((item) => [String(item.id), item.label]))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const items = allocationPage.items.map((row) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const label = names.get(String(row.department_id)) || row.name || t('quotaGovernance.values.allocationFallback', { version: row.allocation_version })
    // 通过 allocationNames.set 完成 QuotaGovernance 此阶段的边界操作
    allocationNames.set(String(row.id), label)
    // 结束当前分支并向调用方传递结果或错误。
    return { ...row, label, value: row.id }
  })
  // 结束当前分支并向调用方传递结果或错误。
  return { items, total: allocationPage.total }
}

// ------------------------------------------------------------------
// 分配 / 调整 / 回收对话框
// ------------------------------------------------------------------
const allocateDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const adjustDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const reclaimDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocateForm = reactive({ sourceId: null, targetId: null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const allocateSourceBalance = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const adjustForm = reactive({ direction: 'credit', accountId: null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const reclaimForm = reactive({ sourceId: null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const reclaimSourceAccount = ref(null)

// 初始化或更新当前状态，供后续渲染和交互使用。
const adjustDirectionOptions = computed(() => [
  { value: 'credit', label: t('quotaGovernance.options.adjustDirection.credit') },
  { value: 'debit', label: t('quotaGovernance.options.adjustDirection.debit') }
])

/** 处理 setReasonPolicy 相关的页面状态与交互。 */


/** 处理 operationReasonPayload 相关的页面状态与交互。 */
function operationReasonPayload(form) {
  // 结束当前分支并向调用方传递结果或错误。
  return buildOperationReasonPayload(form, {
    reasonRequired: t('quotaGovernance.messages.operationReasonRequired'),
    noteRequired: t('quotaGovernance.messages.noteRequired'),
    warn: message => ElMessage.warning(message)
  })
}

/** 处理 openAllocateDialog 相关的页面状态与交互。 */
function openKeyTopUp(row) {
  if (!isDepartmentHead.value || !row.parent_quota_account_id || row.scope_type !== 'access_key') return
  openAllocateDialog()
  allocateForm.sourceId = row.parent_quota_account_id
  allocateForm.targetId = row.id
  loadAllocateSourceBalance(allocateForm.sourceId)
}

function openAllocateDialog() {
  // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
  Object.assign(allocateForm, { sourceId: null, targetId: null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
  // 同步 allocateSourceBalance.value 的阶段状态，使后续读取反映本次处理结果
  allocateSourceBalance.value = null
  // 同步 allocateDialog.value 的阶段状态，使后续读取反映本次处理结果
  allocateDialog.value = true
}

/** 处理 openAdjustDialog 相关的页面状态与交互。 */
function openAdjustDialog(account = null) {
  // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
  Object.assign(adjustForm, { direction: 'credit', accountId: account?.id ?? null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
  // 同步 adjustDialog.value 的阶段状态，使后续读取反映本次处理结果
  adjustDialog.value = true
}

/** 处理 openReclaimDialog 相关的页面状态与交互。 */
function openReclaimDialog(account = null) {
  // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
  Object.assign(reclaimForm, { sourceId: account?.id ?? null, amount: '', operationReasonCode: '', note: '', notePolicy: 'optional' })
  // 同步 reclaimSourceAccount.value 的阶段状态，使后续读取反映本次处理结果
  reclaimSourceAccount.value = account
  // 同步 reclaimDialog.value 的阶段状态，使后续读取反映本次处理结果
  reclaimDialog.value = true
}

/** 处理 loadAllocateSourceBalance 相关的页面状态与交互。 */
async function loadAllocateSourceBalance(id) {
  // 同步 allocateSourceBalance.value 的阶段状态，使后续读取反映本次处理结果
  allocateSourceBalance.value = null
  // 根据当前状态选择对应的界面或交互分支。
  if (!id) return
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const detail = await governance.quotaAccountBalance(id, query.value)
    // 通过 registerAccounts 完成 QuotaGovernance 此阶段的边界操作
    if (String(id) !== String(allocateForm.sourceId)) return
    registerAccounts([detail.account])
    allocateSourceBalance.value = detail.balance
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { allocateSourceBalance.value = null }
}

/** 处理 loadReclaimSource 相关的页面状态与交互。 */
async function loadReclaimSource(id) {
  // 同步 reclaimSourceAccount.value 的阶段状态，使后续读取反映本次处理结果
  reclaimSourceAccount.value = null
  // 根据当前状态选择对应的界面或交互分支。
  if (!id) return
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const detail = await governance.quotaAccountBalance(id, query.value)
    // 通过 registerAccounts 完成 QuotaGovernance 此阶段的边界操作
    registerAccounts([detail.account])
    // 同步 reclaimSourceAccount.value 的阶段状态，使后续读取反映本次处理结果
    reclaimSourceAccount.value = detail.account
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { reclaimSourceAccount.value = null }
}

/** 处理 validatedAmount 相关的页面状态与交互。 */
function validatedAmount(value) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const normalized = normalizeDecimalInput(value, t('quotaGovernance.fields.amountQuotaEq'))
    // 根据当前状态选择对应的界面或交互分支。
    if (!isPositiveDecimal(normalized)) throw new Error(t('quotaGovernance.messages.amountPositive'))
    // 结束当前分支并向调用方传递结果或错误。
    return normalized
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(error.message)
    // 结束当前分支并向调用方传递结果或错误。
    return null
  }
}

/** Complete the money operation before separately refreshing read-only balances and transactions. */
async function finishQuotaMutation({ operation, result }) {
  if (operation.action === 'createAccessKeyIssuance') {
    issuanceDialog.value = false
    ElMessage.success(t(result?.status === 'pending' ? 'quotaGovernance.messages.authorizationCreated' : 'common.quotaMutation.succeeded'))
    try {
      await loadIssuances()
    } catch {
      ElMessage.warning(t('common.quotaMutation.refreshFailed'))
    }
    return
  }
  // Recovery may originate from either page; close only a matching operation's dialog.
  const dialogs = { allocateQuota: allocateDialog, adjustQuota: adjustDialog, reclaimQuota: reclaimDialog }
  // 根据 dialogs、operation、action 区分处理路径，只推进当前适用的逻辑
  if (dialogs[operation.action]) dialogs[operation.action].value = false
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('common.quotaMutation.succeeded'))
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 Promise.all 完成 QuotaGovernance 此阶段的边界操作
    await Promise.all([loadAccounts(), loadTransactions()])
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // A failed GET never reopens the operation or changes its confirmed financial outcome.
    ElMessage.warning(t('common.quotaMutation.refreshFailed'))
  }
}

// 调拨是资金写操作，调用方需带幂等键
async function submitAllocate() {
  // Guard the function as well as the button, including direct/repeated event dispatch.
  if (submitting.value || quotaMutation.busy) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(allocateForm.amount)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(allocateForm)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount || !reason) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!allocateForm.sourceId || !allocateForm.targetId) return ElMessage.warning(t('quotaGovernance.messages.accountsRequired'))
  // 根据当前状态选择对应的界面或交互分支。
  if (String(allocateForm.sourceId) === String(allocateForm.targetId)) return ElMessage.warning(t('quotaGovernance.messages.sameAccount'))
  // 根据当前状态选择对应的界面或交互分支。
  if (allocateSourceBalance.value) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const available = parseScaled(allocateSourceBalance.value.available_quota_eq)
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const requested = parseScaled(amount)
    // 根据当前状态选择对应的界面或交互分支。
    if (available !== null && requested !== null && requested > available) {
      // 结束当前分支并向调用方传递结果或错误。
      return ElMessage.warning(t('quotaGovernance.messages.insufficientSource'))
    }
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    source_quota_account_id: Number(allocateForm.sourceId),
    target_quota_account_id: Number(allocateForm.targetId),
    amount_quota_eq: amount,
    ...reason
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // Persist the original payload/key before transport; only confirmed success closes the form.
    const completed = await quotaMutation.submit({ action: 'allocateQuota', body,
      summary: [accountLabel(body.source_quota_account_id), accountLabel(body.target_quota_account_id || body.quota_account_id)].filter(value => value && value !== '—').join(' → ') })
    // 根据 completed 区分处理路径，只推进当前适用的逻辑
    if (completed) await finishQuotaMutation(completed)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 submitAdjust 相关的页面状态与交互。 */
async function submitAdjust() {
  // Guard the function as well as the button, including direct/repeated event dispatch.
  if (submitting.value || quotaMutation.busy) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(adjustForm.amount)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(adjustForm)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount || !reason) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!adjustForm.accountId) return ElMessage.warning(t('quotaGovernance.messages.accountRequired'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    direction: adjustForm.direction,
    quota_account_id: Number(adjustForm.accountId),
    amount_quota_eq: amount,
    ...reason
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // Persist the original payload/key before transport; only confirmed success closes the form.
    const completed = await quotaMutation.submit({ action: 'adjustQuota', body,
      summary: [accountLabel(body.source_quota_account_id), accountLabel(body.target_quota_account_id || body.quota_account_id)].filter(value => value && value !== '—').join(' → ') })
    // 根据 completed 区分处理路径，只推进当前适用的逻辑
    if (completed) await finishQuotaMutation(completed)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

/** 处理 submitReclaim 相关的页面状态与交互。 */
async function submitReclaim() {
  // Guard the function as well as the button, including direct/repeated event dispatch.
  if (submitting.value || quotaMutation.busy) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(reclaimForm.amount)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const reason = operationReasonPayload(reclaimForm)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount || !reason) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const parentId = reclaimSourceAccount.value?.parent_quota_account_id
  // 根据当前状态选择对应的界面或交互分支。
  if (!reclaimForm.sourceId || !parentId) return ElMessage.warning(t('quotaGovernance.messages.reclaimTargetMissing'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    source_quota_account_id: Number(reclaimForm.sourceId),
    target_quota_account_id: Number(parentId),
    amount_quota_eq: amount,
    ...reason
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // Persist the original payload/key before transport; only confirmed success closes the form.
    const completed = await quotaMutation.submit({ action: 'reclaimQuota', body,
      summary: [accountLabel(body.source_quota_account_id), accountLabel(body.target_quota_account_id || body.quota_account_id)].filter(value => value && value !== '—').join(' → ') })
    // 根据 completed 区分处理路径，只推进当前适用的逻辑
    if (completed) await finishQuotaMutation(completed)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

// ------------------------------------------------------------------
// 周期策略对话框
// ------------------------------------------------------------------
const policyDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyEditing = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyForm = reactive({
  quotaAccountId: null,
  fundingQuotaAccountId: null,
  allocationQuotaEq: '',
  periodType: 'monthly',
  timezone: '',
  anchorDay: 1,
  anchorMonth: 1,
  anchorWeekday: 0,
  anchorHour: 0,
  anchorMinute: 0,
  customRrule: '',
  queueEnabled: true,
  enabled: true,
  nextCycleAt: null
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const weekdayOptions = computed(() => t('quotaGovernance.weekdays').split('|'))

/** 处理 openPolicyDialog 相关的页面状态与交互。 */
function openPolicyDialog(row = null) {
  // 同步 policyEditing.value 的阶段状态，使后续读取反映本次处理结果
  policyEditing.value = row
  // 根据当前状态选择对应的界面或交互分支。
  if (row) {
    // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
    Object.assign(policyForm, {
      quotaAccountId: row.quota_account_id,
      fundingQuotaAccountId: row.funding_quota_account_id,
      allocationQuotaEq: formatDecimal(row.allocation_quota_eq),
      periodType: row.period_type,
      timezone: row.timezone,
      anchorDay: row.anchor_day ?? 1,
      anchorMonth: row.anchor_month ?? 1,
      anchorWeekday: row.anchor_weekday ?? 0,
      anchorHour: row.anchor_hour ?? 0,
      anchorMinute: row.anchor_minute ?? 0,
      customRrule: row.custom_rrule || '',
      queueEnabled: Boolean(row.queue_enabled),
      enabled: Boolean(row.enabled),
      nextCycleAt: null
    })
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
    Object.assign(policyForm, {
      quotaAccountId: null, fundingQuotaAccountId: null, allocationQuotaEq: '', periodType: 'monthly',
      timezone: '', anchorDay: 1, anchorMonth: 1, anchorWeekday: 0, anchorHour: 0,
      anchorMinute: 0, customRrule: '', queueEnabled: true, enabled: true, nextCycleAt: null
    })
  }
  // 同步 policyDialog.value 的阶段状态，使后续读取反映本次处理结果
  policyDialog.value = true
}

/** 处理 submitPolicy 相关的页面状态与交互。 */
async function submitPolicy() {
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (policyEditing.value) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const body = {
        anchor_day: ['monthly', 'quarterly', 'yearly'].includes(policyForm.periodType) ? policyForm.anchorDay : null,
        anchor_month: policyForm.periodType === 'yearly' ? policyForm.anchorMonth : null,
        anchor_weekday: policyForm.periodType === 'weekly' ? policyForm.anchorWeekday : null,
        anchor_hour: policyForm.anchorHour,
        anchor_minute: policyForm.anchorMinute,
        custom_rrule: policyForm.periodType === 'custom' ? policyForm.customRrule || null : null,
        queue_enabled: policyForm.queueEnabled,
        enabled: policyForm.enabled
      }
      // 通过 governance.updateQuotaCyclePolicy 完成 QuotaGovernance 此阶段的边界操作
      await governance.updateQuotaCyclePolicy(policyEditing.value.id, body, query.value)
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('quotaGovernance.messages.policyUpdated'))
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 根据当前状态选择对应的界面或交互分支。
      if (!policyForm.quotaAccountId) { ElMessage.warning(t('quotaGovernance.messages.accountRequired')); return }
      // 初始化或更新当前状态，供后续渲染和交互使用。
      let allocation = '0'
      // 统一处理异步操作失败和资源收尾。
      try {
        // 同步 allocation 的阶段状态，使后续读取反映本次处理结果
        allocation = policyForm.allocationQuotaEq ? normalizeDecimalInput(policyForm.allocationQuotaEq, t('quotaGovernance.fields.allocationQuotaEq')) : '0'
      // 在当前边界接管失败，按下方规则恢复状态或向上层报告
      } catch (error) { ElMessage.warning(error.message); return }
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const body = withEnterprise({
        quota_account_id: Number(policyForm.quotaAccountId),
        funding_quota_account_id: policyForm.fundingQuotaAccountId ? Number(policyForm.fundingQuotaAccountId) : undefined,
        period_type: policyForm.periodType,
        anchor_day: ['monthly', 'quarterly', 'yearly'].includes(policyForm.periodType) ? policyForm.anchorDay : undefined,
        anchor_month: policyForm.periodType === 'yearly' ? policyForm.anchorMonth : undefined,
        anchor_weekday: policyForm.periodType === 'weekly' ? policyForm.anchorWeekday : undefined,
        anchor_hour: policyForm.anchorHour,
        anchor_minute: policyForm.anchorMinute,
        custom_rrule: policyForm.periodType === 'custom' ? policyForm.customRrule || undefined : undefined,
        allocation_quota_eq: allocation,
        queue_enabled: policyForm.queueEnabled,
        enabled: policyForm.enabled,
        next_cycle_at: policyForm.nextCycleAt ? toUtcIsoString(policyForm.nextCycleAt) : undefined
      })
      // 根据当前状态选择对应的界面或交互分支。
      if (!body) return
      // 通过 governance.createQuotaCyclePolicy 完成 QuotaGovernance 此阶段的边界操作
      await governance.createQuotaCyclePolicy(body)
      // 通过 ElMessage.success 展示该操作的反馈信息
      ElMessage.success(t('quotaGovernance.messages.policyCreated'))
    }
    // 同步 policyDialog.value 的阶段状态，使后续读取反映本次处理结果
    policyDialog.value = false
    // 通过 Promise.all 完成 QuotaGovernance 此阶段的边界操作
    await Promise.all([loadPolicies(), loadCycles()])
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { submitting.value = false }
}

// ------------------------------------------------------------------
// Key 授权对话框与生命周期操作
// ------------------------------------------------------------------
const issuanceDialog = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const issuanceForm = reactive({
  name: '',
  ownerUserId: null,
  scopeType: 'department',
  departmentId: null,
  projectId: null,
  projectDepartmentAllocationId: null,
  allocatedQuotaEq: '',
  claimExpiresAt: null,
  expiresAt: null,
  allowedClientTypes: ['openai_chat']
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const keyScopeOptions = computed(() => (isDepartmentHead.value ? ['department', 'project'] : ['department']).map((value) => ({ value, label: valueLabel('keyScope', value) })))
// 初始化或更新当前状态，供后续渲染和交互使用。
const ownerScopeReady = computed(() => issuanceForm.scopeType === 'department'
  ? Boolean(issuanceForm.departmentId)
  : Boolean(issuanceForm.projectId && issuanceForm.projectDepartmentAllocationId))
// 初始化或更新当前状态，供后续渲染和交互使用。
const issuanceOwnerScopeKey = computed(() => [
  'issuance-owner', enterpriseId.value || 'all', issuanceForm.scopeType,
  issuanceForm.departmentId || 'none', issuanceForm.projectId || 'none',
  issuanceForm.projectDepartmentAllocationId || 'none'
].join('-'))

// 发钥范围变化：部门/项目互斥，清空另一侧
watch(() => issuanceForm.scopeType, () => {
  // 同步 issuanceForm.ownerUserId 的阶段状态，使后续读取反映本次处理结果
  issuanceForm.ownerUserId = null
  // 同步 issuanceForm.departmentId 的阶段状态，使后续读取反映本次处理结果
  issuanceForm.departmentId = null
  // 同步 issuanceForm.projectId 的阶段状态，使后续读取反映本次处理结果
  issuanceForm.projectId = null
  // 同步 issuanceForm.projectDepartmentAllocationId 的阶段状态，使后续读取反映本次处理结果
  issuanceForm.projectDepartmentAllocationId = null
})
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => issuanceForm.departmentId, () => { issuanceForm.ownerUserId = null })
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => issuanceForm.projectId, () => {
  // 同步 issuanceForm.ownerUserId 的阶段状态，使后续读取反映本次处理结果
  issuanceForm.ownerUserId = null
  // 同步 issuanceForm.projectDepartmentAllocationId 的阶段状态，使后续读取反映本次处理结果
  issuanceForm.projectDepartmentAllocationId = null
})
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => issuanceForm.projectDepartmentAllocationId, () => { issuanceForm.ownerUserId = null })

/** 处理 openIssuanceDialog 相关的页面状态与交互。 */
function openIssuanceDialog() {
  // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
  Object.assign(issuanceForm, {
    name: '', ownerUserId: null, scopeType: 'department', departmentId: null, projectId: null,
    projectDepartmentAllocationId: null, allocatedQuotaEq: '', claimExpiresAt: null, expiresAt: null,
    allowedClientTypes: ['openai_chat']
  })
  // 同步 issuanceDialog.value 的阶段状态，使后续读取反映本次处理结果
  issuanceDialog.value = true
}

/** 处理 submitIssuance 相关的页面状态与交互。 */
async function submitIssuance() {
  if (submitting.value || quotaMutation.busy) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!issuanceForm.name.trim()) return ElMessage.warning(t('quotaGovernance.messages.nameRequired'))
  // 根据当前状态选择对应的界面或交互分支。
  if (!issuanceForm.ownerUserId) return ElMessage.warning(t('quotaGovernance.messages.ownerRequired'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const amount = validatedAmount(issuanceForm.allocatedQuotaEq)
  // 根据当前状态选择对应的界面或交互分支。
  if (!amount) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!issuanceForm.allowedClientTypes.length) return ElMessage.warning(t('quotaGovernance.messages.clientTypesRequired'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = withEnterprise({
    name: issuanceForm.name.trim(),
    owner_user_id: Number(issuanceForm.ownerUserId),
    scope_type: issuanceForm.scopeType,
    ...(issuanceForm.scopeType === 'department'
      ? { department_id: issuanceForm.departmentId ? Number(issuanceForm.departmentId) : undefined }
      : {
          project_id: issuanceForm.projectId ? Number(issuanceForm.projectId) : undefined,
          project_department_allocation_id: issuanceForm.projectDepartmentAllocationId ? Number(issuanceForm.projectDepartmentAllocationId) : undefined
        }),
    allocated_quota_eq: amount,
    allowed_client_types: issuanceForm.allowedClientTypes,
    claim_expires_at: issuanceForm.claimExpiresAt ? toUtcIsoString(issuanceForm.claimExpiresAt) : undefined,
    expires_at: issuanceForm.expiresAt ? toUtcIsoString(issuanceForm.expiresAt) : undefined
  })
  // 根据当前状态选择对应的界面或交互分支。
  if (!body) return
  // 根据当前状态选择对应的界面或交互分支。
  if (issuanceForm.scopeType === 'department' && !body.department_id) return ElMessage.warning(t('quotaGovernance.messages.subjectRequired'))
  // 根据当前状态选择对应的界面或交互分支。
  if (issuanceForm.scopeType === 'project' && (!body.project_id || !body.project_department_allocation_id)) return ElMessage.warning(t('quotaGovernance.messages.subjectRequired'))
  // 同步 submitting.value 的阶段状态，使后续读取反映本次处理结果
  submitting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.createAccessKeyIssuance 完成 QuotaGovernance 此阶段的边界操作
    const completed = await quotaMutation.submit({
      action: 'createAccessKeyIssuance', body, summary: `${body.name} · #${body.owner_user_id}`
    })
    if (completed) await finishQuotaMutation(completed)
  } finally { submitting.value = false }
}

/** 处理 claimIssuance 相关的页面状态与交互。 */
async function claimIssuance(row) {
  // 同步 claimingId.value 的阶段状态，使后续读取反映本次处理结果
  claimingId.value = row.id
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await governance.claimAccessKeyIssuance(row.id, undefined, query.value)
    // 同步 issuedKey.value 的阶段状态，使后续读取反映本次处理结果
    issuedKey.value = result.key
    // 同步 keyOnceDialog.value 的阶段状态，使后续读取反映本次处理结果
    keyOnceDialog.value = true
    // 根据当前状态选择对应的界面或交互分支。
    if (isEmployee.value) await loadEmployeeData()
    // 根据当前状态选择对应的界面或交互分支。
    else await Promise.all([loadIssuances(), loadAccessKeys()])
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { claimingId.value = null }
}

/** 处理 cancelIssuance 相关的页面状态与交互。 */
async function cancelIssuance(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('quotaGovernance.messages.cancelAuthorizationConfirm', { name: row.name }), t('common.hint'), { type: 'warning' })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 通过 governance.cancelAccessKeyIssuance 完成 QuotaGovernance 此阶段的边界操作
  await governance.cancelAccessKeyIssuance(row.id, query.value)
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('quotaGovernance.messages.authorizationCancelled'))
  // 通过 loadIssuances 完成 QuotaGovernance 此阶段的边界操作
  await loadIssuances()
}

/** 撤销进入排空后仍允许有授权的管理员重试，终态不再提供操作。 */
function canRevokeKey(row) {
  // 仅扩展 revoking 重试，不扩大角色能力或允许终态重复操作。
  return canAuthorizeKeys.value && ['active', 'disabled', 'revoking'].includes(row.status)
}

/** 处理 revokeKey 相关的页面状态与交互。 */
async function revokeKey(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('quotaGovernance.messages.revokeConfirm', { name: row.name }), t('common.hint'), { type: 'warning' })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 governance.revokeAccessKey 完成 QuotaGovernance 此阶段的边界操作
    await governance.revokeAccessKey(row.id, query.value)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('quotaGovernance.messages.revoked'))
    // 通过 loadAccessKeys 完成 QuotaGovernance 此阶段的边界操作
    await loadAccessKeys()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 根据当前状态选择对应的界面或交互分支。
    if (isRetryableError(error)) {
      // 通过 ElMessage.info 展示该操作的反馈信息
      ElMessage.info(t('quotaGovernance.messages.revokeDraining'))
      // 通过 loadAccessKeys 完成 QuotaGovernance 此阶段的边界操作
      await loadAccessKeys()
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (isConflictError(error)) {
      // 通过 ElMessage.warning 展示该操作的反馈信息
      ElMessage.warning(t('quotaGovernance.messages.revokeConflict'))
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 结束当前分支并向调用方传递结果或错误。
      throw error
    }
  }
}

/** 处理 rotateOwnKey 相关的页面状态与交互。 */
async function rotateOwnKey(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('quotaGovernance.messages.rotateConfirm', { name: row.name }), t('common.hint'), { type: 'warning' })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch { return }
  // 同步 rotatingId.value 的阶段状态，使后续读取反映本次处理结果
  rotatingId.value = row.id
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await governance.rotateAccessKey(row.id, null, undefined, query.value)
    // 同步 issuedKey.value 的阶段状态，使后续读取反映本次处理结果
    issuedKey.value = result.key
    // 同步 keyOnceDialog.value 的阶段状态，使后续读取反映本次处理结果
    keyOnceDialog.value = true
    // 在 QuotaGovernance 此阶段完成表达式求值，保留其声明的副作用
    isEmployee.value ? await loadEmployeeData() : await loadAccessKeys()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { rotatingId.value = null }
}

/** 处理 copyIssuedKey 相关的页面状态与交互。 */
async function copyIssuedKey() {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 navigator.clipboard.writeText 完成 QuotaGovernance 此阶段的边界操作
    await navigator.clipboard.writeText(issuedKey.value)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('quotaGovernance.messages.keyCopied'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(t('quotaGovernance.messages.copyKeyFailed'))
  }
}

/** 处理 closeKeyOnceDialog 相关的页面状态与交互。 */
function closeKeyOnceDialog() {
  // 同步 issuedKey.value 的阶段状态，使后续读取反映本次处理结果
  issuedKey.value = ''
  // 同步 keyOnceDialog.value 的阶段状态，使后续读取反映本次处理结果
  keyOnceDialog.value = false
}

// ------------------------------------------------------------------
// 标签与枚举显示
// ------------------------------------------------------------------
const valueLabel = (group, value) => translatedValue(t, `quotaGovernance.options.${group}`, value)

// 定义 formatQuotaEq 的前端行为与交互边界。
function formatQuotaEq(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const text = formatDecimal(value)
  // 结束当前分支并向调用方传递结果或错误。
  return text ? `${text}` : '-'
}

/** 将额度账户状态映射为 Element Plus 标签类型。 */
function accountStatusTagType(status) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({ active: 'success', disabled: 'warning', closed: 'info' })[status] || 'info'
}

/** 处理 txnTypeTagType 相关的页面状态与交互。 */
function txnTypeTagType(type) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({
    period_credit: 'success', manual_credit: 'success', allocation: 'primary',
    usage_settlement: 'warning', late_usage_settlement: 'warning', reclaim: 'info',
    expiry: 'info', adjustment: 'info', reversal: 'danger'
  })[type] || 'info'
}

/** 处理 cycleStatusTagType 相关的页面状态与交互。 */
function cycleStatusTagType(status) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({
    scheduled: 'info', funding_blocked: 'warning', opening: 'warning', active: 'success',
    closing: 'warning', closed: 'info', closed_with_pending_liability: 'warning', failed: 'danger'
  })[status] || 'info'
}

/** 处理 waitingStateTagType 相关的页面状态与交互。 */
function waitingStateTagType(state) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({ waiting: 'warning', released: 'success', retry_required: 'danger', timed_out: 'info', cancelled: 'info', failed: 'danger' })[state] || 'info'
}

/** 处理 keyStatusTagType 相关的页面状态与交互。 */
function keyStatusTagType(status) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({ pending_claim: 'warning', active: 'success', disabled: 'info', revoking: 'warning', revoked: 'danger', expired: 'warning' })[status] || 'info'
}

/** 处理 issuanceStatusTagType 相关的页面状态与交互。 */
function issuanceStatusTagType(status) {
  // 结束当前分支并向调用方传递结果或错误。
  return ({ pending: 'warning', claimed: 'success', cancelled: 'info', expired: 'danger' })[status] || 'info'
}

// ------------------------------------------------------------------
// 过滤器与加载编排
// ------------------------------------------------------------------
function applyAccountFilters() {
  // 同步 accountPagination.page 的阶段状态，使后续读取反映本次处理结果
  accountPagination.page = 1
  // 通过 loadAccounts 完成 QuotaGovernance 此阶段的边界操作
  loadAccounts()
}

/** 重置额度账户查询条件并重新加载第一页数据。 */
function resetAccountFilters() {
  // 通过 resetEnterprise 完成 QuotaGovernance 此阶段的边界操作
  resetEnterprise()
  // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
  Object.assign(accountFilters, {
    keyword: '', departmentId: null, projectId: null, ownerUserId: null, accessKeyId: null,
    scopeType: '', status: '', cycle: '', lowBalance: false
  })
  // 同步 accountPagination.page 的阶段状态，使后续读取反映本次处理结果
  accountPagination.page = 1
  // 通过 loadCurrentTab 完成 QuotaGovernance 此阶段的边界操作
  loadCurrentTab()
}

/** 处理 applyTransactionFilters 相关的页面状态与交互。 */
function applyTransactionFilters() {
  // 同步 transactionPagination.page 的阶段状态，使后续读取反映本次处理结果
  transactionPagination.page = 1
  // 通过 loadTransactions 完成 QuotaGovernance 此阶段的边界操作
  loadTransactions()
}

/** 处理 applyIssuanceFilters 相关的页面状态与交互。 */
function applyIssuanceFilters() {
  // 同步 issuancePagination.page 的阶段状态，使后续读取反映本次处理结果
  issuancePagination.page = 1
  // 通过 loadIssuances 完成 QuotaGovernance 此阶段的边界操作
  loadIssuances()
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const tabLoaders = {
  accounts: loadAccounts,
  transactions: loadTransactions,
  cycles: async () => { await Promise.all([loadPolicies(), loadCycles(), loadWaitingRequests()]) },
  keys: async () => { await Promise.all([loadIssuances(), loadAccessKeys()]) }
}

/** 处理 loadCurrentTab 相关的页面状态与交互。 */
async function loadCurrentTab() {
  // 根据当前状态选择对应的界面或交互分支。
  if (isEmployee.value) return loadEmployeeData()
  // 根据当前状态选择对应的界面或交互分支。
  if (needsEnterpriseSelection.value) {
    // 同步 accounts.value 的阶段状态，使后续读取反映本次处理结果
    accounts.value = []; transactions.value = []; cycles.value = []; cyclePolicies.value = []
    // 同步 waitingRequests.value 的阶段状态，使后续读取反映本次处理结果
    waitingRequests.value = []; issuances.value = []; accessKeys.value = []
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
  loadError.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (!cachesPrimed) await primeCaches()
    // 通过 tabLoaders[tab.value] || loadAccounts 完成 QuotaGovernance 此阶段的边界操作
    await (tabLoaders[tab.value] || loadAccounts)()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 loadError.value 的阶段状态，使后续读取反映本次处理结果
    loadError.value = error?.message || t('common.loadFailed')
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** 处理 handleTabChange 相关的页面状态与交互。 */
function handleTabChange() {
  // 通过 loadCurrentTab 完成 QuotaGovernance 此阶段的边界操作
  loadCurrentTab()
}

/** 处理 handleEnterpriseChange 相关的页面状态与交互。 */
function handleEnterpriseChange() {
  // 同步 cachesPrimed 的阶段状态，使后续读取反映本次处理结果
  cachesPrimed = false
  // 通过 accountDirectory.clear 完成 QuotaGovernance 此阶段的边界操作
  accountDirectory.clear()
  // 通过 departmentNames.clear 完成 QuotaGovernance 此阶段的边界操作
  departmentNames.clear()
  // 通过 projectNames.clear 完成 QuotaGovernance 此阶段的边界操作
  projectNames.clear()
  // 通过 userNames.clear 完成 QuotaGovernance 此阶段的边界操作
  userNames.clear()
  // 通过 keyDirectory.clear 完成 QuotaGovernance 此阶段的边界操作
  keyDirectory.clear()
  // 通过 allocationNames.clear 完成 QuotaGovernance 此阶段的边界操作
  allocationNames.clear()
  // 通过 loadCurrentTab 完成 QuotaGovernance 此阶段的边界操作
  loadCurrentTab()
}

// 切换企业后重载当前 Tab，防止串数据
watch(enterpriseId, () => {
  // 同步 transactionFilters.accountId 的阶段状态，使后续读取反映本次处理结果
  transactionFilters.accountId = null
  // 同步 transactionAccountSelection.value 的阶段状态，使后续读取反映本次处理结果
  transactionAccountSelection.value = []
  // 同步 cycleFilters.accountId 的阶段状态，使后续读取反映本次处理结果
  cycleFilters.accountId = null
  // 同步 cycleAccountSelection.value 的阶段状态，使后续读取反映本次处理结果
  cycleAccountSelection.value = []
  // 通过 Object.assign 完成 QuotaGovernance 此阶段的边界操作
  Object.assign(accountFilters, {
    departmentId: null,
    projectId: null,
    ownerUserId: null,
    accessKeyId: null
  })
})

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(loadCurrentTab)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.unit-note { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; }
/* 将下列呈现约束限定到 .enterprise-input，避免影响其他区域 */
.enterprise-input { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 220px; }
/* 将下列呈现约束限定到 .key-security-note，避免影响其他区域 */
.key-security-note { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; }
/* 将下列呈现约束限定到 .key-once-alert，避免影响其他区域 */
.key-once-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; }
/* 将下列呈现约束限定到 .owner-scope-hint，避免影响其他区域 */
.owner-scope-hint { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 6px; }
/* 将下列呈现约束限定到 .filter-band，避免影响其他区域 */
.filter-band { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(220px, 2fr) repeat(3, minmax(150px, 1fr)) minmax(110px, auto); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .filter-band.is-transactions，避免影响其他区域 */
.filter-band.is-transactions { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(240px, 1fr) minmax(180px, 1fr); }
/* 将下列呈现约束限定到 .low-balance-check，避免影响其他区域 */
.low-balance-check { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ justify-self: start; }
/* 将下列呈现约束限定到 .governance-section，避免影响其他区域 */
.governance-section { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 22px; }
/* 将下列呈现约束限定到 .section-heading，避免影响其他区域 */
.section-heading { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin: 0 0 12px; }
/* 将下列呈现约束限定到 .balance-cell，避免影响其他区域 */
.balance-cell { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 4px 14px; }
/* 将下列呈现约束限定到 .balance-available，避免影响其他区域 */
.balance-available { /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ font-weight: 600; }
/* 将下列呈现约束限定到 .balance-loading，避免影响其他区域 */
.balance-loading { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-secondary); }
/* 将下列呈现约束限定到 .state-tag，避免影响其他区域 */
.state-tag { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 6px; }
/* 将下列呈现约束限定到 .cycle-account-filter，避免影响其他区域 */
.cycle-account-filter { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 260px; }
/* 将下列呈现约束限定到 .issuance-status-filter，避免影响其他区域 */
.issuance-status-filter { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 160px; }
/* 将下列呈现约束限定到 .toolbar-actions，避免影响其他区域 */
.toolbar-actions { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 900px) { /* 将下列呈现约束限定到 .filter-band，避免影响其他区域 */ .filter-band { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr 1fr; } }
</style>

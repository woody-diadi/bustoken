<template>
  <!-- 用 section 组织此区域的内容层级与展示边界 --><section class="local-inference-panel">
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 errorMessage 时显示 --><el-alert
      v-if="errorMessage"
      :title="errorTitle"
      :description="errorMessage"
      type="error"
      show-icon
      :closable="false"
      class="panel-alert"
    />
    <!-- 用 TableToolbar 组织此区域的内容层级与展示边界 --><TableToolbar>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="filters">
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 filters.keyword；处理 keyup 事件 --><el-input
          v-model="filters.keyword"
          clearable
          :placeholder="t('localInference.search')"
          @keyup.enter="loadProviders"
        />
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 filters.status；处理 change 事件 --><el-select v-model="filters.status" clearable :placeholder="t('localInference.status')" @change="loadProviders">
          <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('localInference.active')" value="active" />
          <!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('localInference.disabled')" value="disabled" />
        </el-select>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="loadProviders">{{ t('common.search') }}</el-button>
      </div>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="toolbar-actions">
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure 时显示；处理 click 事件 --><el-button v-if="canConfigure" @click="openPolicyDialog">
          {{ t('localInference.networkPolicies') }}
        </el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure 时显示；处理 click 事件 --><el-button v-if="canConfigure" type="primary" :icon="Plus" @click="openWizard">
          {{ t('localInference.create') }}
        </el-button>
      </div>
    </TableToolbar>

    <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；处理 row-dblclick 事件 --><el-table v-loading="loading" :data="providers" row-key="id" stripe @row-dblclick="openDetail">
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="name" :label="t('localInference.name')" min-width="160" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="provider_type" :label="t('localInference.protocol')" min-width="170">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag effect="plain">{{ protocolLabel(row.provider_type) }}</el-tag></template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.scope')" width="110">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.scope === 'system' ? t('localInference.system') : t('localInference.enterprise') }}</template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="node_count" :label="t('localInference.nodes')" width="90" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="healthy_node_count" :label="t('localInference.healthyNodes')" width="110" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="enabled_model_count" :label="t('localInference.enabledModels')" width="115" />
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.lastProbe')" min-width="170">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用 DateTimeText 组织此区域的内容层级与展示边界 --><DateTimeText :value="row.last_probe_at" /></template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.status')" width="130">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="statusType(row.overall_status)">{{ statusLabel(row.overall_status) }}</el-tag></template>
      </el-table-column>
      <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.actions')" width="310" fixed="right">
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
          <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
          <el-button text type="primary" @click="openDetail(row)">{{ t('localInference.detail') }}</el-button>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure 时显示；处理 click 事件 --><el-button v-if="canConfigure" text @click="syncProvider(row)">{{ t('localInference.sync') }}</el-button>
          <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 canConfigure && canMutate(row) 时显示；处理 change 事件 --><el-switch v-if="canConfigure && canMutate(row)" :model-value="row.status === 'active'" @change="enabled => toggleProvider(row, enabled)" />
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure && canMutate(row) 时显示；处理 click 事件 --><el-button v-if="canConfigure && canMutate(row)" :icon="Edit" circle :aria-label="t('common.edit')" @click="openProviderEdit(row)" />
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure && canMutate(row) 时显示；处理 click 事件 --><el-button v-if="canConfigure && canMutate(row)" :icon="Delete" circle type="danger" plain :aria-label="t('common.delete')" @click="deleteProvider(row)" />
        </template>
      </el-table-column>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <EmptyState compact :description="t('localInference.empty')" />
      </template>
    </el-table>
    <!-- 用 AppPagination 组织此区域的内容层级与展示边界；绑定 pagination.page；绑定 pagination.pageSize；处理 change 事件 --><AppPagination
      v-model:page="pagination.page"
      v-model:page-size="pagination.pageSize"
      :total="pagination.total"
      @change="loadProviders"
    />

    <!-- 用 el-drawer 组织此区域的内容层级与展示边界；绑定 detailVisible --><el-drawer v-model="detailVisible" :title="selectedProvider?.name" size="min(1120px, 98vw)">
      <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 detailTab；处理 tab-change 事件 --><el-tabs v-model="detailTab" @tab-change="handleDetailTab">
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('localInference.nodes')" name="nodes">
          <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 selectedProvider 时显示 --><el-alert
            v-if="selectedProvider"
            type="info"
            :closable="false"
            show-icon
            :title="t('localInference.capacityBoundary')"
            class="panel-alert"
          />
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure && canMutate(selectedProvider) 时显示；处理 click 事件 --><el-button v-if="canConfigure && canMutate(selectedProvider)" type="primary" :icon="Plus" class="panel-alert" @click="openNodeWizard(selectedProvider)">
            {{ t('localInference.addNode') }}
          </el-button>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="detailLoading" :data="accounts" row-key="id" stripe>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="account_label" :label="t('localInference.nodeName')" min-width="150" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="base_url" label="Endpoint" min-width="250" show-overflow-tooltip />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="auth_scheme" :label="t('localInference.auth')" width="100" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="max_concurrency" :label="t('localInference.concurrency')" width="100" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="priority" :label="t('localInference.priority')" width="90" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.health')" width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="statusType(row.last_probe_status)">{{ statusLabel(row.last_probe_status) }}</el-tag></template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.actions')" width="390" fixed="right">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <el-button v-if="canConfigure" text @click="diagnose(row)">{{ t('localInference.diagnose') }}</el-button>
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure 时显示；处理 click 事件 --><el-button v-if="canConfigure" text @click="probe(row)">{{ t('localInference.probe') }}</el-button>
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure 时显示；处理 click 事件 --><el-button v-if="canConfigure" text @click="syncAccount(row)">{{ t('localInference.sync') }}</el-button>
                <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 canConfigure && canMutate(row) 时显示；处理 change 事件 --><el-switch v-if="canConfigure && canMutate(row)" :model-value="row.manual_status === 'enabled'" @change="enabled => toggleAccount(row, enabled)" />
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure && canMutate(row) 时显示；处理 click 事件 --><el-button v-if="canConfigure && canMutate(row)" :icon="Edit" circle :aria-label="t('common.edit')" @click="openAccountEdit(row)" />
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure && canMutate(row) 时显示；处理 click 事件 --><el-button v-if="canConfigure && canMutate(row)" :icon="Delete" circle type="danger" plain :aria-label="t('common.delete')" @click="deleteAccount(row)" />
              </template>
            </el-table-column>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact :description="t('localInference.noNodes')" /></template>
          </el-table>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('localInference.modelMatrix')" name="matrix">
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="matrix-toolbar">
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag type="success">{{ t('localInference.available') }}</el-tag>
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag type="warning">{{ t('localInference.pendingReview') }}</el-tag>
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag type="danger">{{ t('localInference.missing') }}</el-tag>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 canConfigure && testableBindings.length 时显示；处理 click 事件 --><el-button v-if="canConfigure && testableBindings.length" type="primary" plain @click="openTestDialog">
              {{ t('localInference.test') }}
            </el-button>
          </div>
          <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="detailLoading" :data="matrixCells" row-key="binding_id" stripe>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="remote_model_id" :label="t('localInference.remoteModel')" min-width="210" />
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.nodeName')" min-width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ accountName(row.account_id) }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.capabilities')" min-width="180">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
                <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
                <el-tag v-for="(enabled, key) in row.capabilities || {}" v-show="enabled" :key="key" size="small" effect="plain">{{ key }}</el-tag>
              </template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.mapping')" min-width="160">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">{{ row.endpoint_identity || '—' }}</template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column :label="t('localInference.status')" width="150">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag></template>
            </el-table-column>
            <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 canConfigure 时显示 --><el-table-column v-if="canConfigure" :label="t('localInference.actions')" width="120">
              <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }"><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button text @click="openMapping(row)">{{ t('localInference.review') }}</el-button></template>
            </el-table-column>
            <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact :description="t('localInference.noModels')" /></template>
          </el-table>
        </el-tab-pane>
        <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡 --><el-tab-pane :label="t('localInference.diagnostics')" name="diagnostics">
          <!-- 用 el-timeline 组织此区域的内容层级与展示边界；在 diagnosticStages.length 时显示 --><el-timeline v-if="diagnosticStages.length">
            <!-- 用 el-timeline-item 组织此区域的内容层级与展示边界；按 stage in diagnosticStages 重复渲染 --><el-timeline-item v-for="stage in diagnosticStages" :key="stage.stage" :type="stage.status === 'passed' ? 'success' : 'danger'">
              <!-- 用 strong 组织此区域的内容层级与展示边界 --><strong>{{ stage.stage }}</strong>
              <!-- 用 span 组织此区域的内容层级与展示边界 --><span>{{ stage.code }}</span>
            </el-timeline-item>
          </el-timeline>
          <!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState v-else compact :description="t('localInference.noDiagnostics')" />
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 providerEditVisible --><el-dialog v-model="providerEditVisible" :title="t('common.edit')" width="620px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 providerEditForm.name --><el-input v-model="providerEditForm.name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.requestTimeout')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 providerEditForm.request_timeout_ms --><el-input-number v-model="providerEditForm.request_timeout_ms" :min="100" :max="30000" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.probeEnabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 providerEditForm.probe_enabled --><el-switch v-model="providerEditForm.probe_enabled" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('supply.fields.probeRecoveryMinutes')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 providerEditForm.probe_recovery_minutes --><el-input-number v-model="providerEditForm.probe_recovery_minutes" :min="1" :max="1440" /></el-form-item>
      </div></el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="providerEditVisible = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="saveProviderEdit">{{ t('common.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 accountEditVisible --><el-dialog v-model="accountEditVisible" :title="t('common.edit')" width="680px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.nodeName')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountEditForm.account_label --><el-input v-model="accountEditForm.account_label" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item label="Endpoint"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountEditForm.endpoint --><el-input v-model="accountEditForm.endpoint" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.concurrency')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 accountEditForm.max_concurrency --><el-input-number v-model="accountEditForm.max_concurrency" :min="1" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.priority')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 accountEditForm.priority --><el-input-number v-model="accountEditForm.priority" :min="0" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.weight')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 accountEditForm.weight --><el-input v-model="accountEditForm.weight" /></el-form-item>
      </div></el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="accountEditVisible = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="saveAccountEdit">{{ t('common.save') }}</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 wizardVisible --><el-dialog v-model="wizardVisible" :title="t(wizardProvider ? 'localInference.addNode' : 'localInference.create')" width="760px" :close-on-click-modal="false">
      <!-- 用 el-steps 组织此区域的内容层级与展示边界 --><el-steps :active="wizardStep" finish-status="success" align-center>
        <!-- 用 el-step 组织此区域的内容层级与展示边界 --><el-step :title="t('localInference.protocol')" />
        <!-- 用 el-step 组织此区域的内容层级与展示边界 --><el-step :title="t('localInference.node')" />
        <!-- 用 el-step 组织此区域的内容层级与展示边界 --><el-step :title="t('localInference.diagnose')" />
        <!-- 用 el-step 组织此区域的内容层级与展示边界 --><el-step :title="t('localInference.sync')" />
      </el-steps>
      <!-- 集中管理此组输入的校验与提交边界；在 wizardStep === 0 时显示 --><el-form v-if="wizardStep === 0" ref="wizardProviderFormRef" :model="wizard" :rules="wizardProviderRules" label-position="top" class="wizard-form" scroll-to-error>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.protocol')" prop="provider_type">
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 wizard.provider_type --><el-select v-model="wizard.provider_type"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in protocols 重复渲染 --><el-option v-for="item in protocols" :key="item" :label="protocolLabel(item)" :value="item" /></el-select>
          </el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.name')" prop="name"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.name --><el-input v-model="wizard.name" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.code')" prop="code"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.code --><el-input v-model="wizard.code" /></el-form-item>
        </div>
      </el-form>
      <!-- 集中管理此组输入的校验与提交边界；在 wizardStep === 1 时显示 --><el-form v-else-if="wizardStep === 1" ref="wizardAccountFormRef" :model="wizard" :rules="wizardAccountRules" label-position="top" class="wizard-form" scroll-to-error>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" label="Endpoint" prop="endpoint"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.endpoint --><el-input v-model="wizard.endpoint" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.nodeName')" prop="account_label"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.account_label --><el-input v-model="wizard.account_label" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.networkPolicy')" prop="network_policy_id">
            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 wizard.network_policy_id --><el-select v-model="wizard.network_policy_id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in usablePolicies 重复渲染 --><el-option v-for="item in usablePolicies" :key="item.id" :label="item.name" :value="item.id" /></el-select>
          </el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.auth')" prop="auth_scheme"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 wizard.auth_scheme --><el-select v-model="wizard.auth_scheme"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="none" value="none" /><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option label="API Key" value="api_key" /></el-select></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 wizard.auth_scheme === 'api_key' 时显示 --><el-form-item v-if="wizard.auth_scheme === 'api_key'" label="API Key" prop="api_key"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.api_key --><el-input v-model="wizard.api_key" type="password" show-password /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.concurrency')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 wizard.max_concurrency --><el-input-number v-model="wizard.max_concurrency" :min="1" :max="100000" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.priority')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 wizard.priority --><el-input-number v-model="wizard.priority" :min="0" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.weight')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.weight --><el-input v-model="wizard.weight" /></el-form-item>
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；在 wizard.scope === 'system' 时显示 --><el-form-item v-if="wizard.scope === 'system'" class="span-2" :label="t('localInference.zeroCostReason')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 wizard.system_zero_cost_reason --><el-input v-model="wizard.system_zero_cost_reason" type="textarea" /></el-form-item>
        </div>
      </el-form>
      <!-- 用 section 组织此区域的内容层级与展示边界；在 wizardStep === 2 时显示 --><section v-else-if="wizardStep === 2" class="wizard-result">
        <!-- 用 el-result 组织此区域的内容层级与展示边界 --><el-result :icon="wizardBusy ? 'info' : diagnosticResult?.status === 'healthy' ? 'success' : 'error'" :title="wizardBusy ? t('localInference.diagnosticRunning') : diagnosticResult?.safe_message" />
      </section>
      <!-- 用 section 组织此区域的内容层级与展示边界 --><section v-else class="wizard-result">
        <!-- 用 el-result 组织此区域的内容层级与展示边界 --><el-result :icon="syncResult?.status === 'completed' ? 'success' : syncResult?.status === 'failed' ? 'error' : 'info'" :title="syncStatusLabel" :sub-title="syncSummary" />
      </section>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('localInference.poolSetupHint')" type="info" :closable="false" show-icon />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button v-if="wizardStep === 1 && !wizardProvider" @click="wizardStep -= 1">{{ t('common.back') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 wizardStep === 2 && diagnosticResult?.status !=… 时显示；处理 click 事件 --><el-button v-if="wizardStep === 2 && diagnosticResult?.status !== 'healthy'" :loading="wizardBusy" @click="diagnoseCreatedAccount">{{ t('localInference.retryDiagnosis') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 wizardStep === 0 时显示；处理 click 事件 --><el-button v-if="wizardStep === 0" type="primary" @click="goToWizardAccountStep">{{ t('localInference.next') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 wizardStep === 1 时显示；处理 click 事件 --><el-button v-else-if="wizardStep === 1" type="primary" :loading="wizardBusy" @click="createAndDiagnose">{{ t('localInference.createAndDiagnose') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 wizardStep === 2 时显示；处理 click 事件 --><el-button v-else-if="wizardStep === 2" type="primary" :disabled="diagnosticResult?.status !== 'healthy'" :loading="wizardBusy" @click="startWizardSync">{{ t('localInference.syncModels') }}</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button v-else type="primary" :disabled="!syncResult || ['queued', 'running'].includes(syncResult.status)" @click="finishWizard">{{ t('localInference.finish') }}</el-button>
      </template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 policyVisible --><el-dialog v-model="policyVisible" :title="t('localInference.networkPolicies')" width="760px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top"><!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.name')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 policyForm.name --><el-input v-model="policyForm.name" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.scope')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 policyForm.scope --><el-select v-model="policyForm.scope" :disabled="!auth.isAdmin"><!-- 向所属选择控件声明一个可选值及其展示内容 --><el-option :label="t('localInference.enterprise')" value="enterprise" /><!-- 向所属选择控件声明一个可选值及其展示内容；在 auth.isAdmin 时显示 --><el-option v-if="auth.isAdmin" :label="t('localInference.system')" value="system" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" label="CIDR"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 policyForm.cidrs --><el-input v-model="policyForm.cidrs" placeholder="10.0.0.0/8, 192.168.0.0/16" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item class="span-2" :label="t('localInference.hostPatterns')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 policyForm.hosts --><el-input v-model="policyForm.hosts" placeholder="*.internal.example.com, ollama.local" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.ports')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 policyForm.ports --><el-input v-model="policyForm.ports" placeholder="11434, 8000" /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.loopback')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 policyForm.allow_loopback --><el-switch v-model="policyForm.allow_loopback" /></el-form-item>
      </div></el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="policyVisible = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" @click="savePolicy">{{ t('common.save') }}</el-button></template>
    </el-dialog>



    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 mappingVisible --><el-dialog v-model="mappingVisible" :title="t('localInference.review')" width="520px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="t('collections.sourceHelp')" type="info" :closable="false" />
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.enabled')"><!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；绑定 mappingForm.enabled --><el-switch v-model="mappingForm.enabled" /></el-form-item>
      </el-form>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="mappingVisible = false">{{ t('common.cancel') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary"  @click="saveMapping">{{ t('common.save') }}</el-button></template>
    </el-dialog>
    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 testVisible --><el-dialog v-model="testVisible" :title="t('localInference.test')" width="680px">
      <!-- 集中管理此组输入的校验与提交边界 --><el-form label-position="top">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.model')"><!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 testForm.model_binding_id --><el-select v-model="testForm.model_binding_id"><!-- 向所属选择控件声明一个可选值及其展示内容；按 item in testableBindings 重复渲染 --><el-option v-for="item in testableBindings" :key="item.binding_id" :label="`${item.remote_model_id} / ${accountName(item.account_id)}`" :value="item.binding_id" /></el-select></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.prompt')"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 testForm.prompt --><el-input v-model="testForm.prompt" type="textarea" :rows="4" maxlength="2000" show-word-limit /></el-form-item>
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中 --><el-form-item :label="t('localInference.maxOutput')"><!-- 承载数值编辑，使输入遵守此处声明的精度与边界；绑定 testForm.max_output_tokens --><el-input-number v-model="testForm.max_output_tokens" :min="1" :max="128" /></el-form-item>
      </el-form>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 testResult 时显示 --><el-alert v-if="testResult" type="success" :closable="false" :title="`${testResult.latency_ms} ms · ${testResult.completion_tokens} tokens`" :description="testResult.output" />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="testVisible = false">{{ t('common.close') }}</el-button><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="testBusy" @click="runTest">{{ t('localInference.runTest') }}</el-button></template>
    </el-dialog>
  </section>
</template>

<script setup>
// 引入当前页面所需依赖，保持模块边界清晰。
import { createRequiredRules } from '../../utils/formRules.js'
/**
 * 本地推理节点面板：节点注册、探活、模型同步与启停。
 * 嵌入 SupplyManagement；探活失败会反映到节点状态。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { Delete, Edit, Plus } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/supply 的正式接口，避免在本模块复制其实现
import { supply } from '../../api/supply'
// 复用 ../../components/common/AppPagination.vue 的正式接口，避免在本模块复制其实现
import AppPagination from '../../components/common/AppPagination.vue'
// 复用 ../../components/common/DateTimeText.vue 的正式接口，避免在本模块复制其实现
import DateTimeText from '../../components/common/DateTimeText.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/TableToolbar.vue 的正式接口，避免在本模块复制其实现
import TableToolbar from '../../components/common/TableToolbar.vue'
// 复用 ../../composables/useI18n.js 的正式接口，避免在本模块复制其实现
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 vue-router 的正式接口，避免在本模块复制其实现
import { useRouter } from 'vue-router'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({ enterpriseId: { type: Number, default: null }, canConfigure: { type: Boolean, default: false } })
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore(), router = useRouter()
// 初始化或更新当前状态，供后续渲染和交互使用。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const protocols = ['ollama', 'vllm_openai', 'localai_openai', 'openai_compatible_local']
// 初始化或更新当前状态，供后续渲染和交互使用。
const providers = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const policies = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const accounts = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const matrixCells = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorCode = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorContext = ref('localInference.loadFailed')
// 初始化或更新当前状态，供后续渲染和交互使用。
const filters = reactive({ keyword: '', status: '' })
// 初始化或更新当前状态，供后续渲染和交互使用。
const pagination = reactive({ page: 1, pageSize: 50, total: 0 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const detailTab = ref('nodes')
// 初始化或更新当前状态，供后续渲染和交互使用。
const selectedProvider = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const diagnosticStages = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardStep = ref(0)
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardBusy = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const diagnosticResult = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const syncResult = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const createdAccount = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardProvider = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const mappingVisible = ref(false), selectedBinding = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const mappingForm = reactive({ enabled: true })
// 初始化或更新当前状态，供后续渲染和交互使用。
const testVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const testBusy = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const testResult = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerEditVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountEditVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
let syncTimer = null

// 初始化或更新当前状态，供后续渲染和交互使用。
const wizard = reactive(defaultWizard())
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardProviderFormRef = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardAccountFormRef = ref(null)
/** 处理 requiredInputRule 相关的页面状态与交互。 */
const { requiredInputRule, requiredSelectRule } = createRequiredRules(t)
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardProviderRules = computed(() => ({
  provider_type: [requiredSelectRule(t('localInference.protocol'))],
  scope: [requiredSelectRule(t('localInference.scope'))],
  name: [requiredInputRule(t('localInference.name'))],
  code: [requiredInputRule(t('localInference.code'))]
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const wizardAccountRules = computed(() => ({
  endpoint: [requiredInputRule('Endpoint')],
  account_label: [requiredInputRule(t('localInference.nodeName'))],
  network_policy_id: [requiredSelectRule(t('localInference.networkPolicy'))],
  auth_scheme: [requiredSelectRule(t('localInference.auth'))],
  api_key: wizard.auth_scheme === 'api_key' ? [requiredInputRule('API Key')] : []
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const policyForm = reactive({ scope: 'enterprise', name: '', cidrs: '', hosts: '', ports: '11434,8000', allow_loopback: false })
// 初始化或更新当前状态，供后续渲染和交互使用。
const testForm = reactive({ model_binding_id: null, prompt: t('localInference.defaultPrompt'), max_output_tokens: 64 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const providerEditForm = reactive({ id: null, enterprise_id: null, name: '', request_timeout_ms: 10000, probe_enabled: true, probe_recovery_minutes: 10 })
// 初始化或更新当前状态，供后续渲染和交互使用。
const accountEditForm = reactive({ id: null, enterprise_id: null, account_label: '', endpoint: '', max_concurrency: 1, priority: 100, weight: '1' })

// 初始化或更新当前状态，供后续渲染和交互使用。
const errorTitle = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (errorCode.value === 'LOCAL_PERMISSION_DENIED') return t('localInference.permissionDenied')
  // 根据当前状态选择对应的界面或交互分支。
  if (['LOCAL_ENDPOINT_NOT_ALLOWED', 'LOCAL_ENDPOINT_METADATA_BLOCKED', 'LOCAL_ENDPOINT_DNS_CHANGED'].includes(errorCode.value)) return t('localInference.networkRejected')
  // 根据当前状态选择对应的界面或交互分支。
  if (errorCode.value === 'LOCAL_ENDPOINT_TIMEOUT') return t('localInference.inferenceTimeout')
  // 根据当前状态选择对应的界面或交互分支。
  if (errorCode.value === 'LOCAL_ENDPOINT_UNAVAILABLE') return t('localInference.endpointUnavailable')
  // 根据当前状态选择对应的界面或交互分支。
  if (errorCode.value === 'LOCAL_PROTOCOL_MISMATCH') return statusLabel('protocol_mismatch')
  // 结束当前分支并向调用方传递结果或错误。
  return t(errorContext.value)
})
// 向导只列出当前 scope 下已激活策略
const usablePolicies = computed(() => policies.value.filter(item => item.status === 'active' && item.scope === wizard.scope && (wizard.scope === 'system' || item.enterprise_id === (wizardProvider.value?.enterprise_id ?? props.enterpriseId ?? auth.enterpriseId))))
// 初始化或更新当前状态，供后续渲染和交互使用。
const testableBindings = computed(() => matrixCells.value.filter(item => item.enabled && item.status === 'available'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const syncStatusLabel = computed(() => syncResult.value ? statusLabel(syncResult.value.status) : t('localInference.syncQueued'))
// 初始化或更新当前状态，供后续渲染和交互使用。
const syncSummary = computed(() => syncResult.value ? t('localInference.syncSummary', { discovered: syncResult.value.discovered_count || 0, missing: syncResult.value.missing_count || 0, failed: syncResult.value.failed_count || 0 }) : '')

/** 创建本地推理供应商向导的默认表单状态。 */
function defaultWizard() {
  // 结束当前分支并向调用方传递结果或错误。
  return { provider_type: 'ollama', scope: 'enterprise', name: '', code: '', endpoint: 'http://127.0.0.1:11434', account_label: '', network_policy_id: null, auth_scheme: 'none', api_key: '', max_concurrency: 1, priority: 100, weight: '1', system_zero_cost_reason: '' }
}
/** 处理 scopedParams 相关的页面状态与交互。 */
function scopedParams() { return { enterprise_id: props.enterpriseId || undefined } }
/** 处理 scopedBody 相关的页面状态与交互。 */
function scopedBody(body, scope = 'enterprise') { return { ...body, enterprise_id: scope === 'enterprise' ? props.enterpriseId || undefined : undefined, scope } }
/** 处理 protocolLabel 相关的页面状态与交互。 */
function protocolLabel(value) { return ({ ollama: 'Ollama', vllm_openai: 'vLLM OpenAI', localai_openai: 'LocalAI OpenAI', openai_compatible_local: 'OpenAI Compatible Local' })[value] || value }
/** 处理 statusType 相关的页面状态与交互。 */
function statusType(value) { if (['healthy', 'available', 'completed', 'active'].includes(value)) return 'success'; if (['degraded', 'pending_review', 'queued', 'running', 'partial', 'unknown'].includes(value)) return 'warning'; return 'danger' }
/** 处理 statusLabel 相关的页面状态与交互。 */
function statusLabel(value) { return t(`localInference.statuses.${value || 'unknown'}`) }
/** 处理 accountName 相关的页面状态与交互。 */
function accountName(id) { return accounts.value.find(item => item.id === id)?.account_label || `#${id}` }
/** 处理 canMutate 相关的页面状态与交互。 */
function canMutate(row) { return row?.scope !== 'system' || auth.isAdmin }
/** 处理 setError 相关的页面状态与交互。 */
function setError(error, context = 'localInference.loadFailed') { errorContext.value = context; errorCode.value = error?.response?.data?.data?.error_code || ''; errorMessage.value = getErrorMessage(error, t(context)) }

/** 处理 loadProviders 相关的页面状态与交互。 */
async function loadProviders() {
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await supply.localInferenceProviders({ ...scopedParams(), keyword: filters.keyword || undefined, status: filters.status || undefined, page: pagination.page, per_page: pagination.pageSize })
    // 同步 providers.value 的阶段状态，使后续读取反映本次处理结果
    providers.value = result.items || []
    // 同步 pagination.total 的阶段状态，使后续读取反映本次处理结果
    pagination.total = result.total || 0
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { setError(error) } finally { loading.value = false }
}
/** 处理 loadSupporting 相关的页面状态与交互。 */
async function loadSupporting(params = scopedParams()) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const policyResult = await supply.localInferenceNetworkPolicies(params)
  // 同步 policies.value 的阶段状态，使后续读取反映本次处理结果
  policies.value = policyResult.items || []
}
/** 处理 openDetail 相关的页面状态与交互。 */
async function openDetail(row) {
  // 同步 selectedProvider.value 的阶段状态，使后续读取反映本次处理结果
  selectedProvider.value = row
  // 同步 detailVisible.value 的阶段状态，使后续读取反映本次处理结果
  detailVisible.value = true
  // 同步 detailTab.value 的阶段状态，使后续读取反映本次处理结果
  detailTab.value = 'nodes'
  // 同步 diagnosticStages.value 的阶段状态，使后续读取反映本次处理结果
  diagnosticStages.value = []
  // 通过 loadAccounts 完成 LocalInferencePanel 此阶段的边界操作
  await loadAccounts()
}
/** 处理 loadAccounts 相关的页面状态与交互。 */
async function loadAccounts() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!selectedProvider.value) return
  // 同步 detailLoading.value 的阶段状态，使后续读取反映本次处理结果
  detailLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try { const result = await supply.localInferenceAccounts(selectedProvider.value.id, scopedParams()); accounts.value = result.items || [] } catch (error) { setError(error) } finally { detailLoading.value = false }
}
/** 处理 loadMatrix 相关的页面状态与交互。 */
async function loadMatrix() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!selectedProvider.value) return
  // 同步 detailLoading.value 的阶段状态，使后续读取反映本次处理结果
  detailLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try { const result = await supply.localInferenceModelMatrix(selectedProvider.value.id, scopedParams()); accounts.value = result.accounts || []; matrixCells.value = result.cells || [] } catch (error) { setError(error) } finally { detailLoading.value = false }
}
/** 处理 handleDetailTab 相关的页面状态与交互。 */
function handleDetailTab(name) { if (name === 'matrix') loadMatrix() }
/** 处理 openWizard 相关的页面状态与交互。 */
function openWizard() { initializeWizard() }
/** 在已有服务下继续接入节点，保留供应商的固定归属。 */
function openNodeWizard(provider) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!provider || !props.canConfigure || !canMutate(provider)) return
  // 通过 initializeWizard 完成 LocalInferencePanel 此阶段的边界操作
  initializeWizard(provider)
}
/** 重置接入状态后，按新服务或已有服务的实际企业加载策略。 */
function initializeWizard(provider = null) {
  // 通过 Object.assign 完成 LocalInferencePanel 此阶段的边界操作
  Object.assign(wizard, defaultWizard())
  // 同步 wizardProvider.value 的阶段状态，使后续读取反映本次处理结果
  wizardProvider.value = provider
  // 同步 wizardStep.value 的阶段状态，使后续读取反映本次处理结果
  wizardStep.value = provider ? 1 : 0
  // 同步 diagnosticResult.value 的阶段状态，使后续读取反映本次处理结果
  diagnosticResult.value = null
  // 同步 syncResult.value 的阶段状态，使后续读取反映本次处理结果
  syncResult.value = null
  // 同步 createdAccount.value 的阶段状态，使后续读取反映本次处理结果
  createdAccount.value = null
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 根据当前状态选择对应的界面或交互分支。
  if (provider) Object.assign(wizard, { provider_type: provider.provider_type, scope: provider.scope, name: provider.name, code: provider.code })
  // 同步 wizardVisible.value 的阶段状态，使后续读取反映本次处理结果
  wizardVisible.value = true
  // 通过 loadSupporting(provider ? { enterprise_id: provider.enterprise_id || … 完成 LocalInferencePanel 此阶段的边界操作
  loadSupporting(provider ? { enterprise_id: provider.enterprise_id || undefined } : scopedParams()).catch(setError)
}
/** 后续诊断和同步跟随已创建节点的企业，系统节点不附带企业参数。 */
function wizardParams() { return { enterprise_id: createdAccount.value?.enterprise_id || undefined } }
/** 处理 goToWizardAccountStep 相关的页面状态与交互。 */
async function goToWizardAccountStep() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!wizardProviderFormRef.value || !(await wizardProviderFormRef.value.validate().catch(() => false))) return
  // 同步 wizardStep.value 的阶段状态，使后续读取反映本次处理结果
  wizardStep.value = 1
}
/** 处理 createAndDiagnose 相关的页面状态与交互。 */
async function createAndDiagnose() {
  // 根据当前状态选择对应的界面或交互分支。
  if (wizardBusy.value) return
  // 同步 wizardBusy.value 的阶段状态，使后续读取反映本次处理结果
  wizardBusy.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (!wizardAccountFormRef.value || !(await wizardAccountFormRef.value.validate().catch(() => false))) return
    // 根据当前状态选择对应的界面或交互分支。
    if (!wizardProvider.value) {
      // 根据当前状态选择对应的界面或交互分支。
      if (wizard.scope === 'enterprise' && auth.isAdmin && !props.enterpriseId) throw new Error(t('localInference.enterpriseRequired'))
      // 同步 wizardProvider.value 的阶段状态，使后续读取反映本次处理结果
      wizardProvider.value = await supply.createLocalInferenceProvider(scopedBody({ code: wizard.code, name: wizard.name, provider_type: wizard.provider_type, adapter_config: {}, request_timeout_ms: 10000, probe_enabled: true, probe_recovery_minutes: 10, status: 'active' }, wizard.scope))
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const provider = wizardProvider.value
    // 同步 createdAccount.value 的阶段状态，使后续读取反映本次处理结果
    createdAccount.value = await supply.createLocalInferenceAccount(provider.id, { enterprise_id: provider.enterprise_id || undefined, account_label: wizard.account_label, endpoint: wizard.endpoint, network_policy_id: wizard.network_policy_id, auth_scheme: wizard.auth_scheme, api_key: wizard.auth_scheme === 'api_key' ? wizard.api_key : undefined, max_concurrency: wizard.max_concurrency, priority: wizard.priority, weight: wizard.weight, manual_status: 'enabled', system_zero_cost_reason: wizard.scope === 'system' ? wizard.system_zero_cost_reason : undefined, system_zero_cost_purpose: wizard.scope === 'system' ? 'local inference' : undefined })
    // 同步 wizardStep.value 的阶段状态，使后续读取反映本次处理结果
    wizardStep.value = 2
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { setError(error, 'localInference.createFailed'); ElMessage.error(errorMessage.value) } finally { wizardBusy.value = false }
  // 根据当前状态选择对应的界面或交互分支。
  if (createdAccount.value) await diagnoseCreatedAccount()
}
/** 重试连接只诊断已保存节点，不重复创建服务或节点。 */
async function diagnoseCreatedAccount() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!createdAccount.value || wizardBusy.value) return
  // 同步 wizardBusy.value 的阶段状态，使后续读取反映本次处理结果
  wizardBusy.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const diagnostic = await supply.diagnoseLocalInferenceAccount(createdAccount.value.id, wizardParams())
    // 同步 diagnosticStages.value 的阶段状态，使后续读取反映本次处理结果
    diagnosticStages.value = diagnostic.stages || []
    // 同步 diagnosticResult.value 的阶段状态，使后续读取反映本次处理结果
    diagnosticResult.value = diagnostic.result
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 通过 setError 完成 LocalInferencePanel 此阶段的边界操作
    setError(error, 'localInference.diagnosisFailed')
    // 同步 diagnosticResult.value 的阶段状态，使后续读取反映本次处理结果
    diagnosticResult.value = { status: 'unavailable', safe_message: errorMessage.value }
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(errorMessage.value)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally { wizardBusy.value = false }
}
/** 处理 startWizardSync 相关的页面状态与交互。 */
async function startWizardSync() {
  // 同步 wizardBusy.value 的阶段状态，使后续读取反映本次处理结果
  wizardBusy.value = true
  // 统一处理异步操作失败和资源收尾。
  try { syncResult.value = await supply.syncLocalInferenceAccount(createdAccount.value.id, wizardParams(), crypto.randomUUID()); wizardStep.value = 3; pollSync(syncResult.value.id) } catch (error) { setError(error) } finally { wizardBusy.value = false }
}
// 同步任务轮询：完成后清 interval，避免离开面板后仍打接口
function pollSync(id) { clearInterval(syncTimer); syncTimer = setInterval(async () => { try { syncResult.value = await supply.localInferenceSync(id, wizardParams()); if (!['queued', 'running'].includes(syncResult.value.status)) clearInterval(syncTimer) } catch (error) { clearInterval(syncTimer); setError(error) } }, 1800) }
// 定义 finishWizard 的前端行为与交互边界。
async function finishWizard() { wizardVisible.value = false; await loadProviders(); if (createdAccount.value) { const provider = providers.value.find(item => item.id === createdAccount.value.provider_id); if (provider) await openDetail(provider) } }
// 定义 diagnose 的前端行为与交互边界。
async function diagnose(row) { try { const result = await supply.diagnoseLocalInferenceAccount(row.id, scopedParams()); diagnosticStages.value = result.stages || []; detailTab.value = 'diagnostics'; ElMessage.success(result.result.safe_message); await loadAccounts() } catch (error) { setError(error); ElMessage.error(errorMessage.value) } }
// 定义 probe 的前端行为与交互边界。
async function probe(row) { try { const result = await supply.probeLocalInferenceAccount(row.id, scopedParams()); ElMessage[result.status === 'healthy' ? 'success' : 'warning'](result.safe_message); await loadAccounts() } catch (error) { setError(error) } }
// 定义 syncAccount 的前端行为与交互边界。
async function syncAccount(row) { try { const task = await supply.syncLocalInferenceAccount(row.id, scopedParams(), crypto.randomUUID()); ElMessage.success(t('localInference.syncQueued')); pollDetailSync(task.id) } catch (error) { setError(error) } }
/** 提交本地推理供应商模型同步任务并开始轮询任务详情。 */
async function syncProvider(row) { try { const task = await supply.syncLocalInferenceProvider(row.id, scopedParams(), crypto.randomUUID()); ElMessage.success(t('localInference.syncQueued')); selectedProvider.value = row; pollDetailSync(task.id) } catch (error) { setError(error) } }
/** 更新本地推理供应商启用状态并刷新供应商列表。 */
async function toggleProvider(row, enabled) {
  // 统一处理异步操作失败和资源收尾。
  try { await supply.updateLocalInferenceProvider(row.id, { enterprise_id: row.enterprise_id, status: enabled ? 'active' : 'disabled' }); await loadProviders(); ElMessage.success(t('common.saved')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { setError(error); ElMessage.error(errorMessage.value) }
}
/** 处理 openProviderEdit 相关的页面状态与交互。 */
function openProviderEdit(row) { Object.assign(providerEditForm, { id: row.id, enterprise_id: row.enterprise_id, name: row.name, request_timeout_ms: row.request_timeout_ms, probe_enabled: row.probe_enabled, probe_recovery_minutes: row.probe_recovery_minutes }); providerEditVisible.value = true }
/** 处理 saveProviderEdit 相关的页面状态与交互。 */
async function saveProviderEdit() {
  // 统一处理异步操作失败和资源收尾。
  try { const { id, ...body } = providerEditForm; await supply.updateLocalInferenceProvider(id, body); providerEditVisible.value = false; await loadProviders(); ElMessage.success(t('common.saved')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { setError(error); ElMessage.error(errorMessage.value) }
}
/** 处理 deleteProvider 相关的页面状态与交互。 */
async function deleteProvider(row) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('common.confirmDelete'), t('common.delete'), { type: 'warning' })
  // 统一处理异步操作失败和资源收尾。
  try { await supply.deleteProvider(row.id, { enterprise_id: row.enterprise_id || undefined }); if (selectedProvider.value?.id === row.id) detailVisible.value = false; await loadProviders(); ElMessage.success(t('common.deleted')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { setError(error); ElMessage.error(errorMessage.value) }
}
/** 处理 toggleAccount 相关的页面状态与交互。 */
async function toggleAccount(row, enabled) {
  // 统一处理异步操作失败和资源收尾。
  try { await supply.updateLocalInferenceAccount(row.id, { enterprise_id: row.enterprise_id, manual_status: enabled ? 'enabled' : 'disabled' }); await loadAccounts(); await loadProviders(); ElMessage.success(t('common.saved')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { setError(error); ElMessage.error(errorMessage.value) }
}
/** 处理 openAccountEdit 相关的页面状态与交互。 */
function openAccountEdit(row) { Object.assign(accountEditForm, { id: row.id, enterprise_id: row.enterprise_id, account_label: row.account_label, endpoint: row.base_url, max_concurrency: row.max_concurrency, priority: row.priority, weight: row.weight }); accountEditVisible.value = true }
/** 处理 saveAccountEdit 相关的页面状态与交互。 */
async function saveAccountEdit() {
  // 统一处理异步操作失败和资源收尾。
  try { const { id, ...body } = accountEditForm; await supply.updateLocalInferenceAccount(id, body); accountEditVisible.value = false; await loadAccounts(); await loadProviders(); ElMessage.success(t('common.saved')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { setError(error); ElMessage.error(errorMessage.value) }
}
/** 处理 deleteAccount 相关的页面状态与交互。 */
async function deleteAccount(row) {
  // 通过 ElMessageBox.confirm 展示该操作的反馈信息
  await ElMessageBox.confirm(t('common.confirmDelete'), t('common.delete'), { type: 'warning' })
  // 统一处理异步操作失败和资源收尾。
  try { await supply.deleteProviderAccount(row.id, { enterprise_id: row.enterprise_id || undefined }); await loadAccounts(); await loadProviders(); ElMessage.success(t('common.deleted')) }
  // 统一处理异步操作失败和资源收尾。
  catch (error) { setError(error); ElMessage.error(errorMessage.value) }
}
/** 处理 pollDetailSync 相关的页面状态与交互。 */
function pollDetailSync(id) { clearInterval(syncTimer); syncTimer = setInterval(async () => { const result = await supply.localInferenceSync(id, scopedParams()); if (!['queued', 'running'].includes(result.status)) { clearInterval(syncTimer); ElMessage[result.status === 'completed' ? 'success' : 'warning'](statusLabel(result.status)); await loadMatrix(); await loadProviders() } }, 1800) }
/** 处理 openPolicyDialog 相关的页面状态与交互。 */
function openPolicyDialog() { Object.assign(policyForm, { scope: 'enterprise', name: '', cidrs: '', hosts: '', ports: '11434,8000', allow_loopback: false }); policyVisible.value = true }
/** 处理 savePolicy 相关的页面状态与交互。 */
async function savePolicy() { try { await supply.createLocalInferenceNetworkPolicy(scopedBody({ name: policyForm.name, allowed_cidrs: policyForm.cidrs.split(',').map(value => value.trim()).filter(Boolean), allowed_host_patterns: policyForm.hosts.split(',').map(value => value.trim()).filter(Boolean), allowed_dns_suffixes: [], allowed_ports: policyForm.ports.split(',').map(value => Number(value.trim())).filter(Boolean), allowed_schemes: ['http', 'https'], allow_loopback: policyForm.allow_loopback, status: 'active' }, policyForm.scope)); policyVisible.value = false; await loadSupporting(); ElMessage.success(t('localInference.saved')) } catch (error) { setError(error); ElMessage.error(errorMessage.value) } }
/** Review mappings in the unified account workspace. */
function openMapping(row) {
  // 根据当前状态选择对应的界面或交互分支。
  if (selectedProvider.value.scope === 'system') {
    // 同步 selectedBinding.value 的阶段状态，使后续读取反映本次处理结果
    selectedBinding.value = row
    // 通过 Object.assign 完成 LocalInferencePanel 此阶段的边界操作
    Object.assign(mappingForm, { enabled: row.enabled })
    // 同步 mappingVisible.value 的阶段状态，使后续读取反映本次处理结果
    mappingVisible.value = true
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 执行外部调用或状态同步，并保持失败反馈可见。
  router.push({ path: '/provider-configuration', query: {
    enterprise_id: selectedProvider.value.enterprise_id || props.enterpriseId,
    provider_id: selectedProvider.value.id, account_id: row.account_id,
    model_name: row.provider_model_name || row.remote_model_id
  } })
}
/** Preserve the system-node mapping API while enterprise configuration uses the workspace. */
async function saveMapping() {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 supply.updateLocalInferenceModelBinding 完成 LocalInferencePanel 此阶段的边界操作
    await supply.updateLocalInferenceModelBinding(selectedBinding.value.binding_id, { ...mappingForm })
    // 同步 mappingVisible.value 的阶段状态，使后续读取反映本次处理结果
    mappingVisible.value = false
    // 通过 loadMatrix 完成 LocalInferencePanel 此阶段的边界操作
    await loadMatrix()
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('localInference.saved'))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) { setError(error) }
}
/** 处理 openTestDialog 相关的页面状态与交互。 */
function openTestDialog() { testForm.model_binding_id = testableBindings.value[0]?.binding_id || null; testForm.prompt = t('localInference.defaultPrompt'); testResult.value = null; testVisible.value = true }
/** 处理 runTest 相关的页面状态与交互。 */
async function runTest() { testBusy.value = true; try { const binding = testableBindings.value.find(item => item.binding_id === testForm.model_binding_id); testResult.value = await supply.testLocalInference({ ...scopedParams(), account_id: binding.account_id, model_binding_id: binding.binding_id, prompt: testForm.prompt, max_output_tokens: testForm.max_output_tokens }) } catch (error) { setError(error); ElMessage.error(errorMessage.value) } finally { testBusy.value = false } }

// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.enterpriseId, () => { pagination.page = 1; loadProviders(); loadSupporting().catch(setError) })
// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(() => Promise.all([loadProviders(), loadSupporting()]).catch(setError))
// 注册 onBeforeUnmount 回调，在对应生命周期或依赖变化时执行
onBeforeUnmount(() => clearInterval(syncTimer))
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.local-inference-panel { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 将下列呈现约束限定到 .panel-alert，避免影响其他区域 */
.panel-alert { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 16px; }
/* 将下列呈现约束限定到 .filters, .toolbar-actions, .matrix-toolbar，避免影响其他区域 */
.filters, .toolbar-actions, .matrix-toolbar { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 10px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; }
/* 将下列呈现约束限定到 .filters > *，避免影响其他区域 */
.filters > * { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 190px; }
/* 将下列呈现约束限定到 .toolbar-actions，避免影响其他区域 */
.toolbar-actions { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: auto; }
/* 将下列呈现约束限定到 .matrix-toolbar，避免影响其他区域 */
.matrix-toolbar { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 14px; }
/* 将下列呈现约束限定到 .matrix-toolbar .el-button，避免影响其他区域 */
.matrix-toolbar .el-button { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: auto; }
/* 将下列呈现约束限定到 .wizard-form，避免影响其他区域 */
.wizard-form { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 28px; }
/* 将下列呈现约束限定到 .wizard-result，避免影响其他区域 */
.wizard-result { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-height: 260px; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 固定此区域的 place-items 呈现规则，保持组件样式契约一致 */ place-items: center; }
/* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */
.form-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(2, minmax(0, 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 0 18px; }
/* 将下列呈现约束限定到 .span-2，避免影响其他区域 */
.span-2 { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-column: 1 / -1; }
/* 将下列呈现约束限定到 .el-timeline-item span，避免影响其他区域 */
.el-timeline-item span { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: block; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--app-text-muted); /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 4px; }
/* 把下列样式限定在 @media 声明的作用范围内 */
@media (max-width: 760px) {
  /* 将下列呈现约束限定到 .form-grid，避免影响其他区域 */
  .form-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: 1fr; }
  /* 将下列呈现约束限定到 .span-2，避免影响其他区域 */
  .span-2 { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-column: auto; }
  /* 将下列呈现约束限定到 .matrix-toolbar .el-button，避免影响其他区域 */
  .matrix-toolbar .el-button { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-left: 0; }
}
</style>

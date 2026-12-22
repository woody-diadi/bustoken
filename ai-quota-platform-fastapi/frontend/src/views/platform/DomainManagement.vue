<template>
  <!-- 用 PageContainer 组织此区域的内容层级与展示边界；处理 retry 事件 --><PageContainer layout="domain-management" :title="pageTitle" :error-message="errorMessage" @retry="load">
    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #actions>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button v-if="current?.writable && !current?.panel" type="primary" :disabled="!resourceWriteAllowed" :icon="Plus" @click="openCreate">
          新建
        </el-button>
    </template>

    <!-- 协调各标签页的选择状态，按当前选择组织内容；绑定 activeGroup；处理 tab-change 事件 --><el-tabs v-model="activeGroup" class="group-tabs" @tab-change="selectFirstResource">
      <!-- 将该组内容归入独立标签页，显示时机交给父级选项卡；按 item in availableGroups 重复渲染 --><el-tab-pane v-for="item in availableGroups" :key="item.key" :label="item.label" :name="item.key" />
    </el-tabs>

    <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="resource-bar">
      <!-- 用 el-segmented 组织此区域的内容层级与展示边界；绑定 activeResource；处理 change 事件 --><el-segmented v-model="activeResource" :options="resourceOptions" @change="load" />
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Refresh" circle title="刷新" aria-label="刷新" @click="refreshCurrent" />
    </div>

    <!-- 用 BrandEditor 组织此区域的内容层级与展示边界；在 current?.panel === 'branding' && auth.isAdmin 时显示 --><BrandEditor
      v-if="current?.panel === 'branding' && auth.isAdmin"
      :key="panelRefreshKey"
      scope="platform"
    />

    <!-- 用 StorageSettingsPanel 组织此区域的内容层级与展示边界；在 current?.panel === 'storage' 时显示 --><StorageSettingsPanel
      v-else-if="current?.panel === 'storage'"
      :key="panelRefreshKey"
    />

    <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template v-else>
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 currentSchema?.description 时显示 --><el-alert
        v-if="currentSchema?.description"
        class="resource-help"
        :title="currentSchema.description"
        type="info"
        :closable="false"
        show-icon
      />

      <!-- 配置启用不等于真实环境已验收；沿用现有开关与测试入口。 -->
      <el-alert
        v-if="['sso-configs', 'oa-configs', 'notification-channels', 'export-schedules'].includes(activeResource)"
        class="resource-help" :title="t('notifications.verification.scopeNotice')" type="info" :closable="false"
      />
      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 isDeliveryTestResource 时显示 --><el-alert v-if="isDeliveryTestResource" class="resource-help"
        :title="t('notifications.verification.sendNotice')" type="info" :closable="false"
      />
      <!-- 无授权仍可读日程、查看历史或停用，提示不展示部署人数。 -->
      <LicensingNotice v-if="activeResource === 'export-schedules'" :message="licenseGate.notice('reports.delivery_automation')" :manage="auth.isAdmin" />
      <!-- 用 LicensingNotice 组织此区域的内容层级与展示边界；在 resourceLicenseAction 时显示 --><LicensingNotice v-if="resourceLicenseAction" :message="licenseGate.notice(resourceLicenseAction)" :manage="auth.isAdmin" />
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="loading" :data="rows" border max-height="calc(100vh - 320px)" :class="['resource-table', { 'resource-table--export-schedules': activeResource === 'export-schedules' }]">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；按 column in columns 重复渲染 --><el-table-column
          v-for="column in columns"
          :key="column"
          :prop="column"
          :label="column === 'last_error_code' ? t('licensing.failureReason') : fieldLabel(activeResource, column)"
          :min-width="columnMinWidth(column)"
        >
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="scope">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-tag v-if="typeof scope.row[column] === 'boolean'" :type="scope.row[column] ? 'success' : 'info'" effect="plain">
              {{ scope.row[column] ? '是' : '否' }}
            </el-tag>
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span v-else class="cell-value" :title="displayCell(scope.row, column)">
              {{ displayCell(scope.row, column) }}
            </span>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构；在 current?.writable 时显示 --><el-table-column v-if="current?.writable" label="操作" :width="isDeliveryTestResource ? 230 : 110" fixed="right">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="scope">
            <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
            <el-button
              v-if="isDeliveryTestResource"
              text
              type="primary"
              :loading="testingId === scope.row.id"
              :disabled="activeResource === 'export-schedules' && !licenseGate.allowed(deliveryAction(scope.row.filter_spec))"
              @click="runSavedDeliveryTest(scope.row)"
            >
              测试
            </el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 isDeliveryTestResource 时显示；处理 click 事件 --><el-button v-if="isDeliveryTestResource" text @click="openDeliveryHistory(scope.row)">历史</el-button>
            <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Edit" circle title="编辑" aria-label="编辑" @click="openEdit(scope.row)" />
            <!-- 删除报表计划属于撤销；SSO/OA 配置删除仍遵循既有商业写入策略。 -->
            <el-button :icon="Delete" circle type="danger" title="删除" aria-label="删除" :disabled="Boolean(resourceLicenseAction) && !resourceWriteAllowed" @click="remove(scope.row)" />
          </template>
        </el-table-column>
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
      </el-table>

      <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 dialogVisible --><el-dialog
        v-model="dialogVisible"
        :title="`${editingId ? '编辑' : '新建'}${current?.label || ''}`"
        width="min(900px, 92vw)"
        destroy-on-close
        class="config-dialog"
      >
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="editor-toolbar">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="editor-title">配置方式</div>
          <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="editor-hint">常用设置可直接填写；高级模式适合复制或批量调整完整配置。</div>
        </div>
        <!-- 用 el-radio-group 组织此区域的内容层级与展示边界；绑定 editorMode；处理 change 事件 --><el-radio-group v-model="editorMode" @change="handleEditorModeChange">
          <!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="form">表单配置</el-radio-button>
          <!-- 用 el-radio-button 组织此区域的内容层级与展示边界 --><el-radio-button value="json">高级 JSON</el-radio-button>
        </el-radio-group>
      </div>

      <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别；在 currentSchema?.description 时显示 --><el-alert
        v-if="currentSchema?.description"
        :title="currentSchema.description"
        type="info"
        :closable="false"
        class="dialog-help"
      />

      <!-- 集中管理此组输入的校验与提交边界；在 editorMode === 'form' 时显示；处理 submit 事件 --><el-form v-if="editorMode === 'form'" label-position="top" @submit.prevent>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="form-grid">
          <!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 field in visibleFields 重复渲染 --><el-form-item
            v-for="field in visibleFields"
            :key="field.path"
            :label="field.label"
            :required="isRequired(field)"
            :class="{ 'span-2': field.span === 2 }"
          >
            <!-- 承载此布尔选项的切换，后续副作用由绑定逻辑处理；在 field.type === 'switch' 时显示；处理 update:model-value 事件 --><el-switch
              v-if="field.type === 'switch'"
              :model-value="getValue(field.path)"
              active-text="是"
              inactive-text="否"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；在 field.type === 'select' 时显示；处理 update:model-value 事件 --><el-select
              v-else-if="field.type === 'select'"
              :model-value="getValue(field.path)"
              :placeholder="field.placeholder || `请选择${field.label}`"
              clearable
              @update:model-value="setValue(field.path, $event)"
            >
              <!-- 向所属选择控件声明一个可选值及其展示内容；按 item in field.options 重复渲染 --><el-option v-for="item in field.options" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>

            <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；在 field.type === 'lookup' 时显示；处理 update:model-value 事件 --><LazyRemoteSelect
              v-else-if="field.type === 'lookup'"
              :key="lookupComponentKey(field)"
              :model-value="getValue(field.path)"
              :load-options="lookupLoader(field)"
              :selected-options="selectedLookupOptions(field)"
              :placeholder="field.placeholder || `请选择${field.label}`"
              :disabled="Boolean(editingId && field.disabledOnEdit)"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 数值字段复用元数据的必填、精度和范围，不再自动修剪输入。 -->
            <NumericInput
              v-else-if="field.type === 'number'"
              :model-value="getValue(field.path)"
              :min="field.min"
              :max="field.max"
              :precision="field.precision ?? precisionFromStep(field.step)"
              :required="isRequired(field)"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；在 field.type === 'datetime' 时显示；处理 update:model-value 事件 --><el-date-picker
              v-else-if="field.type === 'datetime'"
              :model-value="getValue(field.path)"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ssZ"
              placeholder="选择日期和时间"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；在 field.type === 'textarea' 时显示；处理 update:model-value 事件 --><el-input
              v-else-if="field.type === 'textarea'"
              :model-value="getValue(field.path)"
              type="textarea"
              :rows="field.rows || 3"
              :placeholder="field.placeholder"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；在 field.type === 'password' 时显示；处理 update:model-value 事件 --><el-input
              v-else-if="field.type === 'password'"
              :model-value="getValue(field.path)"
              type="password"
              show-password
              autocomplete="new-password"
              :placeholder="editingId ? '留空表示不修改' : field.placeholder"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；在 field.type === 'tags' 时显示；处理 update:model-value 事件 --><el-select
              v-else-if="field.type === 'tags'"
              :model-value="getValue(field.path) || []"
              multiple
              filterable
              allow-create
              default-first-option
              :reserve-keyword="false"
              :placeholder="field.placeholder || '输入后按回车添加'"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 用 el-checkbox-group 组织此区域的内容层级与展示边界；在 field.type === 'checkboxes' 时显示；处理 update:model-value 事件 --><el-checkbox-group
              v-else-if="field.type === 'checkboxes'"
              :model-value="getValue(field.path) || []"
              @update:model-value="setValue(field.path, $event)"
            >
              <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；按 item in field.options 重复渲染 --><el-checkbox v-for="item in field.options" :key="item.value" :value="item.value">
                {{ item.label }}
              </el-checkbox>
            </el-checkbox-group>

            <!-- 用 div 组织此区域的内容层级与展示边界；在 field.type === 'keyValue' 时显示 --><div v-else-if="field.type === 'keyValue'" class="key-value-editor">
              <!-- 用 div 组织此区域的内容层级与展示边界；按 entry in objectEntries(field.path) 重复渲染 --><div v-for="entry in objectEntries(field.path)" :key="entry.originalKey" class="key-value-row">
                <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；处理 change 事件 --><el-input
                  :model-value="entry.originalKey"
                  placeholder="参数名"
                  @change="renameObjectKey(field.path, entry.originalKey, $event)"
                />
                <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；处理 update:model-value 事件 --><el-input
                  :model-value="formatObjectValue(entry.value)"
                  placeholder="参数值"
                  @update:model-value="setObjectValue(field.path, entry.originalKey, $event)"
                />
                <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Delete" circle plain type="danger" aria-label="删除参数" @click="removeObjectEntry(field.path, entry.originalKey)" />
              </div>
              <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :icon="Plus" plain @click="addObjectEntry(field.path)">添加参数</el-button>
            </div>

            <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；处理 update:model-value 事件 --><el-input
              v-else
              :model-value="getValue(field.path)"
              :placeholder="field.placeholder || `请输入${field.label}`"
              @update:model-value="setValue(field.path, $event)"
            />

            <!-- 用 div 组织此区域的内容层级与展示边界；在 field.help 时显示 --><div v-if="field.help" class="field-help">{{ field.help }}</div>
          </el-form-item>
        </div>

        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 hasAdvancedFields 时显示；处理 click 事件 --><el-button
          v-if="hasAdvancedFields"
          class="more-fields"
          text
          type="primary"
          :icon="showAdvancedFields ? ArrowUp : ArrowDown"
          @click="showAdvancedFields = !showAdvancedFields"
        >
          {{ showAdvancedFields ? '收起更多配置项' : '显示更多配置项' }}
        </el-button>
      </el-form>

      <!-- 用 div 组织此区域的内容层级与展示边界 --><div v-else>
        <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert
          title="高级模式会直接提交完整配置，请确认字段名称和数据类型正确。"
          type="warning"
          :closable="false"
          show-icon
          class="json-warning"
        />
        <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 jsonPayload --><el-input v-model="jsonPayload" type="textarea" :rows="20" spellcheck="false" class="json-editor" />
      </div>

      <!-- 无新凭据时后端复用已保存渠道，明确说明本次不会检查草稿修改。 -->
      <el-alert v-if="activeResource === 'notification-channels' && editingId"
        :title="t('notifications.verification.draftNotice')" type="info" :closable="false"
      />
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer>
        <!-- 模板说明：组织当前页面的结构、状态分支和交互入口。 -->
        <el-button @click="dialogVisible = false">取消</el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；在 isDeliveryTestResource 时显示；处理 click 事件 --><el-button
          v-if="isDeliveryTestResource"
          :loading="draftTesting"
          @click="runDraftDeliveryTest"
        >
          {{ t('notifications.verification.testConfiguration') }}
        </el-button>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
      </el-dialog>
    </template>



    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 deliveryResultVisible --><el-dialog v-model="deliveryResultVisible" title="投递测试结果" width="min(760px, 92vw)">
      <!-- 用 el-descriptions 组织此区域的内容层级与展示边界；在 deliveryResult 时显示 --><el-descriptions v-if="deliveryResult" :column="2" border>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="结果">
          <!-- 展示实际完成阶段，并保留 running 与未知状态。 -->
          <el-tag :type="deliveryTestDisplay(deliveryResult, t).type">
            {{ deliveryTestDisplay(deliveryResult, t).label }}
          </el-tag>
        </el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="耗时">{{ deliveryResult.duration_ms ?? '-' }} ms</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="目标">{{ deliveryResult.target_masked }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界 --><el-descriptions-item label="Correlation ID">{{ deliveryResult.correlation_id }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界；在 deliveryResult.failure_code 时显示 --><el-descriptions-item v-if="deliveryResult.failure_code" label="错误码">{{ deliveryResult.failure_code }}</el-descriptions-item>
        <!-- 用 el-descriptions-item 组织此区域的内容层级与展示边界；在 deliveryResult.failure_detail 时显示 --><el-descriptions-item v-if="deliveryResult.failure_detail" label="建议">{{ deliveryResult.failure_detail }}</el-descriptions-item>
      </el-descriptions>
      <!-- SMTP 接受、Webhook 接受和站内配置检查各自给出后续验收动作。 -->
      <el-alert v-if="deliveryResult && deliveryTestDisplay(deliveryResult, t).detail"
        :title="deliveryTestDisplay(deliveryResult, t).detail" type="info" :closable="false"
      />
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定；在 deliveryResult?.stages?.length 时显示 --><el-table v-if="deliveryResult?.stages?.length" :data="deliveryResult.stages" border class="delivery-stage-table">
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="stage" label="阶段" min-width="150" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="status" label="状态" width="120" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="response_code" label="响应码" width="120" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="error_code" label="错误码" min-width="180" />
      </el-table>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="deliveryResultVisible = false">关闭</el-button></template>
    </el-dialog>

    <!-- 将此操作放入独立对话框，显示与关闭由绑定状态协调；绑定 deliveryHistoryVisible --><el-dialog v-model="deliveryHistoryVisible" title="最近投递测试" width="min(1100px, 94vw)">
      <!-- 以统一表格边界呈现记录，行数据与交互遵守此处绑定 --><el-table v-loading="deliveryHistoryLoading" :data="deliveryHistory" border>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="created_at" label="测试时间" min-width="180" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="requested_by_user_id" label="操作者 ID" width="110" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="test_type" label="类型" width="140" />
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="target_masked" label="目标" min-width="180" />
        <!-- 历史记录与即时结果使用同一语义，避免历史 succeeded 被当成收件确认。 -->
        <el-table-column label="结果" min-width="180">
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #default="{ row }">
            <!-- 用紧凑标签区分记录状态或类别，便于快速扫描 --><el-tag :type="deliveryTestDisplay(row, t).type" :title="deliveryTestDisplay(row, t).detail">
              {{ deliveryTestDisplay(row, t).label }}
            </el-tag>
          </template>
        </el-table-column>
        <!-- 固定此列的数据或插槽边界，使行记录使用一致的列结构 --><el-table-column prop="correlation_id" label="Correlation ID" min-width="260" />
        <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #empty><!-- 用 EmptyState 组织此区域的内容层级与展示边界 --><EmptyState compact /></template>
      </el-table>
      <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机 --><template #footer><!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button @click="deliveryHistoryVisible = false">关闭</el-button></template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
// Instant inputs retain the browser offset for conversion to UTC at the API boundary.
/**
 * 域管理：按 domainManagementSchemas 动态渲染资源表单与表格。
 * 通用 CRUD 走 management API，存储策略内嵌 StorageSettingsPanel。
 */
// 引入当前页面所需依赖，保持模块边界清晰。
import { computed, onMounted, ref, watch } from 'vue'
// 日程准入独立于通知渠道和角色权限，历史仍可查阅。
import { useLicensingCapabilities } from '../../composables/useLicensingCapabilities'
// 复用 ../../components/LicensingNotice.vue 的正式接口，避免在本模块复制其实现
import LicensingNotice from '../../components/LicensingNotice.vue'
// 经 useLicensingCapabilities 准备 licenseGate，供后续状态判断或输出复用
const licenseGate = useLicensingCapabilities()
// SLA 周期内容属于额外组件，不能只购买自动分发就运行。
const deliveryAction = (filters) => filters?.report_type === 'sla' ? 'reports.delivery_automation.sla' : 'reports.delivery_automation'
// 复用 @element-plus/icons-vue 的正式接口，避免在本模块复制其实现
import { ArrowDown, ArrowUp, Delete, Edit, Plus, Refresh } from '@element-plus/icons-vue'
// 复用 element-plus 的正式接口，避免在本模块复制其实现
import { ElMessage, ElMessageBox } from 'element-plus'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader, lookupLoaders } from '../../api/lookups'
// 复用 ../../api/management 的正式接口，避免在本模块复制其实现
import { management } from '../../api/management'
// 复用 ../../api/deliveryTests 的正式接口，避免在本模块复制其实现
import { deliveryTests } from '../../api/deliveryTests'
// 通知与报表共用结果语义，避免把接收端确认与技术成功混为一谈。
import { deliveryTestDisplay } from '../../utils/deliveryTestDisplay'
// 复用 ../../components/LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../../components/LazyRemoteSelect.vue'
// 复用 ../../components/common/EmptyState.vue 的正式接口，避免在本模块复制其实现
import EmptyState from '../../components/common/EmptyState.vue'
// 复用 ../../components/common/NumericInput.vue 的正式接口，避免在本模块复制其实现
import NumericInput from '../../components/common/NumericInput.vue'
// 在序列化或数值转换前检查当前原文，避免错误字段沿用旧值。
import { validateNumericFields } from '../../utils/numericInput.js'
// 复用 ../../components/common/PageContainer.vue 的正式接口，避免在本模块复制其实现
import PageContainer from '../../components/common/PageContainer.vue'
// 删除模型跳转后，通用加载和校验错误仍需使用当前语言。
import { useI18n } from '../../composables/useI18n.js'
// 复用 ../../stores/auth 的正式接口，避免在本模块复制其实现
import { useAuthStore } from '../../stores/auth'
// 复用 ../../utils/dateTime 的正式接口，避免在本模块复制其实现
import { formatDateTime } from '../../utils/dateTime'
// 复用 ../../utils/display 的正式接口，避免在本模块复制其实现
import { formatDisplayValue } from '../../utils/display'
// 复用 ../../utils/errors 的正式接口，避免在本模块复制其实现
import { errorMessage as getErrorMessage } from '../../utils/errors'
// 复用 ./domainManagementSchemas 的正式接口，避免在本模块复制其实现
import { fieldLabel, groups as defaultGroups, schemas } from './domainManagementSchemas'
// 复用 ./StorageSettingsPanel.vue 的正式接口，避免在本模块复制其实现
import StorageSettingsPanel from './StorageSettingsPanel.vue'
// 复用 ../../components/BrandEditor.vue 的正式接口，避免在本模块复制其实现
import BrandEditor from '../../components/BrandEditor.vue'

// 通用资源表单继续复用本地化错误提示。
const { t } = useI18n()
// 初始化或更新当前状态，供后续渲染和交互使用。
const auth = useAuthStore()

// 初始化或更新当前状态，供后续渲染和交互使用。
const props = defineProps({
  pageTitle: { type: String, default: '系统配置' },
  resourceGroups: { type: Array, default: () => [] }
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const READ_ONLY_FIELDS = new Set([
  'id',
  'credential_id',
  'created_at',
  'updated_at',
  'deleted_at',
  'version',
  'filter_hash',
  'dimension_hash',
  'last_health_at',
  'last_run_at',
  'last_error_code',
  'last_synced_at',
])
// 初始化或更新当前状态，供后续渲染和交互使用。
const ENTERPRISE_SCOPED_LOOKUPS = new Set([
  'providers',
  'providerAccounts',
  'accountPools',
  'providerModels',
  'notificationChannels',
  'users',
  'projects',
])

/** 处理 isResourceVisible 相关的页面状态与交互。 */
function isResourceVisible(resource) {
  // 结束当前分支并向调用方传递结果或错误。
  return !resource.adminOnly || auth.isAdmin
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const sourceGroups = computed(() => props.resourceGroups.length ? props.resourceGroups : defaultGroups)
// 依赖资源分组与权限：过滤当前用户不可见的域
const availableGroups = computed(() => sourceGroups.value
  .map((item) => ({
    ...item,
    resources: item.resources.filter(isResourceVisible)
  }))
  .filter((item) => item.resources.length))
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeGroup = ref(availableGroups.value[0]?.key || '')
// 初始化或更新当前状态，供后续渲染和交互使用。
const activeResource = ref(availableGroups.value[0]?.resources[0]?.value || '')
// 初始化或更新当前状态，供后续渲染和交互使用。
const rows = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const loading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const errorMessage = ref('')
// 初始化或更新当前状态，供后续渲染和交互使用。
const saving = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const testingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const draftTesting = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const deliveryResultVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const deliveryResult = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const deliveryHistoryVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const deliveryHistoryLoading = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const deliveryHistory = ref([])
// 初始化或更新当前状态，供后续渲染和交互使用。
const dialogVisible = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const editingId = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const formData = ref({})
// 初始化或更新当前状态，供后续渲染和交互使用。
const editorMode = ref('form')
// 初始化或更新当前状态，供后续渲染和交互使用。
const jsonPayload = ref('{}')
// 初始化或更新当前状态，供后续渲染和交互使用。
const showAdvancedFields = ref(false)
// 初始化或更新当前状态，供后续渲染和交互使用。
const panelRefreshKey = ref(0)
// 只在未授权时允许“仅停用”提交，其他 SSO/OA 写入由页面和 API 双重限制。
const editingResourceSnapshot = ref(null)
// 初始化或更新当前状态，供后续渲染和交互使用。
const lookupCache = ref({})

// 分组变化后若当前资源不可见，回退到第一项
watch(availableGroups, (groups) => {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const activeStillAvailable = groups.some((groupItem) => groupItem.resources.some((resource) => resource.value === activeResource.value))
  // 根据当前状态选择对应的界面或交互分支。
  if (activeStillAvailable) return
  // 同步 activeGroup.value 的阶段状态，使后续读取反映本次处理结果
  activeGroup.value = groups[0]?.key || ''
  // 同步 activeResource.value 的阶段状态，使后续读取反映本次处理结果
  activeResource.value = groups[0]?.resources[0]?.value || ''
  // 通过 refreshCurrent 完成 DomainManagement 此阶段的边界操作
  refreshCurrent()
})

// 初始化或更新当前状态，供后续渲染和交互使用。
const pageTitle = computed(() => props.pageTitle)
// 初始化或更新当前状态，供后续渲染和交互使用。
const group = computed(() => availableGroups.value.find((item) => item.key === activeGroup.value) || availableGroups.value[0])
// 初始化或更新当前状态，供后续渲染和交互使用。
const current = computed(() => group.value?.resources.find((item) => item.value === activeResource.value) || group.value?.resources[0])
// The resource name maps only SSO/OA configuration writes to commercial entitlements.
const resourceLicenseAction = computed(() => ({
  'sso-configs': 'integrations.sso',
  'oa-configs': 'integrations.oa_offboarding'
}[activeResource.value] || null))
// Keep safe deactivation available while the backend still owns the final update decision.
const resourceWriteAllowed = computed(() => {
  // 根据 resourceLicenseAction、value 区分处理路径，只推进当前适用的逻辑
  if (resourceLicenseAction.value) return licenseGate.allowed(resourceLicenseAction.value)
  // 将 activeResource、value、licenseGate、allowed 交还调用方，结束本次处理路径
  return activeResource.value !== 'export-schedules' || licenseGate.allowed('reports.delivery_automation')
})
// 初始化或更新当前状态，供后续渲染和交互使用。
const currentSchema = computed(() => schemas[activeResource.value])
// 初始化或更新当前状态，供后续渲染和交互使用。
const isDeliveryTestResource = computed(() => ['notification-channels', 'export-schedules'].includes(activeResource.value))
// 初始化或更新当前状态，供后续渲染和交互使用。
const resourceOptions = computed(() => (group.value?.resources || []).map(({ value, label }) => ({ value, label })))
// 初始化或更新当前状态，供后续渲染和交互使用。
const hasAdvancedFields = computed(() => currentSchema.value?.fields.some((field) => field.advanced))
// 依赖 schema + 角色 + 高级开关：动态表单字段
const visibleFields = computed(() => (currentSchema.value?.fields || []).filter((field) => {
  // 根据当前状态选择对应的界面或交互分支。
  if (field.adminOnly && !auth.isAdmin) return false
  // 根据当前状态选择对应的界面或交互分支。
  if (field.advanced && !showAdvancedFields.value) return false
  // 结束当前分支并向调用方传递结果或错误。
  return matchesWhen(field, formData.value)
}))
// 初始化或更新当前状态，供后续渲染和交互使用。
const columns = computed(() => {
  // 根据当前状态选择对应的界面或交互分支。
  if (currentSchema.value?.summary?.length) return currentSchema.value.summary
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const keys = new Set()
  // 通过 rows.value.forEach 完成 DomainManagement 此阶段的边界操作
  rows.value.forEach((row) => Object.keys(row).forEach((key) => keys.add(key)))
  // 结束当前分支并向调用方传递结果或错误。
  return [...keys].filter((key) => !READ_ONLY_FIELDS.has(key)).slice(0, 8)
})

/** 处理 columnMinWidth 相关的页面状态与交互。 */
function columnMinWidth(column) {
  // 根据当前状态选择对应的界面或交互分支。
  if (activeResource.value !== 'export-schedules') return 140
  // 结束当前分支并向调用方传递结果或错误。
  return {
    name: 160,
    frequency: 100,
    format: 100,
    timezone: 140,
    status: 100,
    next_run_at: 180
  }[column] || 110
}

/** 处理 clone 相关的页面状态与交互。 */
function clone(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return value === undefined ? undefined : JSON.parse(JSON.stringify(value))
}

/** 处理 getPath 相关的页面状态与交互。 */
function getPath(target, path) {
  // 结束当前分支并向调用方传递结果或错误。
  return path.split('.').reduce((value, key) => value?.[key], target)
}

/** 处理 setPath 相关的页面状态与交互。 */
function setPath(target, path, value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const keys = path.split('.')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let cursor = target
  // 通过 keys.slice(0, -1).forEach 完成 DomainManagement 此阶段的边界操作
  keys.slice(0, -1).forEach((key) => {
    // 根据当前状态选择对应的界面或交互分支。
    if (!cursor[key] || typeof cursor[key] !== 'object' || Array.isArray(cursor[key])) cursor[key] = {}
    // 同步 cursor 的阶段状态，使后续读取反映本次处理结果
    cursor = cursor[key]
  })
  // 同步 cursor[keys.at(-1)] 的阶段状态，使后续读取反映本次处理结果
  cursor[keys.at(-1)] = value
}

/** 处理 removePath 相关的页面状态与交互。 */
function removePath(target, path) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const keys = path.split('.')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const parent = keys.slice(0, -1).reduce((value, key) => value?.[key], target)
  // 根据当前状态选择对应的界面或交互分支。
  if (parent && typeof parent === 'object') delete parent[keys.at(-1)]
}

/** 处理 getValue 相关的页面状态与交互。 */
function getValue(path) {
  // 结束当前分支并向调用方传递结果或错误。
  return getPath(formData.value, path)
}

/** 处理 setValue 相关的页面状态与交互。 */
function setValue(path, value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const previousValue = getPath(formData.value, path)
  // 通过 setPath 完成 DomainManagement 此阶段的边界操作
  setPath(formData.value, path, value)
  // 根据当前状态选择对应的界面或交互分支。
  if (
    path === 'enterprise_id'
    && String(previousValue ?? '') !== String(value ?? '')
  ) {
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const field of currentSchema.value?.fields || []) {
      // 根据当前状态选择对应的界面或交互分支。
      if (
        field.path !== path
        && field.type === 'lookup'
        && ENTERPRISE_SCOPED_LOOKUPS.has(field.lookup)
      ) {
        // 通过 setPath 完成 DomainManagement 此阶段的边界操作
        setPath(formData.value, field.path, null)
      }
    }
  }
}

/** 处理 matchesWhen 相关的页面状态与交互。 */
function matchesWhen(field, data) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!field.when) return true
  // 结束当前分支并向调用方传递结果或错误。
  return field.when.values.includes(getPath(data, field.when.field))
}

/** 处理 precisionFromStep 相关的页面状态与交互。 */
function precisionFromStep(step) {
  // 根据当前状态选择对应的界面或交互分支。
  if (step === undefined || step === null || step === '') return 0
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const text = String(step).toLowerCase()
  // 根据当前状态选择对应的界面或交互分支。
  if (text.includes('e-')) return Number(text.split('e-')[1]) || 0
  // 结束当前分支并向调用方传递结果或错误。
  return text.includes('.') ? text.split('.')[1].length : 0
}

/** 处理 isRequired 相关的页面状态与交互。 */
function isRequired(field) {
  // 结束当前分支并向调用方传递结果或错误。
  return Boolean(field.required || (!editingId.value && field.requiredOnCreate))
}

/** 处理 display 相关的页面状态与交互。 */
const display = (value) => formatDisplayValue(value)

/** 处理 cacheLookupOptions 相关的页面状态与交互。 */
function cacheLookupOptions(type, items = []) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const currentOptions = lookupCache.value[type] || {}
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const nextOptions = { ...currentOptions }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const item of items) {
    // 根据当前状态选择对应的界面或交互分支。
    if (item?.value === undefined || item?.value === null) continue
    // 同步 nextOptions[String(item.value)] 的阶段状态，使后续读取反映本次处理结果
    nextOptions[String(item.value)] = item
  }
  // 同步 lookupCache.value 的阶段状态，使后续读取反映本次处理结果
  lookupCache.value = { ...lookupCache.value, [type]: nextOptions }
}

/** 处理 lookupLoader 相关的页面状态与交互。 */
function lookupLoader(field) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const loader = lookupLoaders[field.lookup]
  // 结束当前分支并向调用方传递结果或错误。
  return async (params) => {
    // 根据当前状态选择对应的界面或交互分支。
    if (!loader) return { items: [], total: 0 }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const enterpriseId = ENTERPRISE_SCOPED_LOOKUPS.has(field.lookup) ? getValue('enterprise_id') : null
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await loader({ ...params, enterprise_id: enterpriseId || undefined })
    // 通过 cacheLookupOptions 完成 DomainManagement 此阶段的边界操作
    cacheLookupOptions(field.lookup, result?.items)
    // 结束当前分支并向调用方传递结果或错误。
    return result
  }
}

/** 处理 lookupComponentKey 相关的页面状态与交互。 */
function lookupComponentKey(field) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const scope = ENTERPRISE_SCOPED_LOOKUPS.has(field.lookup)
    ? (getValue('enterprise_id') ?? auth.enterpriseId ?? 'all')
    : 'global'
  // 结束当前分支并向调用方传递结果或错误。
  return `${activeResource.value}:${field.path}:${scope}`
}

/** 处理 selectedLookupOptions 相关的页面状态与交互。 */
function selectedLookupOptions(field) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const value = getValue(field.path)
  // 根据当前状态选择对应的界面或交互分支。
  if (value === undefined || value === null || value === '') return []
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const cached = lookupCache.value[field.lookup]?.[String(value)]
  // 根据当前状态选择对应的界面或交互分支。
  if (cached) return [cached]
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const inlineLabel = field.labelPath ? getValue(field.labelPath) : null
  // 根据当前状态选择对应的界面或交互分支。
  if (String(inlineLabel || '').trim()) {
    // 结束当前分支并向调用方传递结果或错误。
    return [{ value, label: String(inlineLabel).trim() }]
  }
  // 结束当前分支并向调用方传递结果或错误。
  return [{ value, label: `${field.label}名称加载中` }]
}

/** 处理 displayCell 相关的页面状态与交互。 */
function displayCell(row, column) {
  // 授权诊断使用用户当前语言，其余已有后台错误仍保留稳定代码供定位。
  if (column === 'last_error_code' && row[column]?.startsWith('LICENSE_')) return t(`licensing.reasons.${row[column]}`)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const value = row[column]
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const field = currentSchema.value?.fields.find((item) => item.path === column)
  // 根据当前状态选择对应的界面或交互分支。
  if (field?.type === 'datetime' || /(?:_at|_time)$/.test(column)) return formatDateTime(value)
  // 根据当前状态选择对应的界面或交互分支。
  if (field?.type === 'lookup') {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const cached = lookupCache.value[field.lookup]?.[String(value)]
    // 根据当前状态选择对应的界面或交互分支。
    if (cached?.label) return cached.label
    // 根据当前状态选择对应的界面或交互分支。
    if (field.labelPath && row[field.labelPath]) return row[field.labelPath]
    // 根据当前状态选择对应的界面或交互分支。
    if (value !== null && value !== undefined && value !== '') return `${field.label}名称加载中`
  }
  // 结束当前分支并向调用方传递结果或错误。
  return display(value)
}

/** 处理 warmLookups 相关的页面状态与交互。 */
async function warmLookups() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const types = [...new Set(
    (currentSchema.value?.fields || [])
      .filter((field) => field.type === 'lookup' && lookupLoaders[field.lookup])
      .map((field) => field.lookup)
  )]
  // 通过 Promise.allSettled 完成 DomainManagement 此阶段的边界操作
  await Promise.allSettled(types.map(async (type) => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const enterpriseId = ENTERPRISE_SCOPED_LOOKUPS.has(type) ? getValue('enterprise_id') : null
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await lookupLoaders[type]({
      page: 1,
      pageSize: 100,
      enterprise_id: enterpriseId || undefined
    })
    // 通过 cacheLookupOptions 完成 DomainManagement 此阶段的边界操作
    cacheLookupOptions(type, result?.items)
  }))
}

/** 处理 editableRow 相关的页面状态与交互。 */
function editableRow(row) {
  // 结束当前分支并向调用方传递结果或错误。
  return Object.fromEntries(Object.entries(row).filter(([key]) => !READ_ONLY_FIELDS.has(key)))
}

/** 处理 initialForm 相关的页面状态与交互。 */
function initialForm(source = {}) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const result = clone(source) || {}
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const field of currentSchema.value?.fields || []) {
    // 根据当前状态选择对应的界面或交互分支。
    if (getPath(result, field.path) === undefined && field.default !== undefined) {
      // 通过 setPath 完成 DomainManagement 此阶段的边界操作
      setPath(result, field.path, clone(field.default))
    }
  }
  // 结束当前分支并向调用方传递结果或错误。
  return result
}

/** 处理 load 相关的页面状态与交互。 */
async function load() {
  // 根据当前状态选择对应的界面或交互分支。
  if (!activeResource.value || current.value?.panel) {
    // 同步 rows.value 的阶段状态，使后续读取反映本次处理结果
    rows.value = []
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = ''
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
  loading.value = true
  // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
  errorMessage.value = ''
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await management.list(activeResource.value)
    // 同步 rows.value 的阶段状态，使后续读取反映本次处理结果
    rows.value = result.items || []
    // 在 DomainManagement 此阶段完成表达式求值，保留其声明的副作用
    void warmLookups()
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch (error) {
    // 同步 errorMessage.value 的阶段状态，使后续读取反映本次处理结果
    errorMessage.value = getErrorMessage(error, t('common.loadFailedDescription'))
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 loading.value 的阶段状态，使后续读取反映本次处理结果
    loading.value = false
  }
}

/** 处理 selectFirstResource 相关的页面状态与交互。 */
function selectFirstResource() {
  // 同步 activeResource.value 的阶段状态，使后续读取反映本次处理结果
  activeResource.value = group.value?.resources[0]?.value || ''
  // 通过 refreshCurrent 完成 DomainManagement 此阶段的边界操作
  refreshCurrent()
}

/** 处理 refreshCurrent 相关的页面状态与交互。 */
function refreshCurrent() {
  // 根据当前状态选择对应的界面或交互分支。
  if (current.value?.panel) {
    // 同步 panelRefreshKey.value 的阶段状态，使后续读取反映本次处理结果
    panelRefreshKey.value += 1
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 通过 load 完成 DomainManagement 此阶段的边界操作
  load()
}

/** 处理 openCreate 相关的页面状态与交互。 */
function openCreate() {
  // 同步 editingResourceSnapshot.value 的阶段状态，使后续读取反映本次处理结果
  editingResourceSnapshot.value = null
  // 同步 editingId.value 的阶段状态，使后续读取反映本次处理结果
  editingId.value = null
  // 同步 editorMode.value 的阶段状态，使后续读取反映本次处理结果
  editorMode.value = 'form'
  // 同步 showAdvancedFields.value 的阶段状态，使后续读取反映本次处理结果
  showAdvancedFields.value = false
  // 同步 formData.value 的阶段状态，使后续读取反映本次处理结果
  formData.value = initialForm()
  // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
  jsonPayload.value = JSON.stringify(buildBody(), null, 2)
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

/** 处理 openEdit 相关的页面状态与交互。 */
function openEdit(row) {
  // 同步 editingResourceSnapshot.value 的阶段状态，使后续读取反映本次处理结果
  editingResourceSnapshot.value = clone(row)
  // 同步 editingId.value 的阶段状态，使后续读取反映本次处理结果
  editingId.value = row.id
  // 同步 editorMode.value 的阶段状态，使后续读取反映本次处理结果
  editorMode.value = 'form'
  // 同步 showAdvancedFields.value 的阶段状态，使后续读取反映本次处理结果
  showAdvancedFields.value = false
  // 同步 formData.value 的阶段状态，使后续读取反映本次处理结果
  formData.value = initialForm(editableRow(row))
  // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
  jsonPayload.value = JSON.stringify(buildBody(), null, 2)
  // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
  dialogVisible.value = true
}

/** 处理 handleEditorModeChange 相关的页面状态与交互。 */
function handleEditorModeChange(mode) {
  // 根据当前状态选择对应的界面或交互分支。
  if (mode === 'json') {
    // 同步 jsonPayload.value 的阶段状态，使后续读取反映本次处理结果
    jsonPayload.value = JSON.stringify(buildBody(), null, 2)
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 统一处理异步操作失败和资源收尾。
  try {
    // 同步 formData.value 的阶段状态，使后续读取反映本次处理结果
    formData.value = initialForm(JSON.parse(jsonPayload.value))
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 同步 editorMode.value 的阶段状态，使后续读取反映本次处理结果
    editorMode.value = 'json'
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(t('common.invalidConfigJson'))
  }
}

/** 处理 objectEntries 相关的页面状态与交互。 */
function objectEntries(path) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const value = getValue(path)
  // 根据当前状态选择对应的界面或交互分支。
  if (!value || typeof value !== 'object' || Array.isArray(value)) return []
  // 结束当前分支并向调用方传递结果或错误。
  return Object.entries(value).map(([originalKey, item]) => ({ originalKey, value: item }))
}

/** 处理 formatObjectValue 相关的页面状态与交互。 */
function formatObjectValue(value) {
  // 根据当前状态选择对应的界面或交互分支。
  if (value === null) return 'null'
  // 根据当前状态选择对应的界面或交互分支。
  if (typeof value === 'object') return JSON.stringify(value)
  // 结束当前分支并向调用方传递结果或错误。
  return String(value)
}

/** 处理 parseLooseValue 相关的页面状态与交互。 */
function parseLooseValue(value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const trimmed = String(value).trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (trimmed === 'true') return true
  // 根据当前状态选择对应的界面或交互分支。
  if (trimmed === 'false') return false
  // 根据当前状态选择对应的界面或交互分支。
  if (trimmed === 'null') return null
  // 根据当前状态选择对应的界面或交互分支。
  if (/^-?\d+(\.\d+)?$/.test(trimmed)) return Number(trimmed)
  // 根据当前状态选择对应的界面或交互分支。
  if ((trimmed.startsWith('{') && trimmed.endsWith('}')) || (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
    // 统一处理异步操作失败和资源收尾。
    try { return JSON.parse(trimmed) } catch { return value }
  }
  // 结束当前分支并向调用方传递结果或错误。
  return value
}

/** 处理 ensureObject 相关的页面状态与交互。 */
function ensureObject(path) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const currentValue = getValue(path)
  // 根据当前状态选择对应的界面或交互分支。
  if (!currentValue || typeof currentValue !== 'object' || Array.isArray(currentValue)) setValue(path, {})
  // 结束当前分支并向调用方传递结果或错误。
  return getValue(path)
}

/** 处理 addObjectEntry 相关的页面状态与交互。 */
function addObjectEntry(path) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const target = ensureObject(path)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let index = 1
  // 遍历当前集合，逐项更新页面状态或输出。
  while (`new_key_${index}` in target) index += 1
  // 同步 target[`new_key_${index}`] 的阶段状态，使后续读取反映本次处理结果
  target[`new_key_${index}`] = ''
}

/** 处理 removeObjectEntry 相关的页面状态与交互。 */
function removeObjectEntry(path, key) {
  // 在 DomainManagement 此阶段完成表达式求值，保留其声明的副作用
  delete ensureObject(path)[key]
}

/** 处理 renameObjectKey 相关的页面状态与交互。 */
function renameObjectKey(path, oldKey, newKey) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const key = String(newKey).trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (!key || key === oldKey) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const target = ensureObject(path)
  // 根据当前状态选择对应的界面或交互分支。
  if (key in target) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning('参数名不能重复')
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const entries = Object.entries(target).map(([itemKey, value]) => itemKey === oldKey ? [key, value] : [itemKey, value])
  // 通过 setValue 完成 DomainManagement 此阶段的边界操作
  setValue(path, Object.fromEntries(entries))
}

/** 处理 setObjectValue 相关的页面状态与交互。 */
function setObjectValue(path, key, value) {
  // 同步 ensureObject(path)[key] 的阶段状态，使后续读取反映本次处理结果
  ensureObject(path)[key] = parseLooseValue(value)
}

/** 处理 buildBody 相关的页面状态与交互。 */
function buildBody() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const body = clone(formData.value) || {}
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const field of currentSchema.value?.fields || []) {
    // 根据当前状态选择对应的界面或交互分支。
    if (field.when && !matchesWhen(field, body)) removePath(body, field.path)
    // 根据当前状态选择对应的界面或交互分支。
    if (field.secret && !getPath(body, field.path)) removePath(body, field.path)
  }
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const field of READ_ONLY_FIELDS) delete body[field]
  // 结束当前分支并向调用方传递结果或错误。
  return body
}

/** 处理 isEmpty 相关的页面状态与交互。 */
function isEmpty(value) {
  // 结束当前分支并向调用方传递结果或错误。
  return value === undefined || value === null || value === '' || (Array.isArray(value) && value.length === 0)
}

/** Validate every numeric field that will be submitted, including collapsed advanced fields. */
function validateNumericForm(body = formData.value) {
  // 与 buildBody 使用相同条件字段范围，隐藏的高级字段也不能携带非法原文提交。
  const fields = (currentSchema.value?.fields || [])
    .filter(field => field.type === 'number' && !READ_ONLY_FIELDS.has(field.path) && matchesWhen(field, body))
    .map(field => ({ value: getPath(body, field.path), min: field.min, max: field.max,
      precision: field.precision ?? precisionFromStep(field.step), required: isRequired(field), label: field.label }))
  // 将 validateNumericFields、fields、t、ElMessage、warning 交还调用方，结束本次处理路径
  return validateNumericFields(fields, t, ElMessage.warning)
}

/** 处理 validateForm 相关的页面状态与交互。 */
function validateForm() {
  // 保存和草稿投递共用此门禁，非法值不能通过 Number 或默认值被掩盖。
  if (editorMode.value === 'form' && !validateNumericForm()) return false
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const missing = visibleFields.value.find((field) => isRequired(field) && isEmpty(getValue(field.path)))
  // 根据当前状态选择对应的界面或交互分支。
  if (missing) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(`请填写${missing.label}`)
    // 结束当前分支并向调用方传递结果或错误。
    return false
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (
    activeResource.value === 'notification-channels'
    && !editingId.value
    && getValue('status') === 'active'
    && getValue('channel_type') !== 'in_app'
    && !getValue('secret')
  ) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning('启用外部通知通道时，请填写密码或签名密钥')
    // 结束当前分支并向调用方传递结果或错误。
    return false
  }
  // 根据当前状态选择对应的界面或交互分支。
  if (activeResource.value === 'export-schedules' && getValue('status') === 'active' && !getValue('next_run_at')) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning('启用导出计划时，请选择下次执行时间')
    // 结束当前分支并向调用方传递结果或错误。
    return false
  }
  // 结束当前分支并向调用方传递结果或错误。
  return true
}

/** 处理 save 相关的页面状态与交互。 */
async function save() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let body
  // 根据当前状态选择对应的界面或交互分支。
  if (editorMode.value === 'form') {
    // 根据当前状态选择对应的界面或交互分支。
    if (!validateForm()) return
    // 同步 body 的阶段状态，使后续读取反映本次处理结果
    body = buildBody()
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  } else {
    // 统一处理异步操作失败和资源收尾。
    try {
      // 同步 body 的阶段状态，使后续读取反映本次处理结果
      body = JSON.parse(jsonPayload.value)
      // 切换到 JSON 编辑时仍核对当前提交体，避免绕过原数值字段约束。
      if (!validateNumericForm(body)) return
    // 在当前边界接管失败，按下方规则恢复状态或向上层报告
    } catch {
      // 通过 ElMessage.error 展示该操作的反馈信息
      ElMessage.error(t('common.invalidConfigJson'))
      // 结束当前分支并向调用方传递结果或错误。
      return
    }
  }

  // 根据 resourceLicenseAction、value 区分处理路径，只推进当前适用的逻辑
  if (resourceLicenseAction.value) {
    // 纯停用不创建能力使用；其他更新必须取得本次检查的肯定结果。
    const actionField = activeResource.value === 'sso-configs' ? 'enabled' : 'is_active'
    // 保存 original 的阶段状态，供 DomainManagement 后续判断与输出使用
    const original = editingResourceSnapshot.value || {}
    // 保存 deactivateOnly 的阶段状态，供 DomainManagement 后续判断与输出使用
    const deactivateOnly = Boolean(editingId.value && typeof original[actionField] === 'boolean' && body[actionField] === false)
      && Object.entries(body).every(([key, value]) => (
        key === actionField || key === 'comment' || (key === 'secret' && !value)
          ? true
          : JSON.stringify(value) === JSON.stringify(original[key])
      ))
    // 根据 deactivateOnly、licenseGate、ensure、resourceLicenseAction、value 区分处理路径，只推进当前适用的逻辑
    if (!deactivateOnly && !await licenseGate.ensure(resourceLicenseAction.value)) {
      // 通过 ElMessage.warning 展示该操作的反馈信息
      ElMessage.warning(licenseGate.reason(resourceLicenseAction.value))
      // 在此路径提前结束，避免继续执行后续不适用步骤
      return
    }
  }

  // 暂停/停用不依赖权益，新的或仍会执行的日程保存前刷新观察。
  if (activeResource.value === 'export-schedules' && (!editingId.value || !['paused', 'disabled'].includes(body.status))) {
    // 经 deliveryAction 准备 action，供后续状态判断或输出复用
    const action = deliveryAction(body.filter_spec)
    // 根据 licenseGate、ensure、action 区分处理路径，只推进当前适用的逻辑
    if (!await licenseGate.ensure(action)) { ElMessage.warning(licenseGate.reason(action)); return }
  }
  // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
  saving.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 根据当前状态选择对应的界面或交互分支。
    if (editingId.value) await management.update(activeResource.value, editingId.value, body)
    // 根据当前状态选择对应的界面或交互分支。
    else await management.create(activeResource.value, body)
    // 通过 ElMessage.success 展示该操作的反馈信息
    ElMessage.success(t('common.saved'))
    // 同步 dialogVisible.value 的阶段状态，使后续读取反映本次处理结果
    dialogVisible.value = false
    // 通过 load 完成 DomainManagement 此阶段的边界操作
    await load()
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 saving.value 的阶段状态，使后续读取反映本次处理结果
    saving.value = false
  }
}

/** 处理 remove 相关的页面状态与交互。 */
async function remove(row) {
  // 统一处理异步操作失败和资源收尾。
  try {
    // 通过 ElMessageBox.confirm 展示该操作的反馈信息
    await ElMessageBox.confirm(t('common.deleteItemConfirm', { id: row.id }), t('common.deleteConfig'), { type: 'warning' })
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // SSO/OA 删除沿用后端商业写入边界；报表计划删除属于保留的撤销通路。
  if (resourceLicenseAction.value && !await licenseGate.ensure(resourceLicenseAction.value)) {
    // 通过 ElMessage.warning 展示该操作的反馈信息
    ElMessage.warning(licenseGate.reason(resourceLicenseAction.value))
    // 在此路径提前结束，避免继续执行后续不适用步骤
    return
  }
  // 通过 management.remove 完成 DomainManagement 此阶段的边界操作
  await management.remove(activeResource.value, row.id)
  // 通过 ElMessage.success 展示该操作的反馈信息
  ElMessage.success(t('common.deleted'))
  // 通过 load 完成 DomainManagement 此阶段的边界操作
  await load()
}

/** 处理 showDeliveryResult 相关的页面状态与交互。 */
function showDeliveryResult(result) {
  // 结果弹窗和历史列表共用同一状态文案，不把 HTTP 200 当作业务成功。
  deliveryResult.value = result
  // 同步 deliveryResultVisible.value 的阶段状态，使后续读取反映本次处理结果
  deliveryResultVisible.value = true
  // 经 deliveryTestDisplay 准备 display，供后续状态判断或输出复用
  const display = deliveryTestDisplay(result, t)
  // 根据 result、status 区分处理路径，只推进当前适用的逻辑
  if (result.status === 'succeeded') ElMessage.success(display.label)
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else if (result.status === 'failed') ElMessage.warning(display.label)
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else ElMessage.info(display.label)
}

/** 处理 runSavedDeliveryTest 相关的页面状态与交互。 */
async function runSavedDeliveryTest(row) {
  if (draftTesting.value || testingId.value != null) return
  // 商业日程测试刷新准入，基础通知渠道测试继续原流程。
  if (activeResource.value === 'export-schedules') {
    // 经 deliveryAction 准备 action，供后续状态判断或输出复用
    const action = deliveryAction(row.filter_spec)
    // 根据 licenseGate、ensure、action 区分处理路径，只推进当前适用的逻辑
    if (!await licenseGate.ensure(action)) { ElMessage.warning(licenseGate.reason(action)); return }
  }
  // 同步 testingId.value 的阶段状态，使后续读取反映本次处理结果
  if (draftTesting.value || testingId.value != null) return
  testingId.value = row.id
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const body = {
      ...(row.enterprise_id ? { enterprise_id: row.enterprise_id } : {}),
      comment: `验证${activeResource.value === 'notification-channels' ? '通知通道' : '报表计划'}投递配置`
    }
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = activeResource.value === 'notification-channels'
      ? await deliveryTests.testChannel(row.id, body)
      : await deliveryTests.testSchedule(row.id, body)
    // 通过 showDeliveryResult 完成 DomainManagement 此阶段的边界操作
    showDeliveryResult(result)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 testingId.value 的阶段状态，使后续读取反映本次处理结果
    testingId.value = null
  }
}

/** 处理 openDeliveryHistory 相关的页面状态与交互。 */
async function openDeliveryHistory(row) {
  // 同步 deliveryHistoryVisible.value 的阶段状态，使后续读取反映本次处理结果
  deliveryHistoryVisible.value = true
  // 同步 deliveryHistoryLoading.value 的阶段状态，使后续读取反映本次处理结果
  deliveryHistoryLoading.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 同步 deliveryHistory.value 的阶段状态，使后续读取反映本次处理结果
    deliveryHistory.value = await deliveryTests.list({
      ...(row.enterprise_id ? { enterprise_id: row.enterprise_id } : {}),
      limit: 20
    })
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 deliveryHistoryLoading.value 的阶段状态，使后续读取反映本次处理结果
    deliveryHistoryLoading.value = false
  }
}

/** 处理 runDraftDeliveryTest 相关的页面状态与交互。 */
async function runDraftDeliveryTest() {
  if (draftTesting.value || testingId.value != null) return
  // 根据当前状态选择对应的界面或交互分支。
  if (!validateForm()) return
  // 初始化或更新当前状态，供后续渲染和交互使用。
  let body
  // 统一处理异步操作失败和资源收尾。
  try {
    // 同步 body 的阶段状态，使后续读取反映本次处理结果
    body = editorMode.value === 'json' ? JSON.parse(jsonPayload.value) : buildBody()
    // 草稿投递使用当前请求体再次核对，保持与保存相同的数字边界。
    if (!validateNumericForm(body)) return
    // 同步 body.comment 的阶段状态，使后续读取反映本次处理结果
    body.comment = body.comment || `验证${activeResource.value === 'notification-channels' ? '通知通道' : '报表计划'}草稿投递配置`
  // 在当前边界接管失败，按下方规则恢复状态或向上层报告
  } catch {
    // 通过 ElMessage.error 展示该操作的反馈信息
    ElMessage.error(t('common.invalidConfigJson'))
    // 结束当前分支并向调用方传递结果或错误。
    return
  }
  // JSON 与表单草稿都按实际提交的内容判断 SLA 条件组件。
  if (activeResource.value === 'export-schedules') {
    // 经 deliveryAction 准备 action，供后续状态判断或输出复用
    const action = deliveryAction(body.filter_spec)
    // 根据 licenseGate、ensure、action 区分处理路径，只推进当前适用的逻辑
    if (!await licenseGate.ensure(action)) { ElMessage.warning(licenseGate.reason(action)); return }
  }
  // 同步 draftTesting.value 的阶段状态，使后续读取反映本次处理结果
  if (draftTesting.value || testingId.value != null) return
  draftTesting.value = true
  // 统一处理异步操作失败和资源收尾。
  try {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    let result
    // 根据当前状态选择对应的界面或交互分支。
    if (activeResource.value === 'notification-channels') {
      // 根据当前状态选择对应的界面或交互分支。
      if (editingId.value && !body.secret) {
        // 同步 result 的阶段状态，使后续读取反映本次处理结果
        result = await deliveryTests.testChannel(editingId.value, {
          ...(body.enterprise_id ? { enterprise_id: body.enterprise_id } : {}),
          comment: body.comment
        })
      // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
      } else {
        // 同步 result 的阶段状态，使后续读取反映本次处理结果
        result = await deliveryTests.testChannelDraft(body)
      }
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else {
      // 同步 result 的阶段状态，使后续读取反映本次处理结果
      result = await deliveryTests.testScheduleDraft(body)
    }
    // 通过 showDeliveryResult 完成 DomainManagement 此阶段的边界操作
    showDeliveryResult(result)
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 同步 draftTesting.value 的阶段状态，使后续读取反映本次处理结果
    draftTesting.value = false
  }
}

// 注册 onMounted 回调，在对应生命周期或依赖变化时执行
onMounted(refreshCurrent)
</script>

<style scoped>
/* 样式说明：定义当前页面及其组件的视觉边界。 */
.domain-management {
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding: 20px;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  min-width: 0;
}

/* 将下列呈现约束限定到 .group-tabs，避免影响其他区域 */

.group-tabs {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 14px;
}

/* 将下列呈现约束限定到 .resource-bar，避免影响其他区域 */

.resource-bar {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: space-between;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 16px;
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 14px;
}

/* 将下列呈现约束限定到 .resource-help，避免影响其他区域 */

.resource-help {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 14px;
}

/* 将下列呈现约束限定到 .cell-value，避免影响其他区域 */

.cell-value {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: block;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow: hidden;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  text-overflow: ellipsis;
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  white-space: nowrap;
}

/* 将下列呈现约束限定到 .resource-table，避免影响其他区域 */

.resource-table {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
}

/* 将下列呈现约束限定到 .resource-table－export-schedules :deep(.cell)，避免影响其他区域 */

.resource-table--export-schedules :deep(.cell) {
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  white-space: nowrap;
}

/* 将下列呈现约束限定到 .delivery-stage-table，避免影响其他区域 */

.delivery-stage-table {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 16px;
}

/* 将下列呈现约束限定到 .editor-toolbar，避免影响其他区域 */

.editor-toolbar {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  align-items: center;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  justify-content: space-between;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 20px;
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 16px;
}

/* 将下列呈现约束限定到 .editor-title，避免影响其他区域 */

.editor-title {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-text-color-primary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-weight: 600;
}

/* 将下列呈现约束限定到 .editor-hint，避免影响其他区域 */

.editor-hint {
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-text-color-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 12px;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  line-height: 1.5;
}

/* 将下列呈现约束限定到 .json-warning，避免影响其他区域 */

.json-warning {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-bottom: 18px;
}

/* 将下列呈现约束限定到 .form-grid :deep(.el-select), .form-grid :deep(.number-input), .form-grid :deep(.e…，避免影响其他区域 */

.form-grid :deep(.el-select),
.form-grid :deep(.number-input),
.form-grid :deep(.el-date-editor) {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
}

/* 将下列呈现约束限定到 .model-sync-table，避免影响其他区域 */

.model-sync-table {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 16px;
}

/* 将下列呈现约束限定到 .model-sync-summary，避免影响其他区域 */

.model-sync-summary {
  /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */
  margin-top: 12px;
  /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */
  color: var(--el-text-color-secondary);
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-size: 13px;
}

/* 将下列呈现约束限定到 .key-value-editor，避免影响其他区域 */

.key-value-editor {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: flex;
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  width: 100%;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  flex-direction: column;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 8px;
}

/* 将下列呈现约束限定到 .key-value-row，避免影响其他区域 */

.key-value-row {
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  display: grid;
  /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
  grid-template-columns: minmax(130px, 0.8fr) minmax(180px, 1.2fr) auto;
  /* 统一布局成员之间的间隔，避免各项自行补齐间距 */
  gap: 8px;
}

/* 将下列呈现约束限定到 .more-fields，避免影响其他区域 */

.more-fields {
  /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
  padding-left: 0;
}

/* 将下列呈现约束限定到 .json-editor :deep(textarea)，避免影响其他区域 */

.json-editor :deep(textarea) {
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  font-family: "Cascadia Code", "SFMono-Regular", Consolas, monospace;
  /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */
  line-height: 1.55;
}

/* 将下列呈现约束限定到 :deep(.el-segmented)，避免影响其他区域 */

:deep(.el-segmented) {
  /* 约束元素尺寸，使此区域遵守容器的空间分配 */
  max-width: calc(100vw - 340px);
  /* 定义内容超出可用区域时的呈现边界，保持布局可控 */
  overflow-x: auto;
}

/* 把下列样式限定在 @media 声明的作用范围内 */

@media (max-width: 720px) {
  /* 将下列呈现约束限定到 .domain-management，避免影响其他区域 */
  .domain-management {
    /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */
    padding: 12px;
  }

  /* 将下列呈现约束限定到 .resource-bar, .editor-toolbar，避免影响其他区域 */

  .resource-bar,
  .editor-toolbar {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    align-items: flex-start;
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    flex-direction: column;
  }

  /* 将下列呈现约束限定到 .key-value-row，避免影响其他区域 */

  .key-value-row {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    grid-template-columns: 1fr auto;
  }

  /* 将下列呈现约束限定到 .key-value-row > :nth-child(2)，避免影响其他区域 */

  .key-value-row > :nth-child(2) {
    /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */
    grid-column: 1;
  }

  /* 将下列呈现约束限定到 :deep(.el-segmented)，避免影响其他区域 */

  :deep(.el-segmented) {
    /* 约束元素尺寸，使此区域遵守容器的空间分配 */
    max-width: calc(100vw - 24px);
  }
}
</style>

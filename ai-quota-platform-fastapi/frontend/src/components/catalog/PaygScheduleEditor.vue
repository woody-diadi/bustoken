<template>
  <!-- One supplier owns the timezone and model calendars; each window replaces all dimension factors. -->
  <section class="schedule-editor">
    <!-- 在此上下文呈现提示或异常信息，保留声明的反馈级别 --><el-alert :title="p('scheduleHelp')" :closable="false" type="info" />
    <!-- 供应商日历共用一个时区，周历和日期豁免按同一当地时间解释。 -->
    <el-form-item :label="p('timezone')">
      <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 value.timezone --><el-select v-model="value.timezone" filterable allow-create :disabled="disabled">
        <!-- 向所属选择控件声明一个可选值及其展示内容；按 zone in zones 重复渲染 --><el-option v-for="zone in zones" :key="zone" :label="zone" :value="zone" />
      </el-select>
    </el-form-item>
    <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled" @click="addModel">{{ p('addSchedule') }}</el-button>
    <!-- 空日历明确表示未启用峰谷，运行时所有维度按中性倍率处理。 -->
    <el-empty v-if="!value.models.length" :description="p('noSchedule')" />
    <!-- 每张卡片对应模型/档位，空模型表示该档位全部模型。 -->
    <el-card v-for="(model, index) in value.models" :key="index" shadow="never" class="model-calendar">
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="calendar-toolbar">
        <!-- 用 LazyRemoteSelect 组织此区域的内容层级与展示边界；绑定 model.collection_id --><LazyRemoteSelect v-model="model.collection_id" :load-options="modelLookup" :selected-options="modelOptions" :placeholder="p('allModels')" :disabled="disabled" />
        <!-- 把候选项选择集中到此控件，避免输入超出声明的选项范围；绑定 model.service_tier --><el-select v-model="model.service_tier" :disabled="disabled"><!-- 向所属选择控件声明一个可选值及其展示内容；按 tier in tiers 重复渲染 --><el-option v-for="tier in tiers" :key="tier" :value="tier" /></el-select>
        <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button type="danger" link :disabled="disabled" @click="value.models.splice(index, 1)">{{ t('common.delete') }}</el-button>
      </div>
      <!-- 默认倍率覆盖未命中窗口的时间，可作为谷时及周末配置。 -->
      <h4>{{ p('defaultPeriod') }}</h4>
      <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="factor-grid">
        <!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 dimension in Object.keys(model.default_multipliers) 重复渲染 --><el-form-item v-for="dimension in Object.keys(model.default_multipliers)" :key="dimension" :label="t('workspace.dimensions.' + dimension)">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 model.default_multipliers[dimension] --><el-input v-model="model.default_multipliers[dimension]" inputmode="decimal" :disabled="disabled" />
        </el-form-item>
      </div>
      <!-- 星期归属窗口起始日，全天和跨夜语义由后端统一校验。 -->
      <h4>{{ p('weekly') }}</h4>
      <!-- 用 section 组织此区域的内容层级与展示边界；按 (window, wi) in model.weekly 重复渲染 --><section v-for="(window, wi) in model.weekly" :key="wi" class="calendar-window">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="calendar-toolbar">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 window.label --><el-input v-model="window.label" :placeholder="p('periodLabel')" :disabled="disabled" />
          <!-- 用 el-checkbox-group 组织此区域的内容层级与展示边界；绑定 window.weekdays --><el-checkbox-group v-model="window.weekdays" :disabled="disabled"><!-- 用 el-checkbox 组织此区域的内容层级与展示边界；按 day in 7 重复渲染 --><el-checkbox v-for="day in 7" :key="day" :value="day">{{ p('day' + day) }}</el-checkbox></el-checkbox-group>
          <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 window.all_day；处理 change 事件 --><el-checkbox v-model="window.all_day" :disabled="disabled" @change="whole => resetDay(window, whole)">{{ p('allDay') }}</el-checkbox>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 !window.all_day 时显示 --><template v-if="!window.all_day">
            <!-- 用 el-time-picker 组织此区域的内容层级与展示边界；绑定 window.start --><el-time-picker v-model="window.start" value-format="HH:mm" format="HH:mm" :clearable="false" :disabled="disabled" :aria-label="p('start')" />
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>–</span><!-- 用 el-time-picker 组织此区域的内容层级与展示边界；绑定 window.end --><el-time-picker v-model="window.end" value-format="HH:mm" format="HH:mm" :clearable="false" :disabled="disabled" :aria-label="p('end')" />
          </template>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="danger" :disabled="disabled" @click="model.weekly.splice(wi, 1)">{{ t('common.delete') }}</el-button>
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="factor-grid"><!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 dimension in Object.keys(model.default_multipliers) 重复渲染 --><el-form-item v-for="dimension in Object.keys(model.default_multipliers)" :key="dimension" :label="t('workspace.dimensions.' + dimension)"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 window.multipliers[dimension] --><el-input v-model="window.multipliers[dimension]" inputmode="decimal" :disabled="disabled" /></el-form-item></div>
      </section>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled" @click="addWeekly(model)">{{ p('addWeekly') }}</el-button>
      <!-- 日期豁免可为全天或临时时段，未来边界以服务端发布时间判断。 -->
      <h4>{{ p('exceptions') }}</h4>
      <!-- 用 p 组织此区域的内容层级与展示边界 --><p class="calendar-help">{{ p('futureHelp') }}</p>
      <!-- 用 section 组织此区域的内容层级与展示边界；按 (window, wi) in model.exceptions 重复渲染 --><section v-for="(window, wi) in model.exceptions" :key="wi" class="calendar-window">
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="calendar-toolbar">
          <!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 window.label --><el-input v-model="window.label" :placeholder="p('periodLabel')" :disabled="disabled" />
          <!-- 用 el-date-picker 组织此区域的内容层级与展示边界；绑定 window.date --><el-date-picker v-model="window.date" type="date" value-format="YYYY-MM-DD" :clearable="false" :disabled="disabled" :aria-label="p('date')" />
          <!-- 用 el-checkbox 组织此区域的内容层级与展示边界；绑定 window.all_day；处理 change 事件 --><el-checkbox v-model="window.all_day" :disabled="disabled" @change="whole => resetDay(window, whole)">{{ p('allDay') }}</el-checkbox>
          <!-- 声明模板片段或插槽边界，由所属组件决定其使用时机；在 !window.all_day 时显示 --><template v-if="!window.all_day">
            <!-- 用 el-time-picker 组织此区域的内容层级与展示边界；绑定 window.start --><el-time-picker v-model="window.start" value-format="HH:mm" format="HH:mm" :clearable="false" :disabled="disabled" :aria-label="p('start')" />
            <!-- 用 span 组织此区域的内容层级与展示边界 --><span>–</span><!-- 用 el-time-picker 组织此区域的内容层级与展示边界；绑定 window.end --><el-time-picker v-model="window.end" value-format="HH:mm" format="HH:mm" :clearable="false" :disabled="disabled" :aria-label="p('end')" />
          </template>
          <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button link type="danger" :disabled="disabled" @click="model.exceptions.splice(wi, 1)">{{ t('common.delete') }}</el-button>
        </div>
        <!-- 用 div 组织此区域的内容层级与展示边界 --><div class="factor-grid"><!-- 将字段标签、输入和校验反馈组织在同一表单项中；按 dimension in Object.keys(model.default_multipliers) 重复渲染 --><el-form-item v-for="dimension in Object.keys(model.default_multipliers)" :key="dimension" :label="t('workspace.dimensions.' + dimension)"><!-- 承载此字段的文本编辑，输入状态通过绑定交给表单逻辑；绑定 window.multipliers[dimension] --><el-input v-model="window.multipliers[dimension]" inputmode="decimal" :disabled="disabled" /></el-form-item></div>
      </section>
      <!-- 提供此操作的触发入口，实际行为由声明的事件处理器负责；处理 click 事件 --><el-button :disabled="disabled" @click="addException(model)">{{ p('addException') }}</el-button>
    </el-card>
  </section>
</template>

<script setup>
// Calendar objects remain decimal strings, including when copied between periods.
import { useI18n } from '../../composables/useI18n'
// 复用 vue 的正式接口，避免在本模块复制其实现
import { ref, watch } from 'vue'
// 复用 ../LazyRemoteSelect.vue 的正式接口，避免在本模块复制其实现
import LazyRemoteSelect from '../LazyRemoteSelect.vue'
// 复用 ../../api/lookups 的正式接口，避免在本模块复制其实现
import { createLookupLoader } from '../../api/lookups'
// 编辑父级草稿对象，禁用状态随父级权限同步。
const props = defineProps({ value: { type: Object, required: true }, disabled: Boolean })
// 标签复用双语资源，保存用的日期与时区不按显示语言转换。
const { t } = useI18n(), p = key => t(`payg.${key}`)
// 通配模型列出全部按量维度，订阅次数和积分不混入倍率配置。
const dimensions = ['input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_creation_tokens', 'reasoning_tokens', 'image', 'audio_second']
// 固定 tiers 的成员与顺序，使后续处理有明确输入范围
const tiers = ['default', 'priority', 'batch']
// 合并浏览器 IANA 时区和常用项，手输时区仍由后端验证。
const zones = [...new Set(['UTC', 'Australia/Sydney', 'Asia/Shanghai', ...(Intl.supportedValuesOf?.('timeZone') || [])])]
// 模型标签独立按需查询，不预加载整个公共模型目录。
const modelLookup = createLookupLoader('modelCollections')
// 将 modelOptions 纳入响应式状态，使界面跟随其变化更新
const modelOptions = ref([])
// Hydrate labels for a saved calendar without loading or truncating the entire model catalog.
let labelGeneration = 0
// 注册 watch 回调，在对应生命周期或依赖变化时执行
watch(() => props.value.models.map(row => row.collection_id).filter(Boolean), async ids => {
  // 保存 current 的阶段状态，供 PaygScheduleEditor 后续判断与输出使用
  const current = ++labelGeneration
  // 逐 ID 查询并隔离单项失败，某个失效模型不阻断其他标签显示。
  const pages = await Promise.allSettled([...new Set(ids)].map(id => modelLookup({ collection_id: id })))
  // 只接收最新模型集合的结果，快速切换规则时旧标签不能回写。
  if (current === labelGeneration) modelOptions.value = pages.flatMap(page => page.status === 'fulfilled' ? page.value.items : [])
}, { immediate: true })
// Unconfigured schedules are neutral; adding a model makes each dimension explicit.
const neutral = () => Object.fromEntries(dimensions.map(key => [key, '1']))
// 新日历以全部维度中性倍率开始，适用模型由操作者明确选择。
function addModel() { props.value.models.push({ collection_id: null, service_tier: 'default', default_multipliers: neutral(), weekly: [], exceptions: [] }) }
// 工作日峰时是可编辑起点；复制倍率对象，避免窗口编辑连带修改默认值。
function addWeekly(model) { model.weekly.push({ label: p('peak'), weekdays: [1, 2, 3, 4, 5], start: '09:00', end: '16:00', all_day: false, multipliers: { ...model.default_multipliers } }) }
// A dated exception starts with the model's valley/default factors and an explicit future date to choose.
function addException(model) { model.exceptions.push({ label: p('exceptionLabel'), date: '', start: '00:00', end: '00:00', all_day: true, multipliers: { ...model.default_multipliers } }) }
// 全天统一为当地零点边界，退出全天恢复一个非空的可编辑时段。
function resetDay(window, whole) { window.start = whole ? '00:00' : '09:00'; window.end = whole ? '00:00' : '16:00' }
</script>

<style scoped>
/* Keep dimension inputs readable at narrow viewport sizes without nested modal editors. */
.schedule-editor { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: minmax(0, 1fr); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 16px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 模型卡片允许收缩，长字段不能撑破嵌入弹窗。 */
.model-calendar { /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 8px; /* 约束元素尺寸，使此区域遵守容器的空间分配 */ min-width: 0; }
/* 时间和星期控件在窄屏换行，仍归属于同一个窗口编辑组。 */
.calendar-toolbar { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: flex; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ align-items: center; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ flex-wrap: wrap; /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; }
/* 默认宽度保证日期可读，最大宽度限制防止手机横向溢出。 */
.calendar-toolbar > .el-input, .calendar-toolbar > .el-select { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ width: 210px; }
/* 将下列呈现约束限定到 .calendar-toolbar > *，避免影响其他区域 */
.calendar-toolbar > * { /* 约束元素尺寸，使此区域遵守容器的空间分配 */ max-width: 100%; }
/* 倍率输入按面板宽度分列，各维度仍独立编辑。 */
.factor-grid { /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ display: grid; /* 规定此区域的布局与对齐方式，使子项按声明规则分配空间 */ grid-template-columns: repeat(auto-fit, minmax(min(135px, 100%), 1fr)); /* 统一布局成员之间的间隔，避免各项自行补齐间距 */ gap: 12px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-top: 16px; }
/* 窗口使用独立边框分隔，避免将相邻时段的倍率对应错位。 */
.calendar-window { /* 预留内容与边界之间的内部空间，保持阅读和交互间距 */ padding: 16px; /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border: 1px solid var(--el-border-color); /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ border-radius: 6px; /* 控制与相邻内容的外部间距，维持此布局的对齐关系 */ margin-bottom: 12px; }
/* 未来日期限制采用辅助说明样式，保留足够行高供阅读。 */
.calendar-help { /* 用视觉边界区分此元素及其状态，保持组件层级清晰 */ color: var(--el-text-color-secondary); /* 保持此区域的文字层级与排版节奏，便于扫描和阅读 */ line-height: 1.6; }
</style>

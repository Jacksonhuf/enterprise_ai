<template>
  <section v-if="application" ref="editorRoot" :aria-busy="state.busy">
    <header class="page-header">
      <div>
        <div class="breadcrumb">
          <router-link to="/build/apps">认知应用管理</router-link> / 应用配置
        </div>
        <div class="editor-title-row">
          <h1>{{ config.basic.name || "新应用配置" }}</h1>
          <t-tag theme="primary" variant="light">四组配置</t-tag>
          <t-tag v-if="dirty" theme="warning" variant="light">有未保存修改</t-tag>
        </div>
        <p class="muted">草稿与线上发布分别管理；一个主模型，显式选择能力。</p>
      </div>
      <div class="header-actions editor-actions" role="group" aria-label="草稿与发布操作">
        <t-button variant="outline" :disabled="state.busy" @click="reloadDraft">重新加载</t-button><t-button variant="outline" @click="save" :loading="saving" :disabled="!state.canSave">保存草稿</t-button
        ><t-button theme="primary" @click="checkPublish" :loading="checking" :disabled="!state.canCheck"
          >检查并发布</t-button
        >
      </div>
    </header>
    <t-alert v-if="error" theme="error" :message="error" /><t-alert
      v-if="saved"
      theme="success"
      message="草稿已保存，当前线上发布未改变。"
    />
    <div class="config-view-controls">
      <accessible-tabs v-if="!showAllConfig" v-model="tab" class="config-tabs" label="应用配置分组" panel-id="editor-config-panel">
        <t-tab-panel v-for="group in configGroups" :key="group.id" :value="group.id" :label="group.tabLabel" />
      </accessible-tabs>
      <t-button
        class="config-view-toggle"
        variant="outline"
        :theme="showAllConfig ? 'primary' : 'default'"
        :aria-pressed="showAllConfig"
        aria-controls="editor-config-panel"
        @click="showAllConfig = !showAllConfig"
      >{{ showAllConfig ? "分 Tab 查看" : "同页查看四组配置" }}</t-button>
    </div>
    <nav v-if="showAllConfig" class="config-section-nav" aria-label="同页配置分组">
      <a
        v-for="group in configGroups"
        :key="group.id"
        :href="'#config-heading-' + group.id"
        :aria-current="activeConfigGroup === group.id ? 'location' : undefined"
        @click.prevent="focusConfigHeading($event, group.id)"
      >{{ group.heading }}</a>
    </nav>
    <t-alert v-if="state.conflict" theme="warning" message="当前草稿或发布已被修改。输入仍保留，请重新加载后核对。" />
    <div id="editor-config-panel" :key="showAllConfig ? 'all' : 'tabs'" :class="{ 'config-panel--all': showAllConfig }">
      <section v-for="group in visibleConfigGroups" :key="group.id" class="form-panel" :aria-labelledby="'config-heading-' + group.id">
      <header class="config-section-heading">
        <h2 :id="'config-heading-' + group.id" :tabindex="showAllConfig ? -1 : undefined">{{ group.heading }}</h2>
        <p>{{ group.description }}</p>
      </header>
      <t-form :label-align="showAllConfig ? 'top' : 'left'" :label-width="170" :disabled="state.busy"
        ><template v-if="group.id === 'basic'"
          ><t-form-item label="应用名称" required-mark
            ><t-input
              v-model="config.basic.name"
              :maxlength="80" /></t-form-item
          ><t-form-item label="业务描述"
            ><t-textarea
              v-model="config.basic.description"
              :autosize="{ minRows: 3, maxRows: 6 }" /></t-form-item></template
        ><template v-if="group.id === 'model'"
          ><t-alert v-if="modelError" theme="warning" :message="modelError" />
          <t-button v-if="modelError" variant="text" @click="loadModels">重新加载模型目录</t-button>
          <t-form-item label="主模型" required-mark
            ><t-select
              v-model="config.model_prompt.model_id"
              :options="availableModels" /></t-form-item
          ><t-form-item label="提示词" required-mark
            ><t-textarea
              v-model="config.model_prompt.prompt"
              :autosize="{ minRows: 10, maxRows: 18 }"
              :maxlength="16000" /></t-form-item
          ><t-alert
            theme="info"
            message="验证模式不调用模型；选择已配置模型后使用原有Agent引擎，业务数值仍由受控服务计算。" /></template
        ><template v-if="group.id === 'refs'"
          ><t-alert
            v-if="pickerError && !pickerVisible"
            :theme="pickerDenied ? 'warning' : 'error'"
            :message="pickerSurfaceMessage"
          >
            <template v-if="!pickerDenied" #operation>
              <t-button
                size="small"
                variant="text"
                :loading="pickerLoading"
                :disabled="pickerLoading"
                @click="retryPickerOpen"
              >重试加载</t-button>
            </template>
          </t-alert>
          ><t-form-item label="认知资产"
            ><div class="reference-box">
              <p v-if="!config.capability_refs.asset_refs.length" class="reference-empty">尚未选择认知资产</p>
              <t-tag
                v-for="a in config.capability_refs.asset_refs"
                :key="a.asset_id"
                :closable="!state.busy && !pickerLoading"
                @close="
                  config.capability_refs.asset_refs =
                    config.capability_refs.asset_refs.filter(
                      (x) => x.asset_id !== a.asset_id,
                    )
                "
                >{{ assetTag(a.asset_id) }}</t-tag><t-button
                variant="outline"
                :loading="pickerLoading && pickerKind === 'assets'" @click="openAssets"
                >选择资产</t-button
              >
            </div></t-form-item
          ><t-form-item label="认知服务"
            ><div class="reference-box">
              <p v-if="!config.capability_refs.service_refs.length" class="reference-empty">尚未选择认知服务</p>
              <t-tag
                v-for="s in config.capability_refs.service_refs"
                :key="serviceKey(s)"
                :closable="!state.busy && !pickerLoading"
                @close="config.capability_refs.service_refs = config.capability_refs.service_refs.filter(x => serviceKey(x) !== serviceKey(s))"
                >{{ services.find(x => x.service_id === s.service_id && x.service_version === s.version)?.name || s.service_id }} · {{ s.version }}</t-tag
              ><t-button variant="outline" :loading="pickerLoading && pickerKind === 'services'" @click="openServices"
                >选择服务版本</t-button
              >
            </div></t-form-item
          ><t-form-item v-if="preferences.hostMCPEnabled" label="MCP 工具">
            <MCPToolPicker :model-value="config.capability_refs.mcp_tools || []"
              :disabled="state.busy" @update:model-value="config.capability_refs.mcp_tools = $event" />
          </t-form-item><t-form-item label="受控能力"
            ><div class="capability-options"><t-checkbox-group
              v-model="config.capability_refs.tool_names"
              :options="[
                { label: '已授权服务调用', value: 'cognitive_call_service' },
                {
                  label: '资产上下文读取',
                  value: 'cognitive_get_asset_context',
                },
                { label: '资产发现', value: 'cognitive_discover_assets' },
                { label: '正式指标执行', value: 'cognitive_execute' },
              ]" /></div></t-form-item
          ><t-alert
            theme="info"
            message="引用不等于消费授权。应用使用与数据范围由企业管理员独立授权。" /></template
        ><template v-if="group.id === 'conversation'"
          ><t-form-item label="欢迎语"
            ><t-textarea
              v-model="config.conversation_defaults.welcome" /></t-form-item
          ><t-form-item label="示例问题"
            ><div class="question-fields">
              <t-input
                v-for="(_, i) in config.conversation_defaults
                  .suggested_questions"
                :key="i"
                v-model="config.conversation_defaults.suggested_questions[i]"
              /><t-button
                variant="outline"
                @click="
                  config.conversation_defaults.suggested_questions.push('')
                "
                >增加示例问题</t-button
              >
            </div></t-form-item
          ></template
        ></t-form
      >
      </section>
    </div>
    <section
      class="config-boundary"
      aria-labelledby="editor-boundary-title"
    >
      <span class="config-boundary-mark" aria-hidden="true">i</span>
      <div>
        <h2 id="editor-boundary-title">边界与说明</h2>
        <p>
          保存草稿不会改变线上发布。发布后生成不可变配置快照；能力使用授权由企业管理员独立管理，现有会话的下一轮使用当前发布版。
        </p>
      </div>
    </section>
    <accessible-drawer
      v-model:visible="pickerVisible"
      initial-focus-selector=".picker-search input"
      :label="pickerKind === 'assets' ? '选择认知资产' : '选择服务版本'"
      :header="pickerKind === 'assets' ? '选择认知资产' : '选择服务版本'"
      size="640px"
      role="dialog"
      aria-modal="true"
      :aria-label="pickerKind === 'assets' ? '选择认知资产' : '选择服务版本'"
      :confirm-btn="{content:'确认选择',disabled:state.busy || pickerLoading || pickerDenied}"
      :close-on-esc-keydown="!state.busy"
      @confirm="confirmPicker"
      ><div class="picker-toolbar">
        <div ref="pickerSearchHost" class="picker-search-host">
          <t-input
            v-model="pickerQuery"
            class="picker-search"
            :disabled="pickerDenied"
            :aria-label="`筛选${pickerKind === 'assets' ? '认知资产' : '服务版本'}`"
            placeholder="搜索名称与用途"
            clearable
          />
        </div>
        <span class="picker-count">已选 {{ selected.length }} 项</span>
      </div>
      <t-alert
        v-if="pickerError && !pickerDenied"
        theme="error"
        :message="pickerError"
      >
        <template #operation>
          <t-button
            size="small"
            variant="text"
            :loading="pickerLoading"
            :disabled="pickerLoading"
            @click="retryPickerCatalog"
          >重试加载</t-button>
        </template>
      </t-alert>
      <t-loading :loading="pickerLoading" text="正在加载可选项" class="picker-body">
        <div
          class="selector-items"
          :aria-busy="pickerLoading"
        >
          <label v-for="x in pickerRows" :key="x.id" class="selector-item"
            ><t-checkbox
              :checked="selected.includes(x.id)"
              :disabled="pickerLoading"
              @change="
                (v: boolean) => togglePicker(x.id, v)
              "
            />
            <div>
              <strong>{{ x.name }}</strong>
              <p class="muted">{{ x.description }}</p>
            </div></label
          >
        </div>
        <EmptyState
          v-if="pickerEmptyState"
          compact
          class="picker-empty"
          role="status"
          :title="pickerEmptyState.title"
          :description="pickerEmptyState.description"
        >
          <t-button
            v-if="pickerEmptyState.action === 'clear-filter'"
            variant="outline"
            @click="clearPickerSearch"
          >清除能力筛选</t-button>
          <t-button
            v-else-if="pickerEmptyState.action === 'retry'"
            variant="outline"
            :loading="pickerLoading"
            :disabled="pickerLoading"
            @click="retryPickerCatalog"
          >重新加载目录</t-button>
        </EmptyState>
      </t-loading>
      <t-alert
        theme="info"
        :message="pickerKind === 'assets' ? assetPickerHint : '仅展示当前有权发现的内部开放服务；运行时仍重新鉴权。'" /></accessible-drawer
    ><accessible-drawer
      v-model:visible="publishVisible"
      label="发布检查与确认"
      header="发布检查与确认"
      size="760px"
      role="dialog"
      aria-modal="true"
      aria-label="发布检查与确认"
      :close-on-esc-keydown="!publishing"
      :confirm-btn="{
        content: '确认发布',
        disabled: !state.canPublishAt(clock),
        loading: publishing,
      }"
      @confirm="publish"
      ><t-alert
        :theme="state.checkCurrentAt(clock) ? 'success' : 'warning'"
        :message="
          check?.status === 'PASS'
            ? state.checkCurrentAt(clock) ? '检查通过，可确认发布' : '检查已过期或草稿有变化，请重新检查'
            : '发布检查存在阻塞项'
        " />
      <div class="detail-list publish-check-summary">
        <div>
          <span>配置完整性</span><strong>名称、单主模型与提示词</strong>
        </div>
        <div>
          <span>能力引用</span
          ><strong
            >{{ config.capability_refs.asset_refs.length }}项资产 /
            {{ config.capability_refs.service_refs.length }}项服务<span v-if="config.capability_refs.mcp_tools?.length"> / {{ config.capability_refs.mcp_tools.length }}项工具</span></strong
          >
        </div>
        <div>
          <span>生效规则</span
          ><strong>产生不可变快照；下一轮使用当前发布</strong>
        </div>
      </div>
      <p v-for="issue in check?.issues" :key="issue" class="warning-text">
        {{ issue }}
      </p>
      <p v-if="check?.valid_until" class="meta">检查有效至 {{ formatDateTime(check.valid_until, preferences.timezone) }}</p>
      <section v-if="state.review" class="publish-review publish-review-panel">
        <header class="publish-review-heading">
          <div>
            <span>发布检查</span>
            <h2>本次发布变更</h2>
          </div>
          <span class="badge">不可变快照</span>
        </header>
        <div class="detail-list">
          <div><span>对比基线</span><strong>{{ state.review.firstPublication ? "首次发布 · 尚无线上的发布版本" : state.review.currentReleaseId }}</strong></div>
          <div><span>检查草稿版本</span><strong>{{ state.review.revision }}</strong></div>
        </div>
        <p class="muted">以下是本次检查时的配置快照。草稿或当前发布变化后需重新检查；确认前线上配置保持不变。</p>
        <div v-if="state.review.rows.length" class="publish-review-scroll">
          <table class="data-table publish-review-table" aria-label="发布配置变更"><thead><tr><th scope="col">配置项</th><th scope="col">当前发布</th><th scope="col">本次发布</th></tr></thead>
            <tbody><tr v-for="row in state.review.rows" :key="row.label"><td>{{ row.label }}</td><td>{{ row.before || "（空）" }}</td><td>{{ row.after || "（空）" }}</td></tr></tbody>
          </table>
        </div>
        <t-alert v-else theme="info" message="配置与当前发布一致，确认仍会产生新发布版本。" />
      </section>
      <label class="field-label">发布说明</label
      ><t-textarea v-model="releaseNote" /><t-alert
        class="spaced"
        theme="info"
        message="发布不会自动授予使用权。用户和应用的资源权限仍须由企业管理员配置。"
    /></accessible-drawer>
  </section>
  <section v-else><t-alert v-if="error" theme="error" :message="error" /><t-button v-if="error" @click="reloadDraft">重新加载草稿</t-button><t-loading v-else :loading="true" text="正在读取应用配置" /></section>
  <accessible-dialog
    :visible="unsavedPrompt.visible"
    :label="unsavedPromptTitle"
    :header="unsavedPromptTitle"
    theme="warning"
    :confirm-btn="{ content: unsavedPromptConfirmLabel }"
    :cancel-btn="{ content: '继续编辑' }"
    :close-on-overlay-click="false"
    :close-on-esc-keydown="true"
    @confirm="resolveUnsavedPrompt(true)"
    @cancel="resolveUnsavedPrompt(false)"
    @update:visible="onUnsavedPromptVisible"
  >
    <p>{{ unsavedPromptBody }}</p>
  </accessible-dialog>
</template>
<script setup lang="ts">
import { formatDateTime } from "../dateTime";
import MCPToolPicker from "../components/MCPToolPicker.vue";
import { useCognaraAuth } from "../stores/auth";
const preferences = useCognaraAuth();
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Checkbox as TCheckbox } from "tdesign-vue-next/es/checkbox";
import { CheckboxGroup as TCheckboxGroup } from "tdesign-vue-next/es/checkbox";
import { Form as TForm } from "tdesign-vue-next/es/form";
import { FormItem as TFormItem } from "tdesign-vue-next/es/form";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { Select as TSelect } from "tdesign-vue-next/es/select";
import { TabPanel as TTabPanel } from "tdesign-vue-next/es/tabs";
import { Tag as TTag } from "tdesign-vue-next/es/tag";
import { Textarea as TTextarea } from "tdesign-vue-next/es/textarea";
import { ref, computed, nextTick, onMounted, onUpdated, onBeforeUnmount, reactive, watch } from "vue";
import { useRoute, useRouter, onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";
import { MessagePlugin } from "tdesign-vue-next/es/message";
import { ApplicationDraft } from "../applicationDraft";
import { loadAllOptions } from "../applicationOptions";
import { serviceKey, toggleServiceVersion, resolveServiceSelection } from "../capabilitySelection";
import { assetCatalogMeta, assetTagLabel } from "../assetCatalogLabel";
import { api, prefix, formatAPIError, isFailClosedStatus } from "../api";
import {
  classifyPickerFailure,
  filterPickerRows,
  pickerEmptyPresentation,
  type PickerKind,
} from "../editorPicker";
import { RequestGeneration } from "../requestGeneration";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
import AccessibleTabs from "../components/AccessibleTabs.vue";
import AccessibleDrawer from "../components/AccessibleDrawer.vue";
import AccessibleDialog from "../components/AccessibleDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import { labelNativeFormControls } from "../formLabels";
import { UnsavedChangesPrompt } from "../unsavedChangesPrompt";
import type { Config, Asset, Service } from "../types";
const FALLBACK_ASSET_NAMES: Record<string, string> = {
  "inventory-policy": "渠道库存管理制度",
  "chip-gap-metric": "物料原始缺口",
};
const configGroups = [
  { id: "basic", tabLabel: "基本信息", heading: "基础信息", description: "定义应用名称和业务用途，帮助使用者理解应用边界。" },
  { id: "model", tabLabel: "模型与提示词", heading: "模型与提示词", description: "选择一个主模型并配置受控运行指令；业务数值仍由服务计算。" },
  { id: "refs", tabLabel: "能力引用", heading: "能力引用", description: "显式选择可引用资产、服务版本和工具；引用不等于使用授权。" },
  { id: "conversation", tabLabel: "对话默认项", heading: "对话默认项", description: "配置进入应用后的欢迎语与建议问题。" },
] as const;
const modelOptions = ref([
  { label: "确定性验证 · 不调用模型", value: "validation-only" },
]);
const route = useRoute(),
  router = useRouter(),
  tab = ref("basic"),
  showAllConfig = ref(true),
  activeConfigGroup = ref<(typeof configGroups)[number]["id"]>("basic"),
  publishVisible = ref(false),
  releaseNote = ref(""),
  pickerVisible = ref(false),
  pickerLoading = ref(false),
  pickerDenied = ref(false),
  pickerError = ref(""),
  pickerKind = ref<PickerKind>("assets"),
  pickerQuery = ref(""),
  pickerSearchHost = ref<HTMLElement | null>(null),
  selected = ref<string[]>([]),
  assets = ref<Asset[]>([]),
  services = ref<Service[]>([]);
const pickerOpener = ref<HTMLElement | null>(null);
const visibleConfigGroups = computed(() => showAllConfig.value
  ? configGroups
  : configGroups.filter(group => group.id === tab.value));
watch(pickerVisible, (open) => {
  if (open) return;
  const restore = pickerOpener.value;
  pickerOpener.value = null;
  void nextTick(() => {
    if (restore?.isConnected) restore.focus();
  });
});
function focusConfigHeading(event: MouseEvent, groupId: (typeof configGroups)[number]["id"]) {
  activeConfigGroup.value = groupId;
  const link = event.currentTarget as HTMLAnchorElement;
  const heading = document.getElementById(link.hash.slice(1));
  heading?.focus({ preventScroll: true });
  heading?.scrollIntoView({ block: "start" });
}
const editorRoute=route.fullPath, appId=String(route.params.appId), appPath=prefix+`/apps/${encodeURIComponent(appId)}`;
const pageController = new AbortController();
let pickerController: AbortController | null = null;
const editorRoot = ref<HTMLElement | null>(null);
const modelRequests = new RequestGeneration();
const pickerRequests = new RequestGeneration();
const unsavedPrompt = reactive(new UnsavedChangesPrompt());
const unsavedPromptTitle = computed(() =>
  unsavedPrompt.reason === "reload" ? "重新加载未保存草稿？" : "离开未保存草稿？",
);
const unsavedPromptConfirmLabel = computed(() =>
  unsavedPrompt.reason === "reload" ? "重新加载" : "放弃修改并离开",
);
const unsavedPromptBody = computed(() =>
  unsavedPrompt.reason === "reload"
    ? "重新加载会替换当前未保存的草稿输入。"
    : "当前草稿尚未保存，离开后这些修改将丢失。",
);
const state=reactive(new ApplicationDraft({
  read:()=>api(appPath,{signal:pageController.signal}),
  save:payload=>api(appPath,{method:"PUT",body:JSON.stringify(payload),signal:pageController.signal}),
  check:payload=>api(appPath+"/release-checks",{method:"POST",body:JSON.stringify(payload),signal:pageController.signal}),
  publish:payload=>api(appPath+"/releases",{method:"POST",body:JSON.stringify(payload),signal:pageController.signal}),
}));
const application=computed(()=>state.application), config=computed({get:()=>state.config,set:(value:Config)=>{state.config=value}}),
 error=computed({get:()=>state.error,set:(value:string)=>{state.error=value}}), dirty=computed(()=>state.dirty), saved=computed(()=>state.saved&&!state.dirty), saving=computed(()=>state.saving),checking=computed(()=>state.checking),publishing=computed(()=>state.publishing),check=computed(()=>state.checkResult);
const modelError=ref(""), clock=ref(Date.now());let clockTimer:ReturnType<typeof setInterval>|undefined;
const availableModels=computed(()=>modelOptions.value.some(model=>model.value===config.value.model_prompt.model_id)?modelOptions.value:[...modelOptions.value,{label:"已配置模型 · "+config.value.model_prompt.model_id,value:config.value.model_prompt.model_id,disabled:true}]);
const serviceReferences = computed(() => [
  ...config.value.capability_refs.service_refs,
  ...services.value.map(s => ({service_id:s.service_id,version:s.service_version})),
]);
const assetPickerHint = computed(() => {
  const sources = [...new Set(assets.value.map((a) => a.data_source).filter(Boolean))];
  if (sources.includes("ABC_A4")) {
    return "目录含认知平台 A4 资产；发布与运行时仍经 D/E 重新鉴权。";
  }
  return "仅展示当前有权发现的资产；运行时仍重新鉴权。";
});
const pickerRows = computed(() => {
  if (pickerDenied.value) return [];
  const rows = pickerKind.value === "assets"
    ? assets.value.map(a => ({id:a.asset_id,name:a.name,description:assetCatalogMeta(a)||a.summary}))
    : services.value.map(s => ({id:serviceKey({service_id:s.service_id,version:s.service_version}),name:s.name,description:s.service_version + " · 内部应用渠道"}));
  const existing = pickerKind.value === "assets"
    ? config.value.capability_refs.asset_refs.map(ref => ({id:ref.asset_id,name:ref.asset_id,description:"已有引用 · 未在可发现目录返回；发布时仍需检查"}))
    : config.value.capability_refs.service_refs.map(ref => ({id:serviceKey(ref),name:ref.service_id,description:ref.version + " · 已有引用；发布时仍需检查"}));
  const known = new Set(rows.map(row=>row.id));
  return filterPickerRows(
    [...rows, ...existing.filter((row) => !known.has(row.id))],
    pickerQuery.value,
  );
});
const pickerEmptyState = computed(() =>
  pickerEmptyPresentation({
    loading: pickerLoading.value,
    denied: pickerDenied.value,
    error: pickerVisible.value ? pickerError.value : "",
    query: pickerQuery.value,
    rowCount: pickerRows.value.length,
  }),
);
const pickerSurfaceMessage = computed(() => {
  if (!pickerError.value) return "";
  if (pickerDenied.value) {
    return `能力目录不可用：${pickerError.value}`;
  }
  return `能力目录加载失败：${pickerError.value}`;
});
function togglePicker(id:string, checked:boolean) {
  selected.value = pickerKind.value === "services"
    ? toggleServiceVersion(selected.value,id,checked,serviceReferences.value)
    : checked ? [...new Set([...selected.value,id])] : selected.value.filter(value=>value!==id);
}
function assetTag(id: string) {
  return assetTagLabel(id, assets.value, FALLBACK_ASSET_NAMES);
}
async function loadModels(){
  const request=modelRequests.begin();
  if(request===null)return;
  modelError.value="";
  try{
    const data=await api(prefix+"/models",{signal:pageController.signal});
    if(!modelRequests.isCurrent(request))return;
    modelOptions.value=data.items.map((m:any)=>({label:m.name,value:m.id,disabled:m.id!=="validation-only"&&!m.credential_configured}));
  }
  catch(e){
    if(pageController.signal.aborted||!modelRequests.isCurrent(request))return;
    if(isFailClosedStatus(e)){
      modelOptions.value=[{label:"确定性验证 · 不调用模型",value:"validation-only"}];
    }
    modelError.value="模型目录读取失败："+formatAPIError(e);
  }
}
function labelEditorControls() {
  labelNativeFormControls(editorRoot.value);
}
function warnBeforeUnload(event: BeforeUnloadEvent) {
  if (!dirty.value) return;
  event.preventDefault();
  event.returnValue = "";
}
onMounted(()=>{
  window.addEventListener("beforeunload", warnBeforeUnload);
  void nextTick(labelEditorControls);
  void state.load().finally(labelEditorControls);
  void loadModels();
  clockTimer=setInterval(()=>{clock.value=Date.now()},1000);
});
onUpdated(() => {
  void nextTick(labelEditorControls);
});
function cancelPicker() {
  const wasVisible = pickerVisible.value;
  pickerRequests.invalidate();
  pickerController?.abort();
  pickerController = null;
  pickerLoading.value = false;
  pickerVisible.value = false;
  pickerDenied.value = false;
  pickerError.value = "";
  // Failed open keeps pickerOpener for retry restore; clear it when canceling
  // without an open drawer so tab/section jumps do not revive a stale target.
  if (!wasVisible) pickerOpener.value = null;
}
watch(tab, cancelPicker);
watch(activeConfigGroup, cancelPicker);
watch(showAllConfig, (enabled) => {
  cancelPicker();
  if (enabled) activeConfigGroup.value = tab.value as (typeof configGroups)[number]["id"];
});
onBeforeUnmount(()=>{
  window.removeEventListener("beforeunload", warnBeforeUnload);
  unsavedPrompt.settle(false);
  clearInterval(clockTimer);
  modelRequests.dispose();
  cancelPicker();
  pickerRequests.dispose();
  publishVisible.value = false;
  pageController.abort();
  state.invalidate();
});
watch(
  () => [
    error.value,
    modelError.value,
    pickerError.value,
    state.conflict ? "当前草稿或发布已被修改，请重新加载后核对" : "",
  ],
  values => {
    const message = values.find(value => typeof value === "string" && value.trim());
    if (message) announceAssertive(message);
  },
);
watch(
  () => saved.value,
  savedValue => {
    if (savedValue) announcePolite("草稿已保存，当前线上发布未改变");
  },
);
function askUnsaved(reason: "leave" | "reload") {
  if (unsavedPrompt.pending) return Promise.resolve(false);
  return unsavedPrompt.ask(reason);
}
function resolveUnsavedPrompt(allowed: boolean) {
  unsavedPrompt.settle(allowed);
}
function onUnsavedPromptVisible(value: boolean) {
  if (!value) unsavedPrompt.settle(false);
}
function confirmNavigation() {
  return !dirty.value || askUnsaved("leave");
}
onBeforeRouteLeave(confirmNavigation);onBeforeRouteUpdate(confirmNavigation);
async function reloadDraft(){
  if(dirty.value&&!await askUnsaved("reload"))return;
  publishVisible.value=false;pickerVisible.value=false;await state.load();
}
async function save(){await state.save();}
async function checkPublish(){if(await state.checkPublish())publishVisible.value=true;}
async function publish(){
  const released=await state.publish(releaseNote.value);if(!released||route.fullPath!==editorRoute)return;
  publishVisible.value=false;
  if(state.dirty){
    const message="发布已完成，当前仍有未保存修改";
    MessagePlugin.warning(message);
    announcePolite(message);
    return;
  }
  const message="应用已发布；使用授权独立管理";
  MessagePlugin.success(message);
  announcePolite(message);
  router.push(`/build/apps/${appId}`);
}
async function loadOptions<T>(kind:string, key:(value:T)=>string, signal:AbortSignal=pageController.signal) {
  return loadAllOptions<T>(cursor => {
    const params = new URLSearchParams({limit:"100"});
    if (cursor !== null) params.set("cursor",cursor);
    return api(prefix + "/selectors/" + kind + "?" + params, {
      signal,
    });
  }, key);
}
async function openAssets() {
  await openPicker("assets");
}
async function openServices() {
  await openPicker("services");
}
async function openPicker(
  kind: PickerKind,
  options: { preserveOpener?: boolean } = {},
) {
  if (pickerLoading.value) return;
  // Capture before the async catalog load; Enter activation can blur the opener.
  // Retry must keep the original 选择资产/选择服务版本 button — the inline
  // 「重试加载」control unmounts when pickerError clears and must not become
  // the Esc restore target.
  if (!options.preserveOpener) {
    pickerOpener.value =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
  }
  pickerKind.value = kind;
  pickerQuery.value = "";
  pickerError.value = "";
  pickerDenied.value = false;
  // Load-first so slow-network section/tab switches can cancel before a drawer
  // mounts (R03). Open only after pickerLoading clears so the search input is
  // enabled for AccessibleDrawer initial focus.
  const loaded = await loadPickerCatalog();
  if (!loaded) return;
  snapshotPickerSelection(kind);
  // Re-focus the stable opener before mounting so AccessibleDrawer captures it
  // (retry clears the ephemeral 重试加载 control and can leave focus on body).
  pickerOpener.value?.focus?.({ preventScroll: true });
  pickerVisible.value = true;
  await focusPickerSearch();
  announcePolite(
    kind === "assets" ? "认知资产目录已加载" : "服务版本目录已加载",
  );
}
function snapshotPickerSelection(kind: PickerKind) {
  selected.value =
    kind === "assets"
      ? config.value.capability_refs.asset_refs.map((x) => x.asset_id)
      : config.value.capability_refs.service_refs.map(serviceKey);
}
async function loadPickerCatalog() {
  const kind = pickerKind.value;
  const request = pickerRequests.begin();
  if (request === null) return false;
  pickerController?.abort();
  const controller = new AbortController();
  pickerController = controller;
  pickerLoading.value = true;
  pickerError.value = "";
  pickerDenied.value = false;
  try {
    if (kind === "assets") {
      const rows = await loadOptions<Asset>(
        "assets",
        (asset) => asset.asset_id,
        controller.signal,
      );
      if (
        pageController.signal.aborted ||
        controller.signal.aborted ||
        !pickerRequests.isCurrent(request)
      )
        return false;
      assets.value = rows;
    } else {
      const rows = await loadOptions<Service>(
        "services",
        (service) =>
          serviceKey({
            service_id: service.service_id,
            version: service.service_version,
          }),
        controller.signal,
      );
      if (
        pageController.signal.aborted ||
        controller.signal.aborted ||
        !pickerRequests.isCurrent(request)
      )
        return false;
      services.value = rows;
    }
    return true;
  } catch (e) {
    if (
      pageController.signal.aborted ||
      controller.signal.aborted ||
      !pickerRequests.isCurrent(request)
    )
      return false;
    const classified = classifyPickerFailure(e);
    pickerDenied.value = classified.denied;
    pickerError.value = classified.message;
    if (classified.denied) {
      if (kind === "assets") assets.value = [];
      else services.value = [];
      pickerVisible.value = false;
    }
    return false;
  } finally {
    if (pickerController === controller) pickerController = null;
    if (pickerRequests.isCurrent(request)) pickerLoading.value = false;
  }
}
function retryPickerCatalog() {
  if (pickerLoading.value) return;
  void loadPickerCatalog();
}
function retryPickerOpen() {
  if (pickerLoading.value) return;
  void openPicker(pickerKind.value, { preserveOpener: true });
}
async function focusPickerSearch() {
  for (let attempt = 0; attempt < 8; attempt++) {
    await nextTick();
    const input = pickerSearchHost.value?.querySelector("input");
    if (input && !input.disabled) {
      input.focus();
      if (document.activeElement === input) return;
    }
    await new Promise((resolve) => requestAnimationFrame(() => resolve(undefined)));
  }
}
function clearPickerSearch() {
  if (!pickerQuery.value.trim()) {
    void focusPickerSearch();
    return;
  }
  pickerQuery.value = "";
  void focusPickerSearch();
  announcePolite("能力筛选条件已清除");
}
function confirmPicker() {
  if (state.busy || pickerLoading.value || pickerDenied.value) return;
  try {
    if (pickerKind.value === "assets")
      config.value.capability_refs.asset_refs = selected.value.map(
        (asset_id) => ({ asset_id }),
      );
    else
      config.value.capability_refs.service_refs = resolveServiceSelection(
        selected.value,
        serviceReferences.value,
      );
    pickerVisible.value = false;
  } catch (e) {
    error.value = (e as Error).message;
  }
}
</script>

<style scoped>
.editor-title-row {
  display:flex;
  align-items:center;
  flex-wrap:wrap;
  gap:9px;
}
.editor-title-row h1 { margin:0; }
.editor-actions {
  flex-wrap:wrap;
  justify-content:flex-end;
}
.config-view-controls {
  display:flex;
  flex-wrap:wrap;
  align-items:center;
  gap:8px 16px;
  margin-top:20px;
}
.config-tabs { flex:1 1 auto; min-width:0; }
.config-view-toggle { margin-inline-start:auto; }
.config-panel--all { display:grid; gap:16px; margin-top:12px; }
.config-section-nav { display:flex; flex-wrap:wrap; gap:8px 16px; margin-top:12px; }
.config-section-nav a { padding:4px 0; color:var(--td-brand-color); }
.config-panel--all h2 { scroll-margin-top:16px; }
.config-panel--all .form-panel { margin-top:0; min-height:0; }
.form-panel {
  padding:0;
  overflow:hidden;
  border-color:#e2e8f1;
  border-radius:14px;
  background:#fff;
  box-shadow:0 10px 30px rgba(31,50,92,.04);
}
.config-section-heading {
  padding:20px 24px;
  border-bottom:1px solid #e8ecf3;
  background:linear-gradient(135deg,#f8faff,#fff);
}
.config-section-heading h2 { margin:0 0 4px; font-size:17px; }
.config-section-heading p { margin:0; color:#6d7788; font-size:12px; line-height:1.6; }
.form-panel :deep(.t-form) {
  max-width:none;
  padding:26px 28px 30px;
}
.config-boundary {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: 12px;
  margin-top: 16px;
  padding: 18px 20px;
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  background: var(--surface-subtle);
}
.config-boundary-mark {
  display: grid;
  width: 24px;
  height: 24px;
  place-items: center;
  border-radius: 50%;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 13px;
  font-weight: 700;
}
.config-boundary h2 {
  margin: 0 0 5px;
  color: var(--text-primary);
  font-size: 14px;
}
.config-boundary p {
  margin: 0;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.75;
}
.reference-empty {
  width:100%;
  margin:0;
  padding:11px 12px;
  border:1px dashed #d9dfea;
  border-radius:8px;
  color:#7a8494;
  font-size:12px;
}
.capability-options {
  width:100%;
  padding:14px;
  border:1px solid #e5e9f1;
  border-radius:10px;
  background:#fafbfe;
}
.picker-toolbar {
  display:flex;
  align-items:center;
  gap:12px;
  padding-bottom:14px;
  border-bottom:1px solid #edf0f4;
}
.picker-search-host { flex:1; min-width:0; }
.picker-search { width:100%; }
.picker-count {
  flex:0 0 auto;
  padding:5px 9px;
  border-radius:999px;
  background:#eef3ff;
  color:#3154c7;
  font-size:11px;
  font-weight:600;
}
.picker-empty {
  margin-top:18px;
  border:1px dashed #d9dfea;
  border-radius:10px;
  background:#fafbfe;
}
.picker-body {
  min-height:160px;
}
.publish-check-summary {
  margin:16px 0 20px;
  padding:0 16px;
  border:1px solid #e5e9f1;
  border-radius:11px;
  background:#fafbfe;
}
.publish-review-panel {
  padding:18px;
  border:1px solid #e2e8f1;
  border-radius:12px;
  background:#fff;
}
.publish-review-heading {
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:16px;
  margin-bottom:14px;
}
.publish-review-heading > div > span {
  color:#6d7788;
  font-size:10px;
  font-weight:700;
  letter-spacing:.07em;
  text-transform:uppercase;
}
.publish-review-heading h2 { margin:3px 0 0; }
.publish-review { margin: 20px 0; }
.publish-review-scroll { max-height: 360px; overflow: auto; }
.publish-review-table { table-layout: fixed; }
.publish-review-table th:first-child { width: 100px; }
.publish-review-table td { white-space: pre-wrap; overflow-wrap: anywhere; vertical-align: top; }
@media (max-width:720px) {
  .editor-actions {
    width:100%;
    justify-content:flex-start;
  }
  .editor-actions .t-button { flex:1 1 140px; }
  .config-view-controls { margin-top:14px; }
  .config-section-heading { padding:17px; }
  .form-panel :deep(.t-form) { padding:20px 16px 24px; }
  .config-section-nav { gap:6px 12px; }
  .config-section-nav a { font-size:13px; }
  .picker-toolbar { align-items:stretch; flex-direction:column; }
  .picker-count { align-self:flex-start; }
  .picker-body { min-height:220px; }
  .picker-empty { margin-inline:0; }
}
@media (max-width:390px) {
  .editor-actions .t-button { flex:1 1 100%; }
  .config-section-heading { padding:14px; }
  .form-panel :deep(.t-form) { padding:16px 12px 20px; }
  .config-section-nav { gap:4px 10px; }
  .config-section-nav a { min-height:32px; display:inline-flex; align-items:center; }
  .config-boundary { padding:14px 12px; }
  .capability-options { padding:10px; }
}
</style>

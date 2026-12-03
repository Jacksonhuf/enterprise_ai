<template>
  <section ref="settingsRoot" :aria-busy="initialLoading || form.loading || form.saving || !!testing">
    <header class="page-header">
      <div>
        <span class="settings-eyebrow">设置中心</span>
        <h1>{{ title }}</h1>
        <p class="muted">企业级连接、能力与个人偏好</p>
      </div>
      <div v-if="editable" class="header-actions settings-actions" role="group" aria-label="设置操作"><t-button variant="outline" :disabled="form.loading || form.saving" @click="reload">重新加载</t-button><t-button theme="primary" :loading="form.saving" :disabled="!form.canSave" @click="save">保存</t-button></div>
    </header>
    <t-alert v-if="section === 'general' && auth.preferencesError" theme="warning" :message="'界面偏好应用失败：' + auth.preferencesError"><template #operation><t-button variant="text" @click="auth.refreshPreferences()">重试应用</t-button></template></t-alert>
    <div class="settings-layout">
      <nav class="settings-nav" aria-label="设置分区">
        <section v-for="group in sectionGroups" :key="group.label" class="settings-group">
          <span class="settings-group-label">{{ group.label }}</span>
          <router-link
            v-for="item in group.items"
            :key="item.key"
            :to="'/settings/' + item.key"
          >{{ item.label }}</router-link>
        </section>
      </nav>
      <div class="panel">
        <header class="settings-section-intro">
          <div>
            <span>{{ (editable || (auth.hostModelsEnabled && section === "models")) ? "可编辑配置" : "服务端配置" }}</span>
            <h2>{{ title }}</h2>
            <p>{{ editable ? "修改后保存会创建新版本；服务器冲突时保留当前输入并要求重新核对。" : auth.hostModelsEnabled && section === "models" ? "当前工作区模型可用于应用配置和对话。" : "本页展示当前环境支持的配置状态。" }}</p>
          </div>
          <span class="settings-mode" :class="settingsMode.tone">{{ settingsMode.label }}</span>
        </header>
        <t-loading v-if="initialLoading" size="small" text="正在读取配置" />
        <t-alert v-if="error || form.error" theme="error" :message="error || form.error"><template #operation><t-button v-if="canRetryLoad" variant="text" :loading="initialLoading || form.loading" @click="reload">重试加载</t-button></template></t-alert><template
          v-if="editable"
          ><t-loading :loading="form.loading"><t-form label-align="top" :disabled="!form.loaded || form.loading || form.saving"
            ><t-form-item v-for="f in fields" :key="f.key" :label="f.label"
              ><t-select v-if="f.key === 'language'" v-model="form.values[f.key]" :options="[{label:'简体中文',value:'zh-CN'},{label:'英语',value:'en-US'}]" clearable />
              <t-select v-else-if="f.key === 'density'" v-model="form.values[f.key]" :options="[{label:'标准',value:'comfortable'},{label:'紧凑',value:'compact'}]" clearable />
              <t-textarea v-else-if="f.key === 'notice'" v-model="form.values[f.key]" :maxlength="512" :placeholder="f.placeholder"
                aria-label="企业公告" />
              <t-input v-else v-model="form.values[f.key]" :maxlength="f.key === 'display_name' ? 80 : 512" :placeholder="f.placeholder"
                :aria-label="f.label" /></t-form-item></t-form></t-loading
          ><t-alert v-if="form.conflict" class="spaced" theme="warning" message="服务器配置已变更。当前输入已保留，请重新加载后核对再保存。" /><t-alert
            theme="info"
             :message="section === 'general' ? '界面密度和时区保存后生效；清空时区使用浏览器时区。语言目前仅保存偏好。' : section === 'public' ? '企业公告保存后可在平台运行与运营的公共配置中查看；尚未提供面向所有用户的公告分发。' : '仅保存本地验证环境的非敏感偏好。'" /></template
        ><template v-else-if="['models', 'model-catalog'].includes(section)"
          ><h2>模型配置</h2>
          <p class="muted">
            {{ auth.hostModelsEnabled ? "可配置当前工作区模型，并写入或轮换凭证。" : "模型由服务端配置，密钥通过环境变量引用，不返回浏览器。" }}
          </p>
          <HostModelSettings v-if="auth.hostModelsEnabled && auth.isAdmin && section === 'models'"
            :models="hostModelOptions" @changed="reloadHostModels" />
          <div v-for="m in models" :key="m.id" class="settings-model-row">
            <span class="model-mark" aria-hidden="true">模</span>
            <div class="model-copy">
              <strong>{{ m.name }}</strong>
              <span class="model-status" :class="modelTone(m)">{{ modelStatus(m) }}</span>
            </div>
            <t-button
              v-if="m.id !== 'validation-only'"
              :disabled="!m.credential_configured || (!!testing && testing !== m.id)"
              :loading="testing === m.id"
              @click="testModel(m.id)"
              >测试连接</t-button
            >
          </div>
          <EmptyState
            v-if="!initialLoading && !error && !models.length"
            compact
            title="当前没有可用模型"
            description="模型由服务端配置；完成服务端接入后，可用模型会显示在这里。"
          />
          <t-alert
            v-if="models.length"
            class="spaced"
            theme="info"
            message="测试成功表示模型响应有效；应用仍须选择该模型并重新发布。" /></template
        ><template v-else-if="section === 'mcp' && auth.hostMCPEnabled">
          <HostMCPSettings />
          </template
        ><template v-else
          ><h2>{{ title }}</h2>
          <p class="muted">沿用已有组件组织配置，真实提供方尚未接入。</p>
          <div class="connection-empty">
            <span class="badge warning">尚未连接</span>
            <h3>等待接入真实服务</h3>
            <p>当前不保存密钥、不测试虚假连接、不启用未经验证的能力。</p>
          </div>
          <t-alert
            theme="warning"
            message="MCP、网页搜索、文档解析与Python技能沙箱当前未启用。"
        /></template>
      </div>
    </div>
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
  </section>
</template>
<script setup lang="ts">
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Form as TForm } from "tdesign-vue-next/es/form";
import { FormItem as TFormItem } from "tdesign-vue-next/es/form";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { Select as TSelect } from "tdesign-vue-next/es/select";
import { Textarea as TTextarea } from "tdesign-vue-next/es/textarea";
import { ref, computed, reactive, nextTick, onMounted, onBeforeUnmount, onUpdated, watch } from "vue";
import { useRoute, onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";
import { MessagePlugin } from "tdesign-vue-next/es/message";
import { api, prefix, formatAPIError } from "../api";
import { SettingsDraft, settingsMode as settingsModeState, shouldClearSettingsData } from "../settingsDraft";
import { RequestGeneration } from "../requestGeneration";
import { announceAssertive, announcePolite, clearAnnouncements } from "../liveAnnouncements";
import HostMCPSettings from "../components/HostMCPSettings.vue";
import HostModelSettings from "../components/HostModelSettings.vue";
import AccessibleDialog from "../components/AccessibleDialog.vue";
import EmptyState from "@/components/EmptyState.vue";
import { UnsavedChangesPrompt } from "../unsavedChangesPrompt";
import { labelNativeFormControls } from "../formLabels";

import { useCognaraAuth } from "../stores/auth";
const models = ref<any[]>([]),
  testing = ref("");
const hostModelOptions = computed(() => models.value
  .filter(model => model.id.startsWith("weknora:"))
  .map(model => ({ id: model.id.slice("weknora:".length), name: model.name })));
const pageController=new AbortController();
const initialRequests=new RequestGeneration();
const testRequests=new RequestGeneration();
let testController:AbortController|null=null;
const route = useRoute(),
  auth = useCognaraAuth(),
  error = ref(""),
  initialLoading = ref(false);
const settingsRoot = ref<HTMLElement | null>(null);
const unsavedPrompt = reactive(new UnsavedChangesPrompt());
const unsavedPromptTitle = computed(() =>
  unsavedPrompt.reason === "reload" ? "重新加载未保存设置？" : "离开未保存设置？",
);
const unsavedPromptConfirmLabel = computed(() =>
  unsavedPrompt.reason === "reload" ? "重新加载" : "离开",
);
const unsavedPromptBody = computed(() =>
  unsavedPrompt.reason === "reload"
    ? "重新加载会替换当前未保存的输入。"
    : "当前输入尚未保存，离开后这些修改将丢失。",
);
function labelSettingsControls() {
  labelNativeFormControls(settingsRoot.value);
}
const sections: Record<string, string> = {
  models: "模型配置",
  "model-catalog": "模型目录",
  mcp: "MCP工具",
  skills: "技能管理",
  websearch: "网页搜索",
  credentials: "凭据管理",
  storage: "对象存储",
  vectorstore: "向量存储",
  queues: "任务队列",
  system: "系统设置",
  tenant: "企业设置",
  "api-keys": "API密钥",
  public: "公共配置",
  profile: "个人资料",
  general: "通用偏好",
};
const section = computed(() => String(route.params.section)),
  title = computed(() => sections[section.value] || "配置不存在"),
  editable = computed(() =>
    ["profile", "general", "public"].includes(section.value),
  ),
  sectionGroups = computed(() => {
    const groups = [
      { label:"个人", items:[{ key:"profile", label:"个人资料" },{ key:"general", label:"通用偏好" }] },
    ];
    if(!auth.isAdmin)return groups;
    groups.push(
      { label:"模型", items:[{ key:"models", label:"模型配置" },{ key:"model-catalog", label:"模型目录" }] },
      { label:"企业与运营", items:[{ key:"public", label:"公共配置" },{ key:"tenant", label:"企业设置" },{ key:"system", label:"系统设置" },{ key:"api-keys", label:"API密钥" },{ key:"credentials", label:"凭据管理" }] },
      { label:"能力接入", items:[{ key:"mcp", label:"MCP工具" },{ key:"skills", label:"技能管理" },{ key:"websearch", label:"网页搜索" },{ key:"storage", label:"对象存储" },{ key:"vectorstore", label:"向量存储" },{ key:"queues", label:"任务队列" }] },
    );
    return groups;
  }),
  fields = computed(() =>
    section.value === "profile"
      ? [
          {
            key: "display_name",
            label: "显示名称",
            placeholder: "填写显示名称",
          },
        ]
      : section.value === "public"
        ? [{ key: "notice", label: "企业公告", placeholder: "填写公共提示" }]
        : [
            { key: "language", label: "语言", placeholder: "zh-CN" },
            { key: "timezone", label: "时区", placeholder: "Asia/Shanghai" },
            { key: "density", label: "界面密度", placeholder: "comfortable" },
          ],
  );
const form=reactive(new SettingsDraft(section.value,
  ()=>api(prefix+"/settings/"+section.value,{signal:pageController.signal}),
  payload=>api(prefix+"/settings/"+section.value,{method:"PUT",body:JSON.stringify(payload),signal:pageController.signal}),
));
const settingsMode = computed(() =>
  settingsModeState({
    editable: editable.value,
    loading: form.loading,
    loaded: form.loaded,
    conflict: form.conflict,
    dirty: form.dirty,
  }),
);
const canRetryLoad = computed(() =>
  !initialLoading.value &&
  !form.loading &&
  (Boolean(error.value) || (Boolean(form.error) && !form.loaded)),
);
async function reloadHostModels() {
  await loadPage();
  await auth.refreshRuntime().catch(() => undefined);
}
async function loadPage() {
  error.value = "";
  if (editable.value) {
    await form.load();
    if (!form.error) {
      clearAnnouncements();
      announcePolite("设置已加载");
    }
    return;
  }
  const request = initialRequests.begin();
  if (request === null) return;
  initialLoading.value = true;
  try {
    let loadedModels: any[] | null = null;
    if (["models", "model-catalog"].includes(section.value)) {
      const loaded = await api(prefix + "/models", { signal: pageController.signal });
      if (!initialRequests.isCurrent(request)) return;
      loadedModels = loaded.items;
    }
    await api(prefix + "/settings/" + section.value, { signal: pageController.signal });
    if (!initialRequests.isCurrent(request)) return;
    if (loadedModels !== null) models.value = loadedModels;
    clearAnnouncements();
    announcePolite("设置已加载");
  } catch (e) {
    if (!pageController.signal.aborted && initialRequests.isCurrent(request)) {
      if (shouldClearSettingsData(e)) models.value = [];
      error.value = formatAPIError(e);
    }
  } finally {
    if (initialRequests.isCurrent(request)) initialLoading.value = false;
  }
}
onMounted(async()=>{
  window.addEventListener("beforeunload", warnBeforeUnload);
  await nextTick();
  labelSettingsControls();
  await loadPage();
});
onBeforeUnmount(()=>{
  window.removeEventListener("beforeunload", warnBeforeUnload);
  unsavedPrompt.settle(false);
  initialRequests.dispose();
  testRequests.dispose();
  testController?.abort();
  testController=null;
  pageController.abort();
  form.invalidate();
});
onUpdated(() => {
  void nextTick(labelSettingsControls);
});
watch(
  () => [error.value, form.error, auth.preferencesError],
  values => {
    const message = values.find(value => typeof value === "string" && value.trim());
    if (message) announceAssertive(message);
  },
);
function warnBeforeUnload(event: BeforeUnloadEvent) {
  if (!editable.value || !form.dirty) return;
  event.preventDefault();
  event.returnValue = "";
}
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
function confirmNavigation(){
  if (!editable.value || !form.dirty) return true;
  return askUnsaved("leave");
}
onBeforeRouteLeave(confirmNavigation);
onBeforeRouteUpdate(confirmNavigation);
async function reload(){
  if(editable.value&&form.dirty&&!await askUnsaved("reload"))return;
  await loadPage();
}
async function save(){
  error.value="";
  if(await form.save()){
    const message="配置已保存";
    MessagePlugin.success(message);
    announcePolite(message);
    if(section.value === "general")await auth.refreshPreferences();
    if(section.value === "profile")try{await auth.refreshProfile();}catch(e){error.value="配置已保存，账户信息刷新失败："+formatAPIError(e);}
  }
}
function modelStatus(m: any) {
  return (
    (
      {
        VALIDATION: "确定性验证",
        VERIFIED: "连接已验证",
        FAILED: "连接测试失败",
        NOT_TESTED: "尚未测试",
        MISSING_CREDENTIAL: "未设置服务端凭据",
      } as Record<string, string>
    )[m.status] || "未知状态"
  );
}
function modelTone(m:any){
  if(m.status==="VERIFIED"||m.status==="VALIDATION")return "success";
  if(m.status==="FAILED"||m.status==="MISSING_CREDENTIAL")return "danger";
  return "warning";
}
async function testModel(id: string) {
  const request=testRequests.begin();
  if(request===null)return;
  testController?.abort();
  const controller=new AbortController();
  testController=controller;
  testing.value = id;
  error.value = "";
  try {
    await api(prefix + "/models/" + id + "/test", {
      method:"POST",
      body:"{}",
      signal:controller.signal,
    });
    if(!testRequests.isCurrent(request))return;
    const loaded=await api(prefix+"/models",{signal:controller.signal});
    if(!testRequests.isCurrent(request))return;
    models.value = loaded.items.map((model: {id: string; status: string}) => model.id === id ? { ...model, status: "VERIFIED" } : model);
    if(!pageController.signal.aborted){
      const message="模型连接测试通过";
      MessagePlugin.success(message);
      announcePolite(message);
    }
  } catch (e) {
    if(controller.signal.aborted||!testRequests.isCurrent(request))return;
    error.value = formatAPIError(e);
    if (shouldClearSettingsData(e)) {
      models.value = [];
      return;
    }
    try {
      const loaded=await api(prefix + "/models",{signal:controller.signal});
      if(testRequests.isCurrent(request))models.value = loaded.items;
    } catch { /* Keep the original connection error visible. */ }
  } finally {
    if(testRequests.isCurrent(request)){
      testController=null;
      testing.value = "";
    }
  }
}
</script>

<style scoped>
.settings-eyebrow {
  display:block;
  margin-bottom:4px;
  color:#68758b;
  font-size:10px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.settings-layout { gap:20px; align-items:start; }
.settings-actions {
  flex-wrap:wrap;
  justify-content:flex-end;
}
.settings-nav {
  position:sticky;
  top:58px;
  padding:12px;
  border:1px solid #e3e8f1;
  border-radius:12px;
  background:linear-gradient(180deg,#fbfcff,#f7f9fd);
}
.settings-group {
  display:flex;
  flex-direction:column;
  gap:2px;
  margin-bottom:14px;
}
.settings-group:last-child { margin-bottom:0; }
.settings-group-label {
  padding:7px 10px 5px;
  color:#7a8494;
  font-size:10px;
  font-weight:700;
  letter-spacing:.06em;
  text-transform:uppercase;
}
.settings-nav a {
  padding:8px 10px;
  border-radius:7px;
  color:#465268;
  transition:background .15s ease,color .15s ease;
}
.settings-nav a:hover { background:#eef2f8; }
.settings-nav .router-link-active {
  color:#3154c7;
  background:#eaf0ff;
  font-weight:600;
}
.settings-nav a:focus-visible {
  outline:2px solid #8aa0e6;
  outline-offset:1px;
}
.settings-nav + .panel { min-width:0; }
.panel {
  border-color:#e3e8f1;
  border-radius:14px;
  box-shadow:0 9px 28px rgba(31,50,92,.04);
}
.settings-section-intro {
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:18px;
  margin:-24px -24px 22px;
  padding:18px 22px;
  border-bottom:1px solid #e8ecf3;
  background:linear-gradient(135deg,#f8faff,#fff);
}
.settings-section-intro > div > span {
  color:#6d7788;
  font-size:10px;
  font-weight:700;
  letter-spacing:.07em;
  text-transform:uppercase;
}
.settings-section-intro h2 { margin:4px 0 5px; font-size:18px; }
.settings-section-intro p { margin:0; color:#6d7788; font-size:12px; line-height:1.6; }
.settings-mode {
  flex:0 0 auto;
  padding:4px 9px;
  border-radius:999px;
  background:#f1f3f6;
  color:#667085;
  font-size:11px;
  font-weight:600;
}
.settings-mode.loading { background:#eef3ff; color:#3154c7; }
.settings-mode.warning { background:#fff6e6; color:#9a5b00; }
.settings-mode.pending { background:#eef3ff; color:#3154c7; }
.settings-mode.synced { background:#eaf7ef; color:#18794e; }
.settings-model-row {
  display:flex;
  align-items:center;
  gap:12px;
  margin-top:12px;
  padding:14px;
  border:1px solid #e5e9f1;
  border-radius:11px;
  background:#fff;
  transition:border-color .15s ease,box-shadow .15s ease;
}
.settings-model-row:hover {
  border-color:#cbd5ec;
  box-shadow:0 7px 20px rgba(31,50,92,.05);
}
.model-mark {
  display:grid;
  place-items:center;
  width:34px;
  height:34px;
  flex:0 0 34px;
  border-radius:10px;
  background:#eef3ff;
  color:#3154c7;
  font-size:11px;
  font-weight:700;
}
.model-copy { flex:1; min-width:0; }
.model-copy strong,
.model-status { display:block; }
.model-copy strong { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.model-status { margin-top:4px; font-size:11px; }
.model-status.success { color:#18794e; }
.model-status.warning { color:#9a5b00; }
.model-status.danger { color:#b42318; }
.connection-empty {
  margin-top:18px;
  border:1px dashed #d9dfea;
  border-radius:12px;
  background:linear-gradient(180deg,#fbfcff,#f7f9fd);
}
@media (max-width:900px) {
  .settings-nav { position:static; }
}
@media (max-width:640px) {
  .settings-actions {
    width:100%;
    justify-content:flex-start;
  }
  .settings-actions .t-button { flex:1 1 140px; }
  .settings-nav { flex-direction:column; overflow:visible; }
  .settings-section-intro {
    margin:-24px -24px 18px;
    padding:16px 18px;
  }
  .settings-model-row { align-items:flex-start; flex-wrap:wrap; }
  .settings-model-row :deep(.t-button) { margin-left:46px; }
}
</style>

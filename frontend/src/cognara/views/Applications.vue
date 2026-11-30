<template>
  <section :aria-busy="loading">
    <header class="page-header">
      <div>
        <h1>{{ manage ? "认知应用管理" : "应用" }}</h1>
        <p class="muted">
          {{
            manage
              ? "配置业务应用，分别管理草稿、发布与使用授权。"
              : "选择已发布且当前有权使用的应用。"
          }}
        </p>
      </div>
      <t-button v-if="manage" theme="primary" :disabled="creation.blocked" @click="creation.open()"
        >新建应用</t-button
      >
    </header>
    <t-alert v-if="creation.blocked && !creation.visible" theme="error" :message="creation.error" /><t-button v-if="creation.blocked && !creation.visible" @click="reviewCreatedApps">刷新应用列表核对</t-button>
    <t-alert v-if="error || collection.error" theme="error" aria-live="off" :message="error || collection.error" />
    <t-button v-if="collection.error" variant="text" :loading="loading" :disabled="loading" @click="retry">重试加载</t-button>
    <div :class="manage ? 'resource-search-toolbar' : 'application-search-row'">
      <ResourceSearchInput v-model="query" wide placeholder="搜索应用名称或用途" />
      <t-select
        v-if="!manage"
        class="application-category-filter"
        value="all"
        :options="categoryOptions"
        disabled
        role="group"
        aria-label="全部分类，分类筛选待接入资产分类权威"
        title="分类筛选待 A 域分类权威接入"
      />
    </div><accessible-tabs
      v-if="!manage"
      :value="applicationView"
      class="application-view-tabs"
      label="应用视图"
      panel-id="application-view-panel"
      @change="changeApplicationView"
      ><t-tab-panel value="all" label="全部应用" /><t-tab-panel
        value="recent"
        label="最近使用" /></accessible-tabs
    ><div v-if="!error && !collection.error" id="application-view-panel" class="application-view-panel"><t-loading :loading="loading"
      ><div
        v-if="items.length"
        :class="manage ? 'application-table' : 'application-grid'"
      >
        <template v-if="manage"
          ><table class="data-table" aria-label="认知应用列表">
            <thead>
              <tr>
                <th scope="col">应用名称</th>
                <th scope="col">当前发布</th>
                <th scope="col">更新时间</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in items" :key="item.app_id">
                <td>
                  <strong>{{ item.draft.basic.name }}</strong>
                  <p class="meta">{{ item.draft.basic.description }}</p>
                </td>
                <td>
                  <span
                    class="badge"
                    :class="item.current_release_id ? 'success' : 'warning'"
                    >{{ item.current_release_id ? "已发布" : "草稿" }}</span
                  >
                </td>
                <td><time :datetime="item.updated_at">{{ date(item.updated_at) }}</time></td>
                <td class="table-actions">
                  <router-link :to="`/build/apps/${item.app_id}`"
                    >详情</router-link
                  ><router-link :to="`/build/apps/${item.app_id}/edit`"
                    >配置</router-link
                  ><t-button
                    variant="text"
                    :loading="enteringId === item.app_id"
                    :disabled="!!enteringId && enteringId !== item.app_id"
                    @click="enter(item)"
                  >进入</t-button>
                </td>
              </tr>
            </tbody>
          </table></template
        >
        <article
          v-else
          v-for="item in items"
          :key="item.app_id"
          class="application-card"
          :class="{ 'application-card--entering': enteringId === item.app_id }"
          :aria-labelledby="`application-title-${item.app_id}`"
          :aria-busy="enteringId === item.app_id"
        >
          <span class="application-kind">标准应用</span>
          <h2 :id="`application-title-${item.app_id}`">{{ item.draft.basic.name }}</h2>
          <p class="application-card-description">{{ item.draft.basic.description }}</p>
          <div class="card-bottom">
            <t-button
              theme="primary"
              variant="outline"
              :aria-label="`进入应用：${item.draft.basic.name}`"
              :loading="enteringId === item.app_id"
              :disabled="!!enteringId && enteringId !== item.app_id"
              @click="enter(item)"
              >{{ enteringId === item.app_id ? "正在进入" : "进入应用" }}</t-button
            >
            <small class="meta application-card-meta">{{
              isRecentView ? "本机最近使用 · 进入时重新鉴权" : "已授权 · 验证场景"
            }}</small>
          </div>
        </article>
      </div>
      <EmptyState
        v-else-if="!loading"
         :title="emptyTitle"
        :description="emptyDescription"
        ><t-button v-if="query.trim()" variant="outline" @click="clearApplicationSearch"
          >清除搜索条件</t-button
        ><t-button v-else-if="manage" theme="primary" :disabled="creation.blocked" @click="creation.open()"
          >新建应用</t-button
        ><t-button v-else-if="isRecentView" variant="outline" @click="browseAllApplications"
          >浏览全部应用</t-button
        ></EmptyState
      ></t-loading
    >
    <section v-if="!manage && items.length" class="application-guidance" aria-label="应用使用说明">
      <span class="guidance-mark" aria-hidden="true">◎</span>
      <div>
        <h2>以应用组织使用体验</h2>
        <p>每个应用独立保存会话。模板与配置仅在有权进入的应用管理页面出现。</p>
      </div>
    </section>
    <div v-if="!isRecentView && collection.nextCursor !== null" class="spaced">
      <t-button :loading="loading" @click="collection.next()">加载更多应用</t-button>
    </div></div><accessible-drawer
      :visible="creation.visible"
      label="创建认知应用"
      header="创建认知应用"
      size="760px"
      :footer="false"
      role="dialog" aria-modal="true" aria-label="创建认知应用"
      :close-btn="!creation.creating" :close-on-overlay-click="false" :close-on-esc-keydown="!creation.creating" @close="creation.close()">
      <div class="creation-form">
        <t-radio-group v-model="creation.mode" variant="default-filled" :disabled="creation.creating || creation.blocked">
          <t-radio-button value="BLANK">空白创建</t-radio-button><t-radio-button value="TEMPLATE">从现有应用复制</t-radio-button>
        </t-radio-group>
        <t-form label-align="top" class="spaced" :disabled="creation.creating || creation.blocked">
          <t-form-item label="应用名称" required-mark><t-input v-model="creation.name" :maxlength="80" placeholder="如：渠道补货助手" /></t-form-item>
          <t-form-item label="业务描述"><t-textarea v-model="creation.description" placeholder="说明要解决的业务问题" /></t-form-item>
          <t-form-item v-if="creation.mode === 'TEMPLATE'" label="模板来源" required-mark>
            <t-select :value="creation.templateId" filterable clearable :loading="creation.templatesLoading"
              :options="creation.options.map(x=>({label:x.draft.basic.name,value:x.app_id}))"
              @change="value=>creation.selectTemplate(String(value || ''))" />
          </t-form-item>
        </t-form>
        <template v-if="creation.mode === 'TEMPLATE'">
          <t-button variant="text" :disabled="creation.creating || creation.blocked" :loading="creation.templatesLoading" @click="creation.loadTemplates()">刷新模板目录</t-button>
          <t-button v-if="creation.templateId" variant="text" :disabled="creation.creating || creation.blocked" :loading="creation.previewLoading" @click="creation.selectTemplate(creation.templateId)">刷新模板预览</t-button>
          <t-loading :loading="creation.previewLoading">
            <section v-if="creation.template" class="creation-preview">
              <h2>复制内容预览</h2>
              <div class="detail-list"><div><span>模板应用</span><strong>{{ creation.template.draft.basic.name }}</strong></div><div><span>模板草稿版本</span><strong>{{ creation.template.draft_revision }}</strong></div></div>
              <p class="muted">新应用名称和描述采用上方输入；其余配置按此版本复制。模板更新后需刷新预览。</p>
              <div class="creation-preview-scroll"><table class="data-table" aria-label="模板复制内容预览"><thead><tr><th scope="col">配置项</th><th scope="col">复制内容</th></tr></thead>
                <tbody><tr v-for="row in previewRows" :key="row.label"><td>{{ row.label }}</td><td>{{ row.value || "（空）" }}</td></tr></tbody>
              </table></div>
            </section>
          </t-loading>
        </template>
        <t-alert v-if="creation.error" class="spaced" theme="error" :message="creation.error" />
        <t-alert class="spaced" theme="info" message="复制只生成独立草稿，不继承发布、会话或授权；后续仍需检查、发布并授权。" />
        <div class="spaced">
          <t-button v-if="creation.blocked" :loading="reviewingCreation" @click="reviewCreatedApps">刷新应用列表核对</t-button>
          <t-button v-else theme="primary" :loading="creation.creating" :disabled="!creation.canCreate" @click="create">创建并配置</t-button>
          <t-button variant="text" :disabled="creation.creating" @click="creation.close()">取消</t-button>
        </div>
      </div>
    </accessible-drawer>
  </section>
</template>
<script setup lang="ts">
import { formatDateTime } from "../dateTime";
import { useCognaraAuth } from "../stores/auth";
const preferences = useCognaraAuth();
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Form as TForm } from "tdesign-vue-next/es/form";
import { FormItem as TFormItem } from "tdesign-vue-next/es/form";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { RadioButton as TRadioButton } from "tdesign-vue-next/es/radio";
import { RadioGroup as TRadioGroup } from "tdesign-vue-next/es/radio";
import { Select as TSelect } from "tdesign-vue-next/es/select";
import { Textarea as TTextarea } from "tdesign-vue-next/es/textarea";
import { ref, computed, reactive, watch, onBeforeUnmount, nextTick } from "vue";
import {ApplicationCreation} from "../applicationCreation";
import {loadApplicationOptions} from "../applicationOptions";
import {configEntries} from "../configReview";
import { PagedCollection } from "../pagedCollection";
import { useRoute, useRouter } from "vue-router";
import { APIError, api, prefix } from "../api";
import type { Application } from "../types";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
import { DebouncedRunner } from "../debouncedRunner";
import AccessibleTabs from "../components/AccessibleTabs.vue";
import AccessibleDrawer from "../components/AccessibleDrawer.vue";
import {
  forgetRecentApplication,
  readRecentApplications,
  rememberRecentApplication,
} from "../recentApplications";
import EmptyState from "@/components/EmptyState.vue";
import ResourceSearchInput from "@/components/ResourceSearchInput.vue";
import { TabPanel as TTabPanel } from "tdesign-vue-next/es/tabs";
import { applicationListView, type ApplicationListView } from "../applicationListView";
type ApplicationListItem = Pick<
  Application,
  "app_id" | "current_release_id" | "updated_at"
> & { draft: Pick<Application["draft"], "basic"> };
const route = useRoute(),
  router = useRouter(),
  manage = computed(() => route.path.startsWith("/build")),
  pageController = new AbortController(),
  enteringId = ref(""),

  error = ref(""),

  query = ref(""),
  searchQueued = ref(false);
const applicationView = ref<ApplicationListView>(
  manage.value ? "all" : applicationListView(route.query.view),
);
const categoryOptions = [{ label: "全部分类", value: "all" }];
const recentApplications = ref(readRecentApplications());
const isRecentView = computed(() => !manage.value && applicationView.value === "recent");
const recentItems = computed<ApplicationListItem[]>(() => {
  const search = query.value.trim().toLocaleLowerCase();
  return recentApplications.value
    .filter(row =>
      !search || `${row.name} ${row.description}`.toLocaleLowerCase().includes(search),
    )
    .map(row => ({
      app_id: row.app_id,
      current_release_id: null,
      updated_at: row.opened_at,
      draft: { basic: { name: row.name, description: row.description } },
    }));
});
const emptyTitle = computed(() =>
  query.value
    ? "未找到匹配应用"
    : isRecentView.value
      ? "还没有最近使用的应用"
      : "当前没有可用应用",
);
const emptyDescription = computed(() =>
  query.value
    ? "请尝试更换或清空搜索条件。"
    : isRecentView.value
      ? "进入一个有权使用的应用后，会在这里保留本机快捷入口。"
      : "应用需要先发布并获得使用授权。",
);
const reviewingCreation=ref(false);
const creation=reactive(new ApplicationCreation({
 list:()=>loadApplicationOptions(cursor=>{
  const params=new URLSearchParams({purpose:"MANAGE",limit:"100"});if(cursor!==null)params.set("cursor",cursor);
  return api(prefix+"/apps?"+params,{signal:pageController.signal});
 }),
 read:id=>api(prefix+"/apps/"+encodeURIComponent(id),{signal:pageController.signal}),
 create:body=>api(prefix+"/apps",{method:"POST",body:JSON.stringify(body),signal:pageController.signal})
}));
const previewRows=computed(()=>creation.template?configEntries(creation.template.draft).filter(row=>!["应用名称","业务描述"].includes(row.label)):[]);
watch(()=>creation.mode,mode=>{void creation.selectTemplate("");if(mode==="TEMPLATE")void creation.loadTemplates()});
const collection = reactive(new PagedCollection<Application>(async (query, cursor) => {
  const params = new URLSearchParams({ purpose: manage.value ? "MANAGE" : "USE", query });
  if (cursor !== null) params.set("cursor", cursor);
  return api(prefix + "/apps?" + params,{signal:pageController.signal});
}, item => item.app_id));
const items = computed<ApplicationListItem[]>(() =>
  isRecentView.value ? recentItems.value : collection.items,
);
const loading = computed(() => !isRecentView.value && (collection.loading || searchQueued.value));
const searchDebounce = new DebouncedRunner(220, () => {
  searchQueued.value = false;
  if (reviewingCreation.value) return;
  if (!pageController.signal.aborted) void collection.reset(query.value);
});
onBeforeUnmount(()=>{
  searchDebounce.cancel();
  pageController.abort();
  collection.invalidate();
  creation.invalidate();
});
watch([query, manage, applicationView], () => {
  if (reviewingCreation.value) return;
  if (manage.value && applicationView.value !== "all") {
    applicationView.value = "all";
    return;
  }
  if (isRecentView.value) {
    searchDebounce.cancel();
    searchQueued.value = false;
    collection.invalidate();
    return;
  }
  searchQueued.value = true;
  searchDebounce.schedule();
}, { immediate: true });
watch([error, () => collection.error], ([pageError, listError]) => {
  const value = listError || pageError;
  if (value) announceAssertive(value);
});
function retry() {
  searchDebounce.cancel();
  searchQueued.value = false;
  if (collection.items.length && collection.nextCursor !== null) void collection.next();
  else void collection.reset(query.value);
}
async function clearApplicationSearch() {
  if (!query.value.trim()) return;
  query.value = "";
  await nextTick();
  searchDebounce.cancel();
  searchQueued.value = false;
  error.value = "";
  if (!isRecentView.value) await collection.reset("");
  announcePolite("搜索条件已清除");
}
function browseAllApplications() {
  query.value = "";
  changeApplicationView("all");
}
function changeApplicationView(value: unknown) {
  const next = applicationListView(value);
  applicationView.value = next;
  const nextQuery = { ...route.query };
  if (next === "recent") nextQuery.view = "recent";
  else delete nextQuery.view;
  void router.push({ path: route.path, query: nextQuery });
}
watch(() => route.query.view, value => {
  if (!manage.value) applicationView.value = applicationListView(value);
});
function date(v: string) { return formatDateTime(v, preferences.timezone); }
async function enter(a: ApplicationListItem) {
  if(enteringId.value)return;
  enteringId.value=a.app_id;
  announcePolite("正在进入应用：" + a.draft.basic.name);
  try {
    const s = await api(prefix + `/apps/${a.app_id}/sessions`, {
      method:"POST",
      body:"{}",
      signal:pageController.signal,
    });
    if(pageController.signal.aborted)return;
    recentApplications.value = rememberRecentApplication({
      app_id: a.app_id,
      name: a.draft.basic.name,
      description: a.draft.basic.description,
    });
    router.push(`/apps/${a.app_id}/chat/${s.session_id}`);
  } catch (e) {
    if(pageController.signal.aborted)return;
    if (e instanceof APIError && (e.status === 403 || e.status === 404)) {
      recentApplications.value = forgetRecentApplication(a.app_id);
    }
    error.value = (e as Error).message;
  } finally {
    if(!pageController.signal.aborted)enteringId.value="";
  }
}
async function create() {
 const result=await creation.create();if(result)await router.push(`/build/apps/${result.app_id}/edit`);
}
async function reviewCreatedApps(){
 if(reviewingCreation.value)return;
 reviewingCreation.value=true;
 try{
  searchDebounce.cancel();
  searchQueued.value=false;
  query.value=creation.name.trim();await nextTick();await collection.reset(query.value);
  if(!collection.error&&!collection.loading){creation.blocked=false;creation.close()}
 }finally{reviewingCreation.value=false}
}
</script>

<style scoped>
.creation-preview { margin-top: 16px; }
.creation-preview-scroll { max-height: 300px; overflow: auto; }
.creation-preview td { white-space: pre-wrap; overflow-wrap: anywhere; vertical-align: top; }
.creation-preview th:first-child { width: 110px; }
.resource-search-toolbar { display:flex; align-items:center; flex-wrap:wrap; max-width:100%; }
.application-search-row { display:flex; align-items:center; flex-wrap:wrap; gap:12px; max-width:780px; margin-top:24px; }
.application-search-row .resource-search-toolbar { flex:1; }
.application-category-filter { width:148px; flex:0 0 148px; }
.application-view-tabs {
  max-width:360px;
  margin-top:18px;
}
.application-view-tabs :deep(.t-tabs__content) { display:none; }
.application-kind {
  display:inline-flex;
  align-items:center;
  gap:6px;
  align-self:flex-start;
  min-height:24px;
  padding:0 9px;
  border-radius:6px;
  background:#eef3ff;
  color:#3154c7;
  font-size:12px;
  font-weight:600;
  letter-spacing:.02em;
}
.application-kind::before {
  content:"";
  width:5px;
  height:5px;
  border-radius:50%;
  background:currentColor;
  opacity:.72;
}
.application-card {
  min-height:220px;
  padding:22px 24px;
  overflow:hidden;
  transition:border-color .18s ease, box-shadow .18s ease, transform .18s ease;
}
.application-card::after {
  content:"";
  position:absolute;
  right:-34px;
  top:-42px;
  width:116px;
  height:116px;
  border-radius:50%;
  background:radial-gradient(circle,rgba(82,116,210,.10),rgba(82,116,210,0) 68%);
  pointer-events:none;
}
.application-card > * {
  position:relative;
  z-index:1;
}
.application-card h2 {
  margin-top:16px;
  font-size:18px;
}
.application-card-description {
  margin-top:10px;
  color:var(--app-text-secondary);
  line-height:1.72;
  overflow-wrap:anywhere;
}
.application-card:hover {
  border-color:#c7d2ef;
  box-shadow:0 12px 30px rgba(31,50,92,.08);
  transform:translateY(-2px);
}
.application-card:focus-within {
  border-color:#aebfe9;
  box-shadow:0 0 0 3px rgba(91,122,215,.12),0 12px 30px rgba(31,50,92,.08);
}
.application-card--entering {
  border-color:#b9c7eb;
  background:linear-gradient(180deg,#fff,#f8faff);
}
.application-card .card-bottom {
  gap:16px;
  padding-top:20px;
}
.application-card .card-bottom .t-button {
  flex:0 0 auto;
}
.application-card-meta {
  margin-left:auto;
  text-align:right;
  line-height:1.5;
}
.application-guidance {
  display:flex;
  align-items:flex-start;
  gap:14px;
  margin-top:24px;
  padding:18px 20px;
  border:1px solid #dfe6f8;
  border-radius:12px;
  background:linear-gradient(135deg,#f5f8ff 0%,#eef3ff 100%);
}
.guidance-mark {
  display:grid;
  place-items:center;
  width:32px;
  height:32px;
  flex:0 0 32px;
  border-radius:10px;
  background:#fff;
  color:#3154c7;
  font-size:18px;
  box-shadow:0 2px 8px rgba(49,84,199,.10);
}
.application-guidance h2 { margin:0 0 6px; font-size:16px; }
.application-guidance p { margin:0; color:#5b6475; line-height:1.7; }
@media (max-width:640px) {
  .application-search-row { max-width:none; margin-top:18px; }
  .application-category-filter { width:100%; flex-basis:100%; }
  .application-guidance { padding:16px; }
  .application-grid { grid-template-columns:1fr; gap:14px; }
  .application-card { min-height:0; padding:20px; }
  .application-card .card-bottom {
    align-items:flex-start;
    flex-direction:column;
    gap:12px;
  }
  .application-card-meta {
    margin-left:0;
    text-align:left;
  }
}
@media (prefers-reduced-motion:reduce) {
  .application-card { transition:none; }
  .application-card:hover { transform:none; }
}
</style>

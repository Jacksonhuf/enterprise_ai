<template>
  <section v-if="application" :aria-busy="history.loading || restore.saving">
    <header class="page-header detail-header">
      <div>
        <div class="breadcrumb"><router-link to="/build/apps">认知应用管理</router-link> / 应用详情</div>
        <div class="detail-title-row">
          <h1>{{ application.draft.basic.name }}</h1>
          <span class="badge" :class="application.current_release_id ? 'success' : 'warning'">
            {{ application.current_release_id ? "已发布" : "草稿" }}
          </span>
        </div>
        <p class="muted">{{ application.draft.basic.description }}</p>
      </div>
      <div class="detail-actions">
        <router-link
          v-if="preferences.isAdmin && application.current_release_id"
          class="grant-entry"
          :to="{ path: '/governance/access', query: { tab: 'grants', app_id: application.app_id } }"
        >管理使用授权</router-link>
        <router-link
          v-if="preferences.isAdmin && canRequestRuntimeGrant"
          class="grant-entry"
          :to="{ path: '/governance/access', query: { tab: 'grants', app_id: application.app_id, grant: 'runtime' } }"
        >管理运行授权</router-link>
        <router-link :to="`/build/apps/${application.app_id}/edit`"><t-button theme="primary">编辑草稿</t-button></router-link>
      </div>
    </header>
    <t-alert v-if="error" theme="error" :message="error" />
    <accessible-tabs :value="tab" label="应用详情视图" panel-id="application-detail-panel" @change="changeTab"><t-tab-panel value="overview" label="概览" /><t-tab-panel value="releases" label="发布历史" /></accessible-tabs>
    <div id="application-detail-panel" class="application-detail-panel"><template v-if="tab === 'overview'"><div class="overview-panel">
      <div class="detail-summary-grid">
        <article class="detail-summary-card">
          <span>当前状态</span>
          <strong>{{ application.current_release_id ? "线上发布可用" : "仅草稿" }}</strong>
          <small>{{ current?.release_id || "尚未产生发布版本" }}</small>
        </article>
        <article class="detail-summary-card">
          <span>草稿主模型</span>
          <strong>{{ modelLabel(application.draft.model_prompt.model_id, models) }}</strong>
          <small>草稿版本 {{ application.draft_revision }}</small>
        </article>
        <article class="detail-summary-card">
          <span>能力引用</span>
          <strong>{{ application.draft.capability_refs.asset_refs.length }} 项资产 · {{ application.draft.capability_refs.service_refs.length }} 项服务</strong>
          <small>引用不等于使用授权</small>
        </article>
        <article class="detail-summary-card">
          <span>目录来源</span>
          <strong>{{ catalogSource || "受权目录" }}</strong>
          <small>运行时重新校验权限与版本</small>
        </article>
      </div>
      <div class="detail-list">
        <div><span>当前发布主模型</span><strong>{{ current ? modelLabel(current.config_snapshot.model_prompt.model_id, models) : "尚未发布" }}</strong></div>
        <div v-if="application.draft.capability_refs.asset_refs.length"><span>草稿资产</span>
          <div class="ref-tags"><t-tag v-for="ref in application.draft.capability_refs.asset_refs" :key="ref.asset_id" variant="light">{{ assetLabel(ref.asset_id) }}</t-tag></div>
        </div>
        <div><span>草稿欢迎语</span><strong>{{ application.draft.conversation_defaults.welcome || "未配置" }}</strong></div>
      </div>
      <t-alert theme="info" message="草稿、当前发布、使用授权分别管理。修改草稿不会自动改变线上配置。" />
      <t-button v-if="current" class="spaced" variant="outline" @click="selected = current">复核草稿与当前发布差异</t-button>
    </div></template>
    <template v-else>
      <div class="section-heading">
        <div>
          <span class="section-eyebrow">不可变快照</span>
          <h2>发布历史</h2>
          <p class="muted">按发布时间核对每次线上配置；历史版本保持只读。</p>
        </div>
        <span class="badge">只读</span>
      </div>
      <t-alert v-if="history.error" theme="error" :message="history.error" />
      <t-button v-if="history.error" variant="text" :loading="history.loading" :disabled="history.loading" @click="retryHistory">重试加载</t-button>
      <t-loading :loading="history.loading">
        <table v-if="history.items.length" class="data-table release-table" aria-label="应用发布历史">
          <thead><tr><th scope="col">发布版本</th><th scope="col">发布时间</th><th scope="col">发布说明</th><th scope="col">状态</th><th scope="col">操作</th></tr></thead>
          <tbody><tr v-for="r in history.items" :key="r.release_id">
            <td><strong class="release-id">{{ r.release_id }}</strong></td>
            <td><time :datetime="r.published_at">{{ date(r.published_at) }}</time></td>
            <td class="release-note">{{ r.release_note || "无说明" }}</td>
            <td><span class="badge" :class="r.release_id === application.current_release_id ? 'success' : ''">{{ r.release_id === application.current_release_id ? "当前" : "历史" }}</span></td>
            <td><t-button variant="text" @click="selected = r">查看配置差异</t-button></td>
          </tr></tbody>
        </table>
        <div v-else-if="!history.loading && !history.error" class="release-empty">
          <span aria-hidden="true">◇</span>
          <strong>尚无发布记录</strong>
          <p>先完善草稿并完成发布检查，首个不可变发布版本会出现在这里。</p>
          <t-button
            variant="outline"
            @click="router.push(`/build/apps/${application.app_id}/edit`)"
            >完善草稿并开始发布</t-button
          >
        </div>
      </t-loading>
      <div v-if="history.nextCursor !== null" class="history-load-more">
        <t-button :loading="history.loading" @click="history.next()">加载更多发布记录</t-button>
      </div>
    </template></div>
    <accessible-drawer :visible="!!selected" label="发布配置与差异" header="发布配置与差异" size="760px" :footer="false" role="dialog" aria-modal="true" aria-label="发布配置与差异" :close-on-esc-keydown="true" @close="selected = null">
      <template v-if="selected">
        <div class="detail-list">
          <div><span>发布版本</span><strong>{{ selected.release_id }}</strong></div>
          <div><span>应用名称</span><strong>{{ selected.config_snapshot.basic.name }}</strong></div>
          <div><span>主模型</span><strong>{{ modelLabel(selected.config_snapshot.model_prompt.model_id, models) }}</strong></div>
          <div><span>发布时间</span><strong>{{ date(selected.published_at) }}</strong></div>
          <div><span>发布说明</span><p>{{ selected.release_note || "无说明" }}</p></div>
          <div><span>提示词</span><p class="review-text">{{ selected.config_snapshot.model_prompt.prompt }}</p></div>
        </div>
        <label class="field-label">比较目标</label>
        <t-radio-group v-model="compareTarget" variant="default-filled"><t-radio-button value="draft">当前草稿</t-radio-button><t-radio-button v-if="current && current.release_id !== selected.release_id" value="current">当前发布</t-radio-button></t-radio-group>
        <p class="muted">左侧为所选发布，右侧为{{ compareTarget === 'current' ? '当前发布' : '当前草稿' }}。仅显示变化项，不执行回滚或发布。</p>
        <table v-if="differences.length" class="data-table config-review" aria-label="发布配置差异"><thead><tr><th scope="col">配置项</th><th scope="col">所选发布</th><th scope="col">比较目标</th></tr></thead><tbody><tr v-for="row in differences" :key="row.label"><td>{{ row.label }}</td><td class="review-text">{{ row.before || "（空）" }}</td><td class="review-text">{{ row.after || "（空）" }}</td></tr></tbody></table>
        <t-alert v-else theme="success" message="两份配置没有差异。" />
        <t-alert class="spaced" theme="info" message="历史发布保持只读。可将所选配置恢复为草稿，重新检查并发布后才生效。" />
        <t-button class="spaced" theme="primary" :disabled="!restoreDifferences.length || restore.saving || restore.blocked" @click="restore.open(application, selected)">恢复为草稿</t-button>
        <t-alert v-if="restore.error && !restore.visible" class="spaced" theme="error" :message="restore.error" />
        <t-button v-if="restore.blocked && !restore.visible" class="spaced" @click="reloadRestore">重新加载并核对</t-button>
      </template>
    </accessible-drawer>
    <accessible-dialog :visible="restore.visible" label="确认恢复为草稿" header="确认恢复为草稿" width="760px" :footer="false" :close-btn="!restore.saving" :close-on-overlay-click="false" :close-on-esc-keydown="!restore.saving" @close="restore.close()">
      <p>将 {{ restore.source }} 的配置覆盖到当前草稿。当前发布保持不变，恢复后需重新检查并发布。</p>
      <table class="data-table config-review" aria-label="恢复配置差异"><thead><tr><th scope="col">配置项</th><th scope="col">当前草稿</th><th scope="col">恢复后</th></tr></thead><tbody><tr v-for="row in restore.changes" :key="row.label"><td>{{ row.label }}</td><td class="review-text">{{ row.before || "（空）" }}</td><td class="review-text">{{ row.after || "（空）" }}</td></tr></tbody></table>
      <t-alert v-if="restore.error" class="spaced" theme="error" :message="restore.error" />
      <div class="spaced">
        <t-button v-if="restore.blocked" @click="reloadRestore">重新加载并核对</t-button>
        <t-button v-else theme="primary" :loading="restore.saving" @click="confirmRestore">确认恢复</t-button>
        <t-button class="restore-cancel" variant="outline" :disabled="restore.saving" @click="restore.close()">取消</t-button>
      </div>
    </accessible-dialog>
  </section>
  <section v-else :aria-busy="!error"><t-alert v-if="error" theme="error" :message="error" /><t-button v-if="error" @click="load">重新加载</t-button><t-loading v-else :loading="true" text="正在读取应用详情" /></section>
</template>
<script setup lang="ts">
import { formatDateTime } from "../dateTime";
import { useCognaraAuth } from "../stores/auth";
const preferences = useCognaraAuth();
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { RadioButton as TRadioButton } from "tdesign-vue-next/es/radio";
import { RadioGroup as TRadioGroup } from "tdesign-vue-next/es/radio";
import { TabPanel as TTabPanel } from "tdesign-vue-next/es/tabs";
import { Tag as TTag } from "tdesign-vue-next/es/tag";
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, prefix, formatAPIError, isFailClosedStatus } from "../api";
import { assetTagLabel } from "../assetCatalogLabel";
import { ReleaseRestore } from "../releaseRestore";
import AccessibleDrawer from "../components/AccessibleDrawer.vue";
import { PagedCollection } from "../pagedCollection";
import { compareConfig, modelLabel } from "../configReview";
import { RequestGeneration } from "../requestGeneration";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
import AccessibleTabs from "../components/AccessibleTabs.vue";
import AccessibleDialog from "../components/AccessibleDialog.vue";
import { applicationDetailTab } from "../applicationDetailTab";
import type { Application, Asset, Release } from "../types";
const route = useRoute(), router = useRouter();
const pageController = new AbortController();
const detailRequests = new RequestGeneration();
const modelRequests = new RequestGeneration();
const assetRequests = new RequestGeneration();
const runtimeRequests = new RequestGeneration();
const catalogAssets = ref<Asset[]>([]);
const catalogSource = ref("");
function assetLabel(id: string) {
  return assetTagLabel(id, catalogAssets.value);
}
const restore = reactive(new ReleaseRestore((id, payload) => api(prefix + `/apps/${id}`, {method:"PUT",body:JSON.stringify(payload),signal:AbortSignal.timeout(15000)})));
async function confirmRestore() {
  const result = await restore.confirm();
  if(result) {
    announcePolite("历史配置已恢复为草稿，请重新检查并发布");
    await router.push(`/build/apps/${result.app_id}/edit`);
  }
}
async function reloadRestore() {
  restore.close();restore.blocked=false;restore.error="";selected.value=null;
  application.value=null;await load();
}
const application = ref<Application | null>(null), selected = ref<Release | null>(null), models = ref<{id:string;name:string}[]>([]);
const tab = ref(applicationDetailTab(route.query.tab)), error = ref(""), compareTarget = ref("draft");
function changeTab(value: unknown) {
  selected.value = null;
  restore.close();
  tab.value = applicationDetailTab(value);
  void router.push({
    path: route.path,
    query: { ...route.query, tab: tab.value },
  });
}
watch(() => route.query.tab, value => {
  const next = applicationDetailTab(value);
  if(next !== tab.value) {
    selected.value = null;
    restore.close();
  }
  tab.value = next;
});
const current = computed(() => application.value?.releases?.find(r => r.release_id === application.value?.current_release_id));
const canRequestRuntimeGrant = computed(() => {
  const refs = current.value?.config_snapshot.capability_refs;
  return !!refs && (
    refs.asset_refs.some(ref => ref.asset_id === "chip-gap-metric") ||
    (refs.service_refs.length > 0 && refs.tool_names.includes("cognitive_call_service"))
  );
});
const restoreDifferences = computed(() => selected.value && application.value ? compareConfig(application.value.draft, selected.value.config_snapshot) : []);
const differences = computed(() => selected.value && application.value ? compareConfig(selected.value.config_snapshot, compareTarget.value === "current" && current.value ? current.value.config_snapshot : application.value.draft) : []);
watch(selected, () => { compareTarget.value = "draft"; });
const history = reactive(new PagedCollection<Release>(async (_query, cursor) => {
  const params = new URLSearchParams(); if (cursor !== null) params.set("cursor", cursor);
  return api(prefix + `/apps/${route.params.appId}/releases?` + params, {
    signal: pageController.signal,
  });
}, item => item.release_id));
function retryHistory() {
  if (pageController.signal.aborted) return;
  if (history.items.length && history.nextCursor !== null) void history.next();
  else void history.reset();
}
function date(value:string) { return formatDateTime(value, preferences.timezone); }
async function load() {
  const request = detailRequests.begin();
  if (request === null) return;
  history.invalidate();
  error.value = "";
  try {
    const data = await api(prefix + `/apps/${route.params.appId}`, {
      signal: pageController.signal,
    });
    if (!detailRequests.isCurrent(request)) return;
    application.value = data;
    await history.reset();
  }
  catch (e) {
    if (pageController.signal.aborted || !detailRequests.isCurrent(request)) return;
    if (isFailClosedStatus(e)) {
      application.value = null;
      selected.value = null;
      restore.close();
    }
    error.value = formatAPIError(e);
  }
}
onMounted(() => {
  void load();
  const modelRequest = modelRequests.begin();
  void api<{items:{id:string;name:string}[]}>(prefix + "/models", {
    signal: pageController.signal,
  })
    .then(data => { if (modelRequests.isCurrent(modelRequest)) models.value = data.items; })
    .catch(() => {});
  const assetRequest = assetRequests.begin();
  void api<{items:Asset[];catalog_source?:string}>(prefix + "/selectors/assets?limit=100", {
    signal: pageController.signal,
  })
    .then(data => {
      if (!assetRequests.isCurrent(assetRequest)) return;
      catalogAssets.value = data.items || [];
      catalogSource.value = String(data.catalog_source || "");
    })
    .catch(() => {});
  const runtimeRequest = runtimeRequests.begin();
  void api<{catalog_source?:string}>(prefix + "/runtime-status", {
    signal: pageController.signal,
  })
    .then(data => {
      if (!runtimeRequests.isCurrent(runtimeRequest)) return;
      if (!catalogSource.value && data.catalog_source) catalogSource.value = String(data.catalog_source);
    })
    .catch(() => {});
});
watch(
  () => [error.value, history.error, restore.error],
  values => {
    const message = values.find(value => typeof value === "string" && value.trim());
    if (message) announceAssertive(message);
  },
);
function disposePage() {
  detailRequests.dispose();
  modelRequests.dispose();
  assetRequests.dispose();
  runtimeRequests.dispose();
  pageController.abort();
  history.invalidate();
  restore.invalidate();
}
onBeforeUnmount(disposePage);
</script>
<style scoped>
.detail-header { align-items:flex-start; }
.detail-title-row { display:flex; align-items:center; flex-wrap:wrap; gap:10px; }
.detail-title-row h1 { margin:0; }
.detail-actions { display:flex; align-items:center; flex-wrap:wrap; gap:8px; padding-top:22px; }
.grant-entry {
  display:inline-flex;
  align-items:center;
  min-height:36px;
  padding:0 14px;
  color:var(--app-brand);
  background:var(--app-surface);
  border:1px solid var(--app-border);
  border-radius:6px;
  white-space:nowrap;
}
.overview-panel {
  margin-top:18px;
  padding:22px;
  border:1px solid #e3e8f1;
  border-radius:14px;
  background:linear-gradient(180deg,#fff,#fbfcff);
}
.detail-summary-grid {
  display:grid;
  grid-template-columns:repeat(auto-fit,minmax(205px,1fr));
  gap:12px;
  margin-bottom:20px;
}
.detail-summary-card {
  min-width:0;
  padding:15px;
  border:1px solid #e4e9f2;
  border-radius:11px;
  background:#fff;
  box-shadow:0 5px 18px rgba(31,50,92,.03);
}
.detail-summary-card span,
.detail-summary-card strong,
.detail-summary-card small { display:block; }
.detail-summary-card span { color:#6d7788; font-size:11px; }
.detail-summary-card strong {
  margin-top:7px;
  color:#2f3a4e;
  font-size:14px;
  line-height:1.45;
  overflow-wrap:anywhere;
}
.detail-summary-card small {
  margin-top:6px;
  color:#8790a0;
  font-size:11px;
  line-height:1.5;
}
.section-heading {
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:18px;
  margin:24px 0 16px;
  padding:18px 20px;
  border:1px solid #e3e8f1;
  border-radius:12px;
  background:linear-gradient(135deg,#f8faff,#fff);
}
.section-heading h2 { margin:3px 0 4px; font-size:18px; }
.section-heading p { margin:0; }
.section-eyebrow {
  color:#63708a;
  font-size:10px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.release-table { table-layout:fixed; }
.release-table th:first-child { width:180px; }
.release-table th:nth-child(2) { width:185px; }
.release-table th:nth-child(4) { width:86px; }
.release-table th:last-child { width:132px; }
.release-id { overflow-wrap:anywhere; }
.release-note { line-height:1.6; overflow-wrap:anywhere; }
.release-empty {
  display:grid;
  justify-items:center;
  gap:6px;
  padding:46px 20px;
  border:1px dashed #d9dfea;
  border-radius:12px;
  color:#7a8494;
  text-align:center;
}
.release-empty > span { color:#7189c9; font-size:24px; }
.release-empty strong { color:#475467; }
.release-empty p { margin:0; font-size:12px; }
.release-empty :deep(.t-button) { margin-top:8px; }
.history-load-more { display:flex; justify-content:center; margin-top:18px; }
.restore-cancel { margin-left: 12px; }
.review-text { white-space: pre-wrap; overflow-wrap: anywhere; }
.config-review { table-layout: fixed; }
.config-review th:first-child { width: 100px; }
.ref-tags { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
@media (max-width:720px) {
  .detail-actions { padding-top:0; }
  .overview-panel { padding:16px; }
  .section-heading { padding:15px; }
  .release-table th:first-child { width:130px; }
  .release-table th:nth-child(2) { width:140px; }
}
</style>

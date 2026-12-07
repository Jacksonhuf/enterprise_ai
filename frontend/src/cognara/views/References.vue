<template>
  <section :aria-busy="loading">
    <header class="page-header catalog-header"><div><span class="catalog-eyebrow">能力目录</span><h1>{{ isServices ? "认知服务" : "认知资产目录" }}</h1><p class="muted">在应用中引用已发布的业务能力；资产编制由业务服务负责。</p></div>
      <div v-if="!isServices" class="header-actions" role="group" aria-label="资产编制">
        <t-button variant="outline" @click="openCreationDraft('asset')">资产登记</t-button>
        <t-button variant="outline" @click="openCreationDraft('model')">本体模型导入</t-button>
      </div>
    </header>
    <AssetCreationDraft v-if="!isServices && creationDraft" :mode="creationDraft" @close="closeCreationDraft" />
    <t-alert class="catalog-source-alert" :theme="catalogTheme" :message="catalogMessage" />
    <div class="catalog-toolbar">
      <div class="catalog-search"><t-input v-model="query" :aria-label="isServices ? '搜索认知服务' : '搜索认知资产'" placeholder="搜索名称与业务用途" clearable /></div>
      <div class="catalog-actions">
        <span class="catalog-count">已加载 {{ collection.items.length }} 项</span>
        <t-button :loading="loading" :disabled="loading" @click="refresh">刷新</t-button>
      </div>
    </div>
    <t-alert v-if="collection.error" theme="error" :message="collection.error" />
    <t-button v-if="collection.error" variant="text" :loading="loading" :disabled="loading" @click="retry">重试加载</t-button>
    <t-loading :loading="loading">
      <div class="card-grid catalog-grid"><article v-for="item in collection.items" :key="key(item)" class="resource-card catalog-card">
        <div class="catalog-card-head">
          <span class="catalog-icon" aria-hidden="true">{{ kindMark(item) }}</span>
          <span class="badge success">已发布</span>
        </div>
        <span class="catalog-kind">{{ kindName(item) }}</span>
        <h2>{{ item.name }}</h2>
        <p class="muted">{{ item.summary || item.description || "经过授权筛选的业务能力引用" }}</p>
        <div class="card-footer catalog-card-footer">
          <div class="catalog-version">
            <strong>{{ version(item) }}</strong>
            <small v-if="item.lifecycle_revision != null">修订 {{ item.lifecycle_revision }}</small>
          </div>
          <t-button variant="outline" @click="selected = item">查看详情</t-button>
        </div>
      </article></div>
      <EmptyState
        v-if="!loading && !collection.items.length && !collection.error"
        :title="emptyTitle"
        :description="emptyDescription"
        ><t-button v-if="query.trim()" variant="outline" @click="clearCatalogSearch">清除搜索条件</t-button></EmptyState
      >
    </t-loading>
    <div v-if="collection.nextCursor !== null" class="catalog-load-more"><t-button :loading="collection.loading" @click="collection.next()">加载更多</t-button></div>
    <accessible-drawer :visible="!!selected" label="引用详情" header="引用详情" size="760px" :footer="false" role="dialog" aria-modal="true" aria-label="引用详情" :close-on-esc-keydown="true" @close="selected = null">
      <template v-if="selected"><header class="catalog-detail-intro">
        <span class="catalog-icon large" aria-hidden="true">{{ kindMark(selected) }}</span>
        <div><span>{{ kindName(selected) }}</span><h2>{{ selected.name }}</h2><small>{{ version(selected) }}</small></div>
      </header>
      <div class="detail-list">
        <div><span>业务标识</span><strong>{{ selected.asset_id || selected.service_id }}</strong></div>
        <div v-if="selected.data_source"><span>目录来源</span><strong>{{ selected.data_source }}</strong></div>
        <div v-if="selected.lifecycle_revision != null"><span>生命周期修订</span><strong>{{ selected.lifecycle_revision }}</strong></div>
        <div><span>说明</span><p>{{ selected.summary || selected.description || "目录未提供业务说明" }}</p></div>
      </div>
      <template v-if="isServices">
        <div class="detail-list"><div><span>契约修订</span><strong>{{ selected.contract_revision || "目录未提供" }}</strong></div></div>
        <accessible-tabs v-model="contractTab" class="contract-tabs" label="服务契约视图" panel-id="service-contract-panel"><t-tab-panel value="input" label="输入契约" /><t-tab-panel value="output" label="输出契约" /></accessible-tabs>
        <div id="service-contract-panel" class="service-contract-panel"><ServiceContract :key="contractTab" :schema="contractTab === 'input' ? selected.input_schema : selected.output_schema" />
        <t-alert class="spaced" theme="info" message="此页供契约阅读；实际调用仍需参数校验、发布引用及执行授权。" /></div>
      </template>
        <template v-if="!isServices">
          <t-alert v-if="contextError" class="spaced" theme="error" :message="contextError">
            <template #operation>
              <t-button size="small" variant="text" :loading="contextLoading" :disabled="contextLoading" @click="reloadAssetContext">重试</t-button>
            </template>
          </t-alert>
          <t-loading :loading="contextLoading">
            <div v-if="!contextError && contextRows.length" class="detail-list spaced">
              <div v-for="row in contextRows" :key="row.key"><span>{{ row.label }}</span><strong>{{ row.value }}</strong></div>
            </div>
            <t-alert
              v-else-if="!contextLoading && !contextError && selected?.asset_id"
              class="spaced"
              theme="warning"
              message="未能取得执行上下文；目录可发现不等于已获执行授权或上下文已评估。"
            />
          </t-loading>
        </template>
        <t-alert class="spaced" theme="info" :message="referenceNotice" /></template>
    </accessible-drawer>
  </section>
</template>
<script setup lang="ts">
import { Alert as TAlert } from "tdesign-vue-next/es/alert";
import { Button as TButton } from "tdesign-vue-next/es/button";
import { Input as TInput } from "tdesign-vue-next/es/input";
import { Loading as TLoading } from "tdesign-vue-next/es/loading";
import { TabPanel as TTabPanel } from "tdesign-vue-next/es/tabs";
import AssetCreationDraft from "../components/AssetCreationDraft.vue";
import ServiceContract from "../components/ServiceContract.vue";
import { ref, computed, reactive, watch, onMounted, onBeforeUnmount, nextTick } from "vue";
import { useRoute } from "vue-router";
import { api, formatAPIError, prefix } from "../api";
import { PagedCollection } from "../pagedCollection";
import { serviceKey } from "../capabilitySelection";
import { RequestGeneration } from "../requestGeneration";
import { DebouncedRunner } from "../debouncedRunner";
import { announceAssertive, announcePolite } from "../liveAnnouncements";
import AccessibleTabs from "../components/AccessibleTabs.vue";
import AccessibleDrawer from "../components/AccessibleDrawer.vue";
import EmptyState from "@/components/EmptyState.vue";
import { assetContextRows, isAssetContextAbort } from "../assetContextPresentation";
const route=useRoute(), isServices=computed(()=>route.path==="/services"), query=ref(""), selected=ref<any>(null), contractTab=ref("input"), contextDetail=ref<any>(null);
const creationDraft = ref<"asset" | "model" | null>(null);
let creationTrigger: HTMLElement | null = null;
function openCreationDraft(mode: "asset" | "model") {
  creationTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  creationDraft.value = mode;
}
async function closeCreationDraft() {
  const trigger = creationTrigger;
  creationTrigger = null;
  creationDraft.value = null;
  await nextTick();
  if (trigger?.isConnected) trigger.focus();
}
const contextRows=computed(()=>assetContextRows(contextDetail.value));
const catalogSource=ref("UNKNOWN");
const pageController=new AbortController();
const statusRequests=new RequestGeneration();
const contextRequests=new RequestGeneration();
const contextLoading=ref(false);
const contextError=ref("");
const contextReloadToken=ref(0);
const searchQueued=ref(false);
let contextController:AbortController|null=null;
const catalogMessage=computed(()=>{
  const labels: Record<string,string>={FG_VALIDATION:"当前为本地验证目录，不是 A4 目标目录，不能作为目标架构验收。",DE_BRIDGE:"当前为 D/E 兼容目录，不符合目标架构；仅可用于兼容回归和回滚。",ABC_A4:"资产目录来自认知平台 A4 Discover；D/E 仅参与后续执行和证据。",UNKNOWN:"正在核对资产目录来源配置。"};
  return labels[catalogSource.value]||`当前目录来源配置无效：${catalogSource.value}。资产浏览已失败关闭。`;
});
const catalogTheme=computed(()=>catalogSource.value==="ABC_A4"?"info":"warning");
const referenceNotice=computed(()=>isServices.value
  ? "目录可发现只表示当前有目录读取权限，不代表已获调用授权。引用服务时保留明确服务版本；发布与运行仍分别检查权限。"
  : "目录可发现只表示当前有目录读取权限，不代表已获准读取该资产上下文、被应用引用或允许执行后续数据访问。资产引用保留稳定标识；发布与应用运行仍分别检查权限。");
onMounted(async()=>{
  const request=statusRequests.begin();
  if(request===null)return;
  try{
    const st=await api(prefix+"/runtime-status",{signal:pageController.signal});
    if(statusRequests.isCurrent(request))catalogSource.value=String(st.catalog_source||"UNKNOWN");
  }catch{/* keep default */}
});
function reloadAssetContext(){
  if(!selected.value?.asset_id||isServices.value||contextLoading.value)return;
  contextReloadToken.value+=1;
}
watch([selected,contextReloadToken],([item],previous,onCleanup)=>{
  const previousItem=Array.isArray(previous)?previous[0]:undefined;
  if(item!==previousItem)contractTab.value="input";
  contextDetail.value=null;
  contextError.value="";
  contextLoading.value=false;
  contextRequests.invalidate();
  if(!item||isServices.value||!item.asset_id) return;
  const request=contextRequests.begin(); if(request===null)return;
  const controller=new AbortController();
  contextController=controller;
  onCleanup(()=>{
    controller.abort();
    if(contextController===controller)contextController=null;
  });
  contextLoading.value=true;
  void api(prefix+"/selectors/assets/"+encodeURIComponent(item.asset_id)+"/context?level=EXECUTION_CONTEXT",{signal:controller.signal})
    .then(data=>{
      if(!contextRequests.isCurrent(request))return;
      contextDetail.value=data;
      contextError.value="";
    })
    .catch(error=>{
      if(!contextRequests.isCurrent(request)||isAssetContextAbort(error))return;
      contextDetail.value=null;
      contextError.value=formatAPIError(error)||"执行上下文加载失败";
      announceAssertive(contextError.value);
    })
    .finally(()=>{if(contextRequests.isCurrent(request))contextLoading.value=false});
});
const key=(item:any)=>isServices.value?serviceKey({service_id:item.service_id,version:item.service_version}):item.asset_id;
const collection=reactive(new PagedCollection<any>(async(query,cursor)=>{
  const params=new URLSearchParams({query});if(cursor!==null)params.set("cursor",cursor);
  return api(prefix+"/selectors/"+(isServices.value?"services":"assets")+"?"+params,{signal:pageController.signal});
},key));
const loading=computed(()=>collection.loading||searchQueued.value);
const emptyTitle=computed(()=>query.value.trim()?"未找到匹配内容":"暂无可引用内容");
const emptyDescription=computed(()=>query.value.trim()?"请更换搜索关键词，或清除后重新浏览目录。":"请检查当前授权范围；目录为空时不代表资源不存在。");
const searchDebounce=new DebouncedRunner(220,()=>{
  searchQueued.value=false;
  if(pageController.signal.aborted)return;
  selected.value=null;
  void collection.reset(query.value);
});
function refresh(){
  searchDebounce.cancel();
  searchQueued.value=false;
  if(pageController.signal.aborted)return;
  selected.value=null;
  void collection.reset(query.value);
}
async function clearCatalogSearch(){
  if(!query.value)return;
  query.value="";
  await nextTick();
  searchDebounce.cancel();
  searchQueued.value=false;
  selected.value=null;
  await collection.reset("");
  announcePolite("搜索条件已清除，正在重新加载目录");
}
function retry(){if(collection.items.length&&collection.nextCursor!==null)void collection.next();else refresh()}
watch([query,isServices],()=>{
  if(pageController.signal.aborted)return;
  searchQueued.value=true;
  searchDebounce.schedule();
},{immediate:true});
watch(()=>collection.error,error=>{
  if(!error)return;
  selected.value=null;
  announceAssertive(error);
});
onBeforeUnmount(()=>{
  searchDebounce.cancel();
  statusRequests.dispose();
  contextRequests.dispose();
  contextController?.abort();
  contextController=null;
  pageController.abort();
  collection.invalidate();
});
function kindName(item:any){return ({KNOWLEDGE:"知识库",METRIC:"业务指标",SCENARIO:"场景服务",RULE:"业务规则"} as Record<string,string>)[item.asset_type||item.service_kind] || (isServices.value?"认知服务":"认知资产")}
function version(item:any){return item.service_version||item.effective_version||"目录未提供版本"}
function kindMark(item:any){return ({KNOWLEDGE:"知",METRIC:"标",SCENARIO:"场",RULE:"规"} as Record<string,string>)[item.asset_type||item.service_kind] || (isServices.value?"服":"资")}
</script>

<style scoped>
.catalog-header { align-items:flex-start; }
.catalog-eyebrow {
  display:block;
  margin-bottom:4px;
  color:#68758b;
  font-size:10px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.catalog-source-alert { margin-bottom:16px; }
.catalog-toolbar {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:16px;
  padding:12px;
  border:1px solid #e3e8f1;
  border-radius:12px;
  background:#fff;
  box-shadow:0 6px 18px rgba(31,50,92,.03);
}
.catalog-search { flex:1; max-width:520px; }
.catalog-search :deep(.t-input__wrap) { width:100%; }
.catalog-actions { display:flex; align-items:center; gap:10px; }
.catalog-count {
  padding:4px 9px;
  border-radius:999px;
  background:#f3f5f8;
  color:#6d7788;
  font-size:11px;
  white-space:nowrap;
}
.catalog-grid { margin-top:18px; }
.catalog-card {
  min-height:230px;
  padding:20px;
  border-color:#e3e8f1;
  border-radius:13px;
  box-shadow:0 7px 24px rgba(31,50,92,.035);
  transition:border-color .17s ease,box-shadow .17s ease,transform .17s ease;
}
.catalog-card:hover {
  border-color:#c8d3ee;
  box-shadow:0 14px 34px rgba(31,50,92,.08);
  transform:translateY(-2px);
}
.catalog-card-head { display:flex; align-items:center; justify-content:space-between; gap:12px; }
.catalog-icon {
  display:grid;
  place-items:center;
  width:34px;
  height:34px;
  border-radius:10px;
  background:linear-gradient(135deg,#eaf0ff,#f5f8ff);
  color:#3154c7;
  font-size:12px;
  font-weight:700;
}
.catalog-icon.large { width:44px; height:44px; flex:0 0 44px; border-radius:13px; font-size:14px; }
.catalog-kind {
  display:block;
  margin-top:17px;
  color:#788396;
  font-size:10px;
  font-weight:700;
  letter-spacing:.06em;
  text-transform:uppercase;
}
.catalog-card h2 { margin:5px 0 0; font-size:17px; line-height:1.45; }
.catalog-card > p { margin-top:9px; line-height:1.65; }
.catalog-card-footer { align-items:flex-end; padding-top:18px; }
.catalog-version strong,
.catalog-version small { display:block; }
.catalog-version strong { color:#42506a; font-size:12px; }
.catalog-version small { margin-top:3px; color:#8790a0; font-size:10px; }
.catalog-load-more { display:flex; justify-content:center; margin-top:20px; }
.catalog-detail-intro {
  display:flex;
  align-items:center;
  gap:13px;
  margin-bottom:16px;
  padding:16px;
  border:1px solid #e2e8f3;
  border-radius:12px;
  background:linear-gradient(135deg,#f7f9ff,#fff);
}
.catalog-detail-intro > div { min-width:0; }
.catalog-detail-intro > div > span,
.catalog-detail-intro h2,
.catalog-detail-intro small { display:block; }
.catalog-detail-intro > div > span { color:#6d7788; font-size:10px; font-weight:700; letter-spacing:.07em; text-transform:uppercase; }
.catalog-detail-intro h2 { margin:4px 0 0; font-size:18px; }
.catalog-detail-intro small { margin-top:3px; color:#7a8494; font-size:11px; }
.contract-tabs { margin-top:14px; }
@media (max-width:720px) {
  .catalog-toolbar { align-items:stretch; flex-direction:column; }
  .catalog-search { max-width:none; }
  .catalog-actions { justify-content:space-between; }
  .catalog-card:hover { transform:none; }
}
@media (prefers-reduced-motion:reduce) {
  .catalog-card { transition:none; }
}
</style>

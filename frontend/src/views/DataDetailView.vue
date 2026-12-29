<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, APIError, accessNotice } from "../api";
import PageHeader from "../components/PageHeader.vue";
import VersionHistory from "../components/VersionHistory.vue";
import { dataViewOf, isDocumentLibrary } from "../data";
import type { CatalogItem } from "../catalog";
import { returnTarget } from "../listState";
import { lifecycleLabel } from "../nav";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const mapping = computed(() => route.path.startsWith("/data/mappings"));
const id = computed(() => String(route.params.id || ""));
const detail = ref<Record<string, unknown> | null>(null);
const error = ref("");
const denied = ref(false);
const historyOpen = ref(false);
const versions = computed(() => {
  const raw = detail.value?.versions || detail.value?.history;
  return Array.isArray(raw) ? raw.map((item) => String(typeof item === "string" ? item : (item as Record<string, unknown>).version || "")).filter(Boolean) : [];
});
const status = computed(() => lifecycleLabel(String(detail.value?.status || detail.value?.display_status || "")));
const view = computed(() => {
  if (typeof route.query.view === "string" && (route.query.view === "tables" || route.query.view === "graphs" || route.query.view === "sources")) {
    return route.query.view;
  }
  const item = {
    resourceType: String(detail.value?.resource_type || detail.value?.source_type || ""),
    summary: String(detail.value?.summary || ""),
  } as CatalogItem;
  return dataViewOf(item);
});
const library = computed(() => isDocumentLibrary(detail.value || {}));
const mappingType = computed(() => String(detail.value?.mapping_type || detail.value?.resource_type || ""));
const crumb = computed(() => {
  if (mapping.value) return "数据映射";
  if (view.value === "tables") return "表或视图";
  if (view.value === "graphs") return "图数据";
  return "数据源";
});
const fields = computed(() => {
  const raw = detail.value?.fields || detail.value?.columns || detail.value?.structure;
  return Array.isArray(raw) ? (raw as Record<string, unknown>[]) : [];
});
const mappings = computed(() => {
  const raw = detail.value?.mappings || detail.value?.field_maps;
  return Array.isArray(raw) ? (raw as Record<string, unknown>[]) : [];
});

onMounted(async () => {
  try {
    detail.value = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(id.value) + "/context?level=STANDARD");
  } catch (cause) {
    denied.value = cause instanceof APIError && (cause.status === 401 || cause.status === 403);
    error.value = accessNotice(cause, "当前账户没有查看该数据资源的权限。");
  }
});

function back() {
  router.push(returnTarget(route.query.from, mapping.value ? "/data/mappings" : "/data/sources?view=" + view.value));
}
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回列表" :title="String(detail?.name || '数据资源')" :status="detail ? status : ''" :owner="String(detail?.owner_name || detail?.owner || '')" @back="back">
      <button v-if="session.build && detail" class="create edit-action" type="button" @click="router.push({ path: route.path + '/edit', query: { ...route.query, from: route.fullPath } })">编辑</button>
    </PageHeader>
    <div class="form-body">
      <p class="crumb-line">{{ crumb }}　/　{{ detail?.name || "—" }}</p>
      <p v-if="denied" class="error">{{ error }}</p>
      <p v-else-if="error" class="error">{{ error }}</p>
      <p v-if="detail && versions.length > 1" class="version-line">当前版本　{{ detail.version || "—" }}　<button class="text-link" type="button" @click="historyOpen = true">版本历史</button></p>
      <template v-if="detail && mapping">
        <section class="sheet">
          <h2>映射上下文</h2>
          <div class="pair">
            <div><small>本体模型</small><p>{{ detail.model_name || detail.model || "—" }}</p></div>
            <div><small>物理数据源</small><p>{{ detail.source_name || detail.source || "—" }}</p></div>
            <div><small>数据资源</small><p>{{ detail.resource_name || detail.resource || "—" }}</p></div>
            <div><small>映射类型</small><p>{{ mappingType || "—" }}</p></div>
          </div>
        </section>
        <section v-if="mappingType === '图映射'" class="sheet">
          <h2>图结构对应关系</h2>
          <div class="pair">
            <div><small>起点业务对象</small><p>{{ detail.graph_start || "—" }}</p></div>
            <div><small>终点业务对象</small><p>{{ detail.graph_end || "—" }}</p></div>
            <div><small>起点标签</small><p>{{ detail.start_label || "—" }}</p></div>
            <div><small>终点标签</small><p>{{ detail.end_label || "—" }}</p></div>
            <div><small>关系类型</small><p>{{ detail.relation_type || "—" }}</p></div>
            <div><small>关系方向</small><p>{{ detail.direction || "—" }}</p></div>
          </div>
        </section>
        <section v-else-if="mappingType === '结果绑定'" class="sheet">
          <h2>逐度量结果绑定</h2>
          <div class="pair">
            <div><small>业务指标</small><p>{{ detail.metric_name || detail.metric_id || "—" }}</p></div>
            <div><small>结果行键</small><p>{{ detail.id_column || "—" }}</p></div>
            <div><small>度量值</small><p>{{ detail.measure || "—" }}</p></div>
            <div><small>完整结果粒度</small><p>{{ detail.grain || "—" }}</p></div>
            <div><small>时间角色与粒度</small><p>{{ detail.time_role || "—" }}</p></div>
            <div><small>合并策略</small><p>{{ detail.rollup || "—" }}</p></div>
          </div>
          <div><small>贡献字段或范围证明说明</small><p>{{ detail.contrib || "—" }}</p></div>
        </section>
        <section v-else class="sheet">
          <h2>对象与字段映射</h2>
          <div class="pair">
            <div><small>语义对象</small><p>{{ detail.object_name || detail.object || "—" }}</p></div>
            <div><small>物理标识列</small><p>{{ detail.id_column || "—" }}</p></div>
          </div>
          <div><small>业务标识模板</small><p>{{ detail.iri_template || "—" }}</p></div>
          <div v-for="(item, index) in mappings" :key="index" class="map-card pair">
            <div><small>映射项 {{ index + 1 }}　对象属性或关系</small><p>{{ item.property || item.name || "—" }}</p></div>
            <div><small>物理列</small><p>{{ item.column || "—" }}</p></div>
          </div>
          <p v-if="!mappings.length" class="empty">服务端未返回字段映射。</p>
        </section>
      </template>
      <template v-else-if="detail">
        <section class="sheet pair">
          <h2 class="span-2">{{ view === 'sources' ? '数据源连接' : '物理资源' }}</h2>
          <div><small>{{ view === 'sources' ? '数据源类型' : '所属数据源' }}</small><p>{{ detail.resource_type || detail.source_type || detail.source_name || "—" }}</p></div>
          <div><small>{{ view === 'sources' ? '凭据引用' : '资源类型' }}</small><p>{{ view === 'sources' ? (detail.credential_ref || "—") : (detail.resource_type || "—") }}</p></div>
          <div v-if="view === 'sources' && detail.resource_type !== '文档库' && detail.source_type !== '文档库'"><small>主机</small><p>{{ detail.host || "—" }}</p></div>
          <div v-if="view === 'sources' && detail.resource_type !== '文档库' && detail.source_type !== '文档库'"><small>端口</small><p>{{ detail.port || "—" }}</p></div>
          <div v-if="view !== 'sources'"><small>数据库 / Schema</small><p>{{ detail.schema || detail.database || "—" }}</p></div>
          <div v-if="view !== 'sources'"><small>{{ view === 'graphs' ? '图集合名称' : '选择表或视图' }}</small><p>{{ detail.physical_name || detail.name || "—" }}</p></div>
          <div v-if="view !== 'sources'"><small>供给方式</small><p>{{ detail.supply || "—" }}</p></div>
          <div v-if="view !== 'sources'" class="span-2"><small>说明</small><p>{{ detail.summary || "—" }}</p></div>
          <button v-if="view !== 'sources' && session.build" class="text-link" type="button" @click="router.push({ path: '/data/mappings', query: { from: route.fullPath } })">进入数据映射</button>
        </section>
        <section v-if="library" class="sheet doc-card">
          <div>
            <h2>库内文档</h2>
            <p>{{ detail.document_count ?? (Array.isArray(detail.documents) ? detail.documents.length : "—") }} 份登记记录</p>
          </div>
          <button class="create" type="button" @click="router.push({ path: '/data/sources/' + id + '/docs', query: { from: route.fullPath } })">管理文档</button>
        </section>
        <section v-if="view !== 'sources'" class="sheet">
          <h2>结构快照</h2>
          <table v-if="fields.length" class="table">
            <thead><tr><th>{{ view === 'graphs' ? '节点标签' : '字段' }}</th><th>{{ view === 'graphs' ? '关系类型' : '字段类型' }}</th><th>{{ view === 'graphs' ? '终点' : '业务说明' }}</th></tr></thead>
            <tbody>
              <tr v-for="(item, index) in fields" :key="index">
                <td>{{ item.name || item.field || item.label || "—" }}</td>
                <td>{{ item.type || item.relation || "—" }}</td>
                <td>{{ item.description || item.comment || item.target || "—" }}</td>
              </tr>
            </tbody>
          </table>
          <p v-else class="empty">服务端未返回结构快照。</p>
        </section>
      </template>
    </div>
    <VersionHistory v-if="historyOpen" :versions="versions" :current="String(detail?.version || '')" @close="historyOpen = false" />
  </div>
</template>

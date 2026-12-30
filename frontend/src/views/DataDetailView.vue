<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, APIError, accessNotice } from "../api";
import PageHeader from "../components/PageHeader.vue";
import VersionHistory from "../components/VersionHistory.vue";
import { loadAllCatalog, relatedCatalogName, type CatalogItem } from "../catalog";
import { dataViewOf, isDocumentLibrary, mappingTypeLabel } from "../data";
import { returnTarget } from "../listState";
import { lifecycleLabel } from "../nav";
import { entityName, localName, type OntologyEntity } from "../ontology";
import { loadModelBundle } from "../semantic";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const mapping = computed(() => route.path.startsWith("/data/mappings"));
const id = computed(() => String(route.params.id || ""));
const detail = ref<Record<string, unknown> | null>(null);
const catalog = ref<CatalogItem[]>([]);
const entities = ref<OntologyEntity[]>([]);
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
    resourceType: typeText.value,
    summary: String(detail.value?.summary || currentItem.value?.summary || ""),
  } as CatalogItem;
  return dataViewOf(item);
});
const currentItem = computed(() => catalog.value.find((item) => item.id === id.value) || null);
const typeText = computed(() => String(detail.value?.resource_type || detail.value?.source_type || currentItem.value?.resourceType || ""));
const library = computed(() => isDocumentLibrary({ resourceType: typeText.value }) || isDocumentLibrary(detail.value || {}));
const mappingType = computed(() => mappingTypeLabel(String(detail.value?.mapping_type || detail.value?.resource_type || currentItem.value?.resourceType || "")));
const credentialLabel = computed(() => {
  const value = String(detail.value?.credential_ref || currentItem.value?.credentialRef || "");
  if (library.value) return value && value !== "无" ? value : "无";
  return value || "—";
});
function catalogLabel(value: unknown) {
  const key = String(value || "");
  if (!key) return "";
  const found = catalog.value.find((item) => item.id === key);
  if (!found) return key;
  return found.kind === "ontology" && found.version && found.version !== "—" ? found.name + " · " + found.version : found.name;
}
function objectLabel(value: unknown) {
  const key = String(value || "");
  if (!key) return "—";
  const found = entities.value.find((item) => item.iri === key || localName(item.iri) === key || entityName(item) === key);
  if (found) return entityName(found) + " · " + localName(found.iri);
  return key.includes(":") || key.includes("/") || key.includes("#") ? localName(key) : key;
}
const modelLabel = computed(() => catalogLabel(detail.value?.model_name) || catalogLabel(detail.value?.model) || catalogLabel(detail.value?.model_id) || "—");
const sourceLabel = computed(() => catalogLabel(detail.value?.source_name) || catalogLabel(detail.value?.source) || catalogLabel(detail.value?.source_id) || relatedCatalogName(catalog.value, currentItem.value?.subject || "") || "—");
const resourceLabel = computed(() => catalogLabel(detail.value?.resource_name) || catalogLabel(detail.value?.resource) || catalogLabel(detail.value?.resource_id) || "—");
const objectNameLabel = computed(() => objectLabel(detail.value?.object_name || detail.value?.object || detail.value?.subject));
const dimLabel = computed(() => {
  const raw = detail.value?.dims || detail.value?.dimensions;
  const list = Array.isArray(raw) ? raw.map(String).filter(Boolean) : typeof raw === "string" && raw.trim() ? raw.split(/[、,，]/).map((item) => item.trim()).filter(Boolean) : [];
  return list.join("、") || "未指定";
});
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
    try {
      catalog.value = (await loadAllCatalog("")).items;
    } catch {
      catalog.value = [];
    }
    if (mapping.value) {
      const modelId = String(detail.value.model_id || detail.value.model || "");
      const modelName = String(detail.value.model_name || "");
      const model = catalog.value.find((item) => item.id === modelId) || catalog.value.find((item) => item.kind === "ontology" && (item.name === modelName || item.name === modelId));
      if (model) {
        try {
          entities.value = (await loadModelBundle(model)).entities;
        } catch {
          entities.value = [];
        }
      }
    }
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
            <div><small>本体模型</small><p>{{ modelLabel }}</p></div>
            <div><small>物理数据源</small><p>{{ sourceLabel }}</p></div>
            <div><small>数据资源</small><p>{{ resourceLabel }}</p></div>
            <div><small>映射类型</small><p>{{ mappingType || "—" }}</p></div>
          </div>
        </section>
        <section v-if="mappingType === '图映射'" class="sheet">
          <h2>图结构对应关系</h2>
          <div class="pair">
            <div><small>起点业务对象</small><p>{{ objectLabel(detail.graph_start) }}</p></div>
            <div><small>终点业务对象</small><p>{{ objectLabel(detail.graph_end) }}</p></div>
            <div><small>起点标签</small><p>{{ detail.start_label || "—" }}</p></div>
            <div><small>终点标签</small><p>{{ detail.end_label || "—" }}</p></div>
            <div><small>关系类型</small><p>{{ detail.relation_type || "—" }}</p></div>
            <div><small>关系方向</small><p>{{ detail.direction || "—" }}</p></div>
            <div><small>节点业务键</small><p>{{ detail.node_key || "—" }}</p></div>
            <div><small>关系属性</small><p>{{ detail.relation_attr || "—" }}</p></div>
          </div>
        </section>
        <section v-else-if="mappingType === '结果绑定'" class="sheet">
          <h2>逐度量结果绑定</h2>
          <div class="pair">
            <div><small>业务指标</small><p>{{ catalogLabel(detail.metric_name) || catalogLabel(detail.metric_id) || "—" }}</p></div>
            <div><small>结果行键</small><p>{{ detail.id_column || "—" }}</p></div>
            <div><small>度量值</small><p>{{ detail.measure || "—" }}</p></div>
            <div><small>完整结果粒度</small><p>{{ detail.grain || "—" }}</p></div>
            <div><small>时间角色与粒度</small><p>{{ detail.time_role || "—" }}</p></div>
            <div><small>合并策略</small><p>{{ detail.rollup || "—" }}</p></div>
          </div>
          <div><small>当前维度</small><p>{{ dimLabel }}</p></div>
          <div><small>贡献字段或范围证明说明</small><p>{{ detail.contrib || "—" }}</p></div>
        </section>
        <section v-else class="sheet">
          <h2>对象与字段映射</h2>
          <div class="pair">
            <div><small>语义对象</small><p>{{ objectNameLabel }}</p></div>
            <div><small>物理标识列</small><p>{{ detail.id_column || "—" }}</p></div>
          </div>
          <div><small>业务标识模板</small><p>{{ detail.iri_template || "—" }}</p></div>
          <article v-for="(item, index) in mappings" :key="index" class="map-card">
            <strong>映射项 {{ index + 1 }}</strong>
            <div class="pair">
              <div><small>对象属性或关系</small><p>{{ item.property || item.name || "—" }}</p></div>
              <div><small>{{ item.target || item.target_key ? "关联键" : "物理列" }}</small><p>{{ item.column || "—" }}</p></div>
            </div>
            <div v-if="item.target || item.target_key || item.via || item.cardinality" class="pair">
              <div><small>目标对象</small><p>{{ objectLabel(item.target) }}</p></div>
              <div><small>目标键</small><p>{{ item.target_key || item.targetKey || "—" }}</p></div>
              <div><small>关联资源</small><p>{{ catalogLabel(item.via) || "—" }}</p></div>
              <div><small>基数</small><p>{{ item.cardinality || "—" }}</p></div>
            </div>
          </article>
          <p v-if="!mappings.length" class="empty">服务端未返回字段映射。</p>
        </section>
      </template>
      <template v-else-if="detail">
        <section class="sheet pair">
          <h2 class="span-2">{{ view === 'sources' ? '数据源连接' : '物理资源' }}</h2>
          <div><small>{{ view === 'sources' ? '数据源类型' : '所属数据源' }}</small><p>{{ view === 'sources' ? (typeText || "—") : sourceLabel }}</p></div>
          <div><small>{{ view === 'sources' ? '凭据引用' : '资源类型' }}</small><p>{{ view === 'sources' ? credentialLabel : (typeText || "—") }}</p></div>
          <div v-if="view === 'sources' && !library"><small>主机</small><p>{{ detail.host || "—" }}</p></div>
          <div v-if="view === 'sources' && !library"><small>端口</small><p>{{ detail.port || "—" }}</p></div>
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

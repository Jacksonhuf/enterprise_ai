<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { api, formatError } from "../api";
import { authoring, saveDraft } from "../authoring";
import OntologyInspector from "../components/OntologyInspector.vue";
import PageHeader from "../components/PageHeader.vue";
import { entityName, graphLayout, graphPageCount, isClass, localName, nearbyEdges, objectAttributes, pageEdges, type GraphEdge, type GraphNode, type OntologyEntity } from "../ontology";
import VersionHistory from "../components/VersionHistory.vue";
import { returnTarget } from "../listState";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const editing = computed(() => route.path.endsWith("/edit"));
const domain = ref(String(route.query.domain || route.params.domain || ""));
const model = ref(String(route.params.model || route.params.id || ""));
const version = ref(String(route.params.version || route.query.version || ""));
const versions = ref<string[]>([]);
const entities = ref<OntologyEntity[]>([]);
const selected = ref<OntologyEntity | null>(null);
const nodes = ref<GraphNode[]>([]);
const edges = ref<GraphEdge[]>([]);
const query = ref("");
const error = ref("");
const loading = ref(true);
const inspector = ref<{ reveal: (key: string) => void; snapshot: () => { expanded: string; showAllAttrs: boolean; showAllRels: boolean }; restore: (state: { expanded?: string; showAllAttrs?: boolean; showAllRels?: boolean }) => void } | null>(null);
const saved = ref("");
const inspectorKey = computed(() => "cognara_ontology_inspector:" + route.path.replace(/\/edit$/, ""));
const title = ref("本体模型");
const status = ref("");
const fullGraph = ref(false);
const graphPage = ref(0);
const zoom = ref(1);
const checked = ref(false);
const annotations = ref<Record<string, string>>({});
const dirty = ref(false);
const historyOpen = ref(false);
const classes = computed(() => entities.value.filter(isClass).filter((item) => !query.value || (item.annotation?.name || item.labels[0]?.[0] || item.iri).includes(query.value) || objectAttributes(item.iri, entities.value).some((attr) => attr.name.includes(query.value))));
const nearby = computed(() => (selected.value ? nearbyEdges(selected.value.iri, edges.value) : []));
const shownEdges = computed(() => (fullGraph.value ? edges.value : pageEdges(nearby.value, graphPage.value)));
const shownNodes = computed(() => {
  if (fullGraph.value) return nodes.value;
  const ids = new Set<string>([selected.value?.iri || "", ...shownEdges.value.flatMap((edge) => [edge.source, edge.target])].filter(Boolean));
  const picked = nodes.value.filter((node) => ids.has(node.iri));
  return picked.length ? picked : nodes.value.filter((node) => node.iri === selected.value?.iri);
});
const layout = computed(() => graphLayout(shownNodes.value, selected.value?.iri || ""));
const backLabel = computed(() => (typeof route.query.from === "string" && route.query.from.includes("/assets/ontology/") && !route.query.from.includes("/edit") ? "返回详情" : "返回列表"));
const pageLabel = computed(() => graphPage.value + 1 + " / " + graphPageCount(nearby.value.length));

watch(selected, () => {
  graphPage.value = 0;
});

async function resolveIdentity() {
  if (domain.value && model.value) return;
  const id = String(route.params.id || "");
  if (!id) return;
  const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(id) + "/context?level=STANDARD");
  domain.value = domain.value || String(detail.domain || detail.professional_domain || "");
  model.value = String(detail.model || detail.model_key || detail.professional_id || model.value);
  version.value = version.value || String(detail.version || detail.model_version || "");
  title.value = String(detail.name || title.value);
  status.value = String(detail.status || detail.display_status || status.value);
}

async function loadVersions() {
  if (!domain.value || !model.value) return;
  const page = await authoring<{ versions?: string[] }>("/model-versions", { domain: domain.value, model: model.value, after: "" });
  versions.value = page.versions || [];
  if (!version.value && versions.value.length) version.value = versions.value[versions.value.length - 1];
}

async function loadVersion() {
  if (!domain.value || !model.value) {
    error.value = "缺少业务域或模型标识，无法查询版本。请从本体模型列表打开，并核对资产绑定。";
    return;
  }
  if (!version.value) {
    error.value = "当前还没有可打开的模型版本。";
    return;
  }
  const page = await authoring<{ entities?: OntologyEntity[]; name?: string; status?: string; annotations?: Record<string, string> }>("/version-browser", { domain: domain.value, model: model.value, version: version.value, after: "" });
  entities.value = page.entities || [];
  title.value = page.name || model.value;
  status.value = page.status || "";
  if (page.annotations) annotations.value = { ...page.annotations };
  const remembered = readInspectorMemory();
  selected.value = classes.value.find((item) => item.iri === remembered?.selected) || classes.value[0] || entities.value[0] || null;
  const graph = await authoring<{ nodes?: GraphNode[]; edges?: GraphEdge[] }>("/version-graph", { domain: domain.value, model: model.value, version: version.value, query: "" });
  nodes.value = graph.nodes || [];
  edges.value = graph.edges || [];
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    await resolveIdentity();
    await loadVersions();
    await loadVersion();
  } catch (cause) {
    error.value = formatError(cause);
    entities.value = [];
    nodes.value = [];
    edges.value = [];
  } finally {
    loading.value = false;
    await nextTick();
    const remembered = readInspectorMemory();
    if (remembered) inspector.value?.restore(remembered);
  }
}

function readInspectorMemory() {
  try {
    const raw = sessionStorage.getItem(inspectorKey.value);
    return raw ? JSON.parse(raw) as { selected?: string; expanded?: string; showAllAttrs?: boolean; showAllRels?: boolean } : null;
  } catch {
    return null;
  }
}

function rememberInspector() {
  const snap = inspector.value?.snapshot();
  sessionStorage.setItem(inspectorKey.value, JSON.stringify({ selected: selected.value?.iri || "", ...(snap || {}) }));
}

onMounted(load);
onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));

async function openObject(iri: string) {
  const local = entities.value.find((entity) => entity.iri === iri);
  if (local) {
    selected.value = local;
    return;
  }
  try {
    const result = await authoring<{ entity: OntologyEntity }>("/version-browser", { domain: domain.value, model: model.value, version: version.value, iri });
    selected.value = result.entity;
  } catch (cause) {
    error.value = formatError(cause);
  }
}

function back() {
  router.push(returnTarget(route.query.from, "/assets/ontology"));
}

function annotate(id: string, value: string) {
  annotations.value = { ...annotations.value, [id]: value };
  dirty.value = true;
}

async function saveAnnotations() {
  error.value = "";
  saved.value = "";
  if (!checked.value) {
    error.value = "请先核对模型内容。";
    return;
  }
  const body = { domain: domain.value, model: model.value, version: version.value, annotations: annotations.value };
  try {
    await saveDraft("/model-annotations", body, () => authoring("/model-annotations", body));
    dirty.value = false;
    rememberInspector();
    saved.value = "服务端已返回语义标注保存结果。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}

function startEdit() {
  rememberInspector();
  router.push({ path: route.path + "/edit", query: { ...route.query, from: route.fullPath } });
}

async function openEdge(edge: GraphEdge) {
  const current = selected.value?.iri || "";
  const owner = current && (edge.source === current || edge.target === current) ? current : edge.source;
  await openObject(owner);
  await nextTick();
  inspector.value?.reveal("rel:" + edge.source + ":" + edge.predicate + ":" + edge.target);
}

async function pickAttr(item: OntologyEntity, key: string) {
  selected.value = item;
  await nextTick();
  inspector.value?.reveal(key);
}

function edgeLabel(edge: GraphEdge) {
  const predicate = entities.value.find((item) => item.iri === edge.predicate);
  return predicate ? entityName(predicate) : localName(edge.predicate);
}

function nodeLabel(node: GraphNode) {
  return node.name || localName(node.iri);
}
</script>

<template>
  <div class="form-page ontology-page">
    <PageHeader :back-label="backLabel" :title="title" :status="status" @back="back">
      <button v-if="session.user && !editing && !loading && !error" class="create edit-action" type="button" @click="startEdit">编辑</button>
    </PageHeader>
    <div class="onto-meta">
      <span>{{ model || "—" }}<template v-if="version">_v{{ version }}</template></span>
      <template v-if="!loading && !error">
        <span>{{ classes.length }} 个对象</span>
        <span>{{ edges.length }} 条关系</span>
        <span>{{ Object.keys(annotations).length }} 条已标注</span>
      </template>
      <button v-if="versions.length > 1" class="text-link" type="button" @click="historyOpen = true">版本历史</button>
      <button class="text-link" type="button" @click="router.push({ path: '/data/mappings', query: { from: route.fullPath } })">进入数据映射</button>
    </div>
    <p v-if="loading" class="notice">正在读取模型版本。</p>
    <p v-else-if="error" class="error">{{ error }}</p>
    <div v-else class="ontology">
      <section class="panel onto-tree">
        <h2>业务对象　{{ classes.length }}</h2>
        <input v-model="query" placeholder="搜索对象或属性" />
        <div v-for="item in classes" :key="item.iri">
          <button class="tree-row" :class="{ on: selected?.iri === item.iri }" type="button" @click="selected = item"><span class="tree-mark" aria-hidden="true">{{ selected?.iri === item.iri ? "▾" : "▸" }}</span>{{ item.annotation?.name || item.labels[0]?.[0] || localName(item.iri) }}</button>
          <button v-for="attr in selected?.iri === item.iri ? objectAttributes(item.iri, entities) : []" :key="attr.key" class="tree-attr" type="button" @click="pickAttr(item, attr.key)"><span class="tree-mark" aria-hidden="true">◇</span>{{ attr.name }}</button>
        </div>
        <p v-if="!classes.length" class="empty">服务端未返回对象列表。</p>
      </section>
      <section class="panel onto-graph">
        <div class="panel-head">
          <h2>{{ fullGraph ? "全图" : "直接关系" }}</h2>
          <button class="text-link" type="button" @click="fullGraph = !fullGraph; graphPage = 0">{{ fullGraph ? "直接关系" : "查看全图" }}</button>
        </div>
        <svg class="graph" viewBox="0 0 640 420" role="img" aria-label="本体对象关系图">
          <g :transform="'translate(320 210) scale(' + zoom + ') translate(-320 -210)'">
            <g v-for="edge in shownEdges" :key="edge.source + edge.predicate + edge.target" class="graph-edge" @click.stop="openEdge(edge)">
              <line :x1="layout.find((node) => node.iri === edge.source)?.x || 0" :y1="layout.find((node) => node.iri === edge.source)?.y || 0" :x2="layout.find((node) => node.iri === edge.target)?.x || 0" :y2="layout.find((node) => node.iri === edge.target)?.y || 0" stroke="#98a2b3" />
              <text class="graph-edge-label" :x="((layout.find((node) => node.iri === edge.source)?.x || 0) + (layout.find((node) => node.iri === edge.target)?.x || 0)) / 2" :y="((layout.find((node) => node.iri === edge.source)?.y || 0) + (layout.find((node) => node.iri === edge.target)?.y || 0)) / 2 - 6" text-anchor="middle">{{ edgeLabel(edge) }}</text>
            </g>
            <g v-for="node in layout" :key="node.iri" class="graph-node" @click="openObject(node.iri)">
              <rect :x="node.x - 72" :y="node.y - 26" width="144" height="52" rx="12" :fill="selected?.iri === node.iri ? '#315ef5' : '#fff'" :stroke="selected?.iri === node.iri ? '#315ef5' : '#d5deeb'" />
              <g :transform="'translate(' + (node.x - 62) + ' ' + (node.y - 8) + ')'">
                <path d="M2 3h10M2 8h10M2 13h10" :stroke="selected?.iri === node.iri ? '#dbe4ff' : '#315ef5'" stroke-width="1.4" stroke-linecap="round" />
              </g>
              <text :x="node.x + 6" :y="node.y - 2" text-anchor="middle" font-size="12" :fill="selected?.iri === node.iri ? '#fff' : '#192944'">{{ nodeLabel(node) }}</text>
              <text :x="node.x + 6" :y="node.y + 14" text-anchor="middle" font-size="10" :fill="selected?.iri === node.iri ? '#dbe4ff' : '#66758c'">{{ localName(node.iri) }}</text>
            </g>
          </g>
        </svg>
        <p v-if="!nodes.length" class="empty">服务端未返回关系图节点。</p>
        <div class="graph-tools">
          <button type="button" @click="zoom = Math.max(0.6, Number((zoom - 0.1).toFixed(1)))">−</button>
          <button type="button" @click="zoom = Math.min(1.8, Number((zoom + 0.1).toFixed(1)))">＋</button>
          <button type="button" @click="zoom = 1">适应画布</button>
          <span class="spacer"></span>
          <button type="button" :disabled="fullGraph || graphPage <= 0" @click="graphPage -= 1">上一组</button>
          <span>{{ fullGraph ? "全图" : pageLabel }}</span>
          <button type="button" :disabled="fullGraph || graphPage + 1 >= graphPageCount(nearby.length)" @click="graphPage += 1">下一组</button>
        </div>
      </section>
      <OntologyInspector ref="inspector" :entity="selected" :entities="entities" :edges="edges" :editing="editing" :annotations="annotations" @open="openObject" @annotate="annotate" />
    </div>
    <p v-if="saved" class="notice">{{ saved }}</p>
    <p v-if="editing" class="ack-row"><label><input v-model="checked" type="checkbox" /> 已核对模型内容</label></p>
    <footer v-if="editing" class="form-foot">
      <span>模型结构以 TTL 模型包为准，当前只保存语义标注</span>
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="back">取消</button>
      <button class="create" type="button" :disabled="!dirty || !checked" @click="saveAnnotations">保存</button>
    </footer>
    <VersionHistory v-if="historyOpen" :versions="versions" :current="version" @close="historyOpen = false" />
  </div>
</template>

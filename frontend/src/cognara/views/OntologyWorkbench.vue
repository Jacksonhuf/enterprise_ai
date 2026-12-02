<template>
  <section :aria-busy="loading">
    <header class="page-header">
      <div>
        <router-link v-if="!isDirectory" :to="ontologyRoot">本体模型</router-link>
        <h1>{{ isImport ? "导入本体模型" : isDirectory ? "本体模型" : "本体模型版本" }}</h1>
        <p v-if="!isDirectory && !isImport" class="iri">{{ key.domain }} / {{ key.model }} / {{ key.version }}</p>
      </div>
      <router-link v-if="isDirectory" :to="ontologyRoot + '/import'">导入本体模型</router-link>
      <router-link v-if="comparisonReturn" :to="comparisonReturn">返回原版本对比</router-link>
    </header>

    <asset-creation-draft v-if="isImport" mode="model" inline />
    <template v-else-if="isDirectory">
      <ontology-model-search @open="openModel" />
      <form class="lookup" @submit.prevent="searchVersions">
        <h2>查找模型版本</h2>
        <label>业务域<input v-model.trim="domain" required maxlength="64" /></label>
        <label>模型标识<input v-model.trim="model" required maxlength="64" /></label>
        <button type="submit" :disabled="loading">查找版本</button>
        <label>精确版本标识（可选）<input v-model.trim="version" maxlength="64" /></label>
        <button type="button" :disabled="!domain || !model || !version" @click="openVersion">直接打开版本</button>
      </form>
      <p v-if="directoryError" role="alert">
        {{ directoryError }}
        <button type="button" :disabled="loading" @click="searchVersions">重试查询</button>
      </p>
      <p v-if="loading && !directory" class="state-note" role="status">正在查找模型版本…</p>
      <section v-if="directory" class="lookup version-results" aria-label="查询结果">
        <h2>{{ directory.name }}</h2>
        <p class="iri">{{ directory.key.domain }} / {{ directory.key.model }}</p>
        <p v-if="!directory.versions.length">此模型尚未导入版本。</p>
        <ul v-else>
          <li v-for="item in directory.versions" :key="item">
            <router-link :to="ontologyVersionPath(directory.key.domain, directory.key.model, item)">{{ item }}</router-link>
          </li>
        </ul>
        <button v-if="directory.next_after" type="button" :disabled="loading" @click="loadMoreVersions">加载更多版本</button>
      </section>
    </template>

    <template v-else>
      <p v-if="error" role="alert">{{ error }} <button type="button" @click="retry">重试</button></p>
      <p v-if="loading && !page" class="state-note" role="status">正在读取本体版本…</p>
      <template v-if="page">
        <p class="iri"><strong>候选版本</strong> · 包摘要 {{ page.digest }}</p>
        <accessible-tabs v-model="tab" label="版本视图" panel-id="ontology-version-panel">
          <t-tab-panel value="structure" label="结构列表" />
          <t-tab-panel value="topology" label="三元组拓扑" />
          <t-tab-panel value="validation" label="导入校验" />
          <t-tab-panel value="graph" label="全图概览" />
          <t-tab-panel value="comparison" label="版本对比" />
          <t-tab-panel value="references" label="跨模型引用" />
        </accessible-tabs>
        <div id="ontology-version-panel">
          <ontology-graph v-if="tab === 'graph'" :version-key="key" @open="openGraphObject" @denied="denyGraphAccess" />
          <ontology-version-comparison v-else-if="tab === 'comparison'" :version-key="key" :initial-target="comparisonTarget" />
          <ontology-references v-else-if="tab === 'references'" :version-key="key" :selected-iri="selected?.iri" />
          <ul v-else-if="tab === 'validation'">
            <li v-for="check in page.validation" :key="check.stage">
              第 {{ check.stage }} 级 · {{ check.status }}
              <span v-if="check.diagnostics?.length">（{{ check.diagnostics.join("、") }}）</span>
            </li>
          </ul>
          <template v-else>
            <div class="objects">
              <section aria-label="本页对象">
                <label>筛选本页对象<input v-model.trim="query" placeholder="名称或 IRI" /></label>
                <p v-if="!filtered.length">本页没有匹配的对象。</p>
                <p v-if="!page.entities.length" class="state-note">当前版本没有可展示的对象。</p>
                <ul class="entity-list" aria-label="本页对象列表，可用上下方向键移动" @keydown="moveEntityFocus">
                  <li v-for="entity in filtered" :key="entity.iri">
                    <button type="button" :aria-pressed="selected?.iri === entity.iri" @click="chooseEntity(entity)">{{ entityName(entity) }}</button>
                  </li>
                </ul>
                <div class="paging">
                  <button type="button" :disabled="loading || cursors.length < 2" @click="previousPage">上一页</button>
                  <button type="button" :disabled="loading || !page.next_after" @click="nextPage">下一页</button>
                </div>
              </section>
              <section v-if="selected" class="entity-detail">
                <button v-if="previousEntity" type="button" @click="goBackToEntity">返回上一对象</button>
                <h2 ref="entityHeading" tabindex="-1">{{ entityName(selected) }}</h2>
                <p v-if="targetLoading" role="status">正在读取关联对象</p>
                <p v-if="targetError" role="alert">{{ targetError }}</p>
                <p class="iri">{{ selected.iri }}</p>
                <p>{{ selected.kinds.join(" · ") }}<span v-if="selected.external_placeholder"> · 外部占位声明</span></p>
                <p v-if="description">{{ description }}</p>
                <p v-if="!focus?.direct.length">此对象没有可展示的直接结构关系。</p>
                <template v-if="tab === 'topology'">
                  <ul class="graph" aria-label="关系拓扑">
                    <li v-for="edge in focus?.direct" :key="edge.predicate + edge.target">
                      <span class="node">{{ entityName(selected) }}</span>
                      <span class="edge">{{ edge.predicate }} →</span>
                      <button type="button" class="node iri" :disabled="loading || targetLoading" @click="selectTarget(edge.target)">{{ targetLabel(edge.target) }}</button>
                    </li>
                  </ul>
                  <div v-if="focus?.projection">
                    <h3>对象属性投影</h3>
                    <p class="iri">{{ targetLabel(focus.projection.from) }} → {{ focus.projection.predicate }} → {{ targetLabel(focus.projection.to) }}</p>
                    <p>依据该属性的定义域和值域。</p>
                  </div>
                </template>
                <dl v-else class="iri">
                  <template v-for="edge in focus?.direct" :key="edge.predicate + edge.target">
                    <dt>{{ edge.predicate }}</dt><dd>{{ edge.target }}</dd>
                  </template>
                </dl>
                <template v-if="selected.restrictions.length">
                  <h3>OWL 约束</h3>
                  <ul class="iri"><li v-for="constraint in selected.restrictions" :key="JSON.stringify(constraint)">{{ constraint.join(" · ") }}</li></ul>
                </template>
              </section>
            </div>
          </template>
        </div>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { TabPanel as TTabPanel } from "tdesign-vue-next/es/tabs";
import { api, APIError, prefix } from "../api";
import AccessibleTabs from "../components/AccessibleTabs.vue";
import AssetCreationDraft from "../components/AssetCreationDraft.vue";
import OntologyModelSearch from "../components/OntologyModelSearch.vue";
import OntologyGraph from "../components/OntologyGraph.vue";
import { comparisonReturnLocation } from "../ontologyComparisonLinks";
import OntologyVersionComparison from "../components/OntologyVersionComparison.vue";
import OntologyReferences from "../components/OntologyReferences.vue";
import { entityName, ontologyFocus, ontologyRoot, ontologyVersionPath, type OntologyEntity } from "../ontologyVersion";
import { nextRovingIndex, type RovingFocusKey } from "../rovingFocus";

type VersionPage = {
  digest: string;
  entities: OntologyEntity[];
  next_after: string | null;
  validation: { stage: number; status: string; diagnostics?: string[] }[];
};
const route = useRoute();
const router = useRouter();
const isDirectory = route.path === ontologyRoot;
const isImport = route.path === ontologyRoot + "/import";
const key = { domain: String(route.params.domain ?? ""), model: String(route.params.model ?? ""), version: String(route.params.version ?? "") };
const comparisonReturn = computed(() => comparisonReturnLocation(key, route.query));
const domain = ref("");
const model = ref("");
const version = ref("");
type ModelSelector = { domain: string; model: string };
type VersionDirectory = { name: string; versions: string[]; next_after: string | null };
const directory = ref<(VersionDirectory & { key: ModelSelector }) | null>(null);
const directoryError = ref("");
const comparisonTarget = typeof route.query.compare === "string" ? route.query.compare : undefined;
const tab = ref(comparisonTarget ? "comparison" : "structure");
const loading = ref(false);
const error = ref("");
const lastRequest = ref({ after: "", history: [""] });

function moveEntityFocus(event: KeyboardEvent) {
  if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
  const list = event.currentTarget as HTMLElement;
  const buttons = [...list.querySelectorAll<HTMLButtonElement>(".entity-list button")];
  const current = buttons.indexOf(document.activeElement as HTMLButtonElement);
  const next = nextRovingIndex(current, buttons.length, event.key as RovingFocusKey);
  if (next === null) return;
  event.preventDefault();
  buttons[next]?.focus();
}
const page = ref<VersionPage | null>(null);
const query = ref("");
const selected = ref<OntologyEntity | null>(null);
const previousEntity = ref<OntologyEntity | null>(null);
const entityHeading = ref<HTMLHeadingElement | null>(null);
const targetLoading = ref(false);
const targetError = ref("");
let targetRequest: AbortController | null = null;
const cursors = ref([""]);
const request = new AbortController();
const filtered = computed(() => {
  const needle = query.value.toLowerCase();
  return page.value?.entities.filter(entity => (entityName(entity) + " " + entity.iri).toLowerCase().includes(needle)) ?? [];
});
const focus = computed(() => selected.value && ontologyFocus(selected.value));
const description = computed(() => selected.value?.annotation?.description || selected.value?.comments[0]?.[0]);

function openVersion() {
  if (domain.value && model.value && version.value)
    void router.push(ontologyVersionPath(domain.value, model.value, version.value));
}
function openModel(selector: ModelSelector) {
  if (loading.value) return;
  domain.value = selector.domain;
  model.value = selector.model;
  version.value = "";
  searchVersions();
}
function searchVersions() {
  if (loading.value || !domain.value || !model.value) return;
  directory.value = null;
  void loadVersions({ domain: domain.value, model: model.value }, "");
}
function loadMoreVersions() {
  const current = directory.value;
  if (current?.next_after) void loadVersions(current.key, current.next_after);
}
async function loadVersions(selector: ModelSelector, after: string) {
  if (loading.value) return;
  loading.value = true;
  directoryError.value = "";
  try {
    const result = await api<VersionDirectory>(prefix + "/authoring/model-versions", {
      method: "POST", body: JSON.stringify({ ...selector, after }), signal: request.signal,
    });
    directory.value = {
      ...result, key: selector,
      versions: [...new Set([...(after ? directory.value?.versions ?? [] : []), ...result.versions])],
    };
  } catch (cause) {
    if (request.signal.aborted) return;
    if (cause instanceof APIError && [401, 403, 404].includes(cause.status)) {
      directory.value = null;
      directoryError.value = "无法列出该模型的版本，请核对模型标识与版本目录权限。";
    } else {
      directoryError.value = "B1 版本目录暂不可用，可重试查询。";
    }
  } finally {
    loading.value = false;
  }
}
async function load(after: string, history = cursors.value) {
  if (loading.value) return;
  cancelTarget();
  previousEntity.value = null;
  loading.value = true;
  error.value = "";
  lastRequest.value = { after, history };
  try {
    const result = await api<VersionPage>(prefix + "/authoring/version-browser", {
      method: "POST", body: JSON.stringify({ ...key, after }), signal: request.signal,
    });
    page.value = result;
    cursors.value = history;
    selected.value = result.entities[0] ?? null;
    query.value = "";
  } catch (cause) {
    if (request.signal.aborted) return;
    error.value = cause instanceof APIError && [401, 403, 404].includes(cause.status)
      ? "无法读取该版本，请核对标识与版本访问权限。" : "B1 版本暂不可用。";
    if (cause instanceof APIError && [401, 403, 404].includes(cause.status)) {
      page.value = null;
      selected.value = null;
    }
  } finally {
    loading.value = false;
  }
}
function retry() {
  void load(lastRequest.value.after, lastRequest.value.history);
}
function nextPage() {
  const after = page.value?.next_after;
  if (after) void load(after, [...cursors.value, after]);
}
function previousPage() {
  const history = cursors.value.slice(0, -1);
  if (history.length) void load(history[history.length - 1], history);
}
function findEntity(iri: string) {
  return page.value?.entities.find(entity => entity.iri === iri);
}
function targetLabel(iri: string) {
  const entity = findEntity(iri);
  return entity ? entityName(entity) : iri;
}
function cancelTarget() {
  targetRequest?.abort();
  targetRequest = null;
  targetLoading.value = false;
  targetError.value = "";
}
function chooseEntity(entity: OntologyEntity) {
  cancelTarget();
  previousEntity.value = null;
  selected.value = entity;
}
async function focusEntity(entity: OntologyEntity) {
  selected.value = entity;
  await nextTick();
  entityHeading.value?.focus();
}
function goBackToEntity() {
  const entity = previousEntity.value;
  if (!entity) return;
  cancelTarget();
  previousEntity.value = null;
  void focusEntity(entity);
}
async function selectTarget(iri: string) {
  if (loading.value || targetLoading.value || selected.value?.iri === iri) return;
  targetError.value = "";
  const source = selected.value;
  const local = findEntity(iri);
  if (local) {
    previousEntity.value = source;
    await focusEntity(local);
    return;
  }
  const controller = new AbortController();
  targetRequest = controller;
  targetLoading.value = true;
  try {
    const result = await api<{ entity: OntologyEntity }>(prefix + "/authoring/version-browser", {
      method: "POST", body: JSON.stringify({ ...key, iri }), signal: controller.signal,
    });
    if (targetRequest !== controller) return;
    previousEntity.value = source;
    await focusEntity(result.entity);
  } catch (cause) {
    if (targetRequest !== controller) return;
    if (cause instanceof APIError && [401, 403].includes(cause.status)) {
      page.value = null;
      selected.value = null;
      previousEntity.value = null;
      error.value = "无法读取该版本，请核对标识与版本访问权限。";
    } else {
      targetError.value = cause instanceof APIError && cause.status === 404
        ? "当前版本没有该 IRI 的独立对象定义。" : "暂时无法读取关联对象，请重试。";
    }
  } finally {
    if (targetRequest === controller) {
      targetRequest = null;
      targetLoading.value = false;
    }
  }
}
function openGraphObject(iri: string) {
  tab.value = "topology";
  void nextTick().then(async () => {
    if (selected.value?.iri === iri) entityHeading.value?.focus();
    else await selectTarget(iri);
  });
}
function denyGraphAccess() {
  cancelTarget();
  page.value = null;
  selected.value = null;
  previousEntity.value = null;
  error.value = "无法读取该版本，请核对标识与版本访问权限。";
}
onMounted(async () => {
  if (isDirectory || isImport) return;
  await load("");
  const iri = route.query.iri;
  if (page.value && !comparisonTarget && typeof iri === "string" && iri.length > 0 && iri.length <= 1024) {
    await selectTarget(iri);
  }
});
onBeforeUnmount(() => { request.abort(); cancelTarget(); });
</script>

<style scoped>
.lookup, .entity-detail, .objects > section { padding: 16px; background: white; border-radius: 10px; }
.lookup, label { display: grid; gap: 6px; }
.lookup { max-width: 540px; gap: 12px; }
.version-results { margin-top: 12px; }
input, button { max-width: 100%; padding: 7px; border: 1px solid #bac6d6; border-radius: 6px; background: white; color: inherit; }
button { overflow-wrap: anywhere; }
button[aria-pressed=true] { border-color: var(--td-brand-color); color: var(--td-brand-color); }
.state-note { color: var(--td-text-color-secondary); }
.objects { display: grid; grid-template-columns: minmax(0, 260px) minmax(0, 1fr); gap: 12px; margin-top: 12px; }
.entity-list, .graph { list-style: none; padding: 0; display: grid; gap: 8px; }
.iri, .node { overflow-wrap: anywhere; word-break: break-word; }
.paging, .graph li { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.graph li { padding: 6px; border-bottom: 1px solid #e3e9f1; }
.graph .node { padding: 5px; border-radius: 6px; background: #eef3fc; }
.edge { color: #364b75; }
@media (max-width: 700px) { .objects { grid-template-columns: minmax(0, 1fr); } }
</style>

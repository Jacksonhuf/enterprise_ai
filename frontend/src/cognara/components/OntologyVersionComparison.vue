<template>
  <section class="comparison" :aria-busy="loading">
    <form @submit.prevent="compare">
      <label>对比版本标识 <input v-model.trim="version" maxlength="64" required /></label>
      <label>变更类型
        <select v-model="action">
          <option value="">全部变更</option>
          <option v-for="(label, value) in actions" :key="value" :value="value">{{ label }}</option>
        </select>
      </label>
      <label>筛选 IRI <input v-model.trim="query" maxlength="160" /></label>
      <button type="submit" :disabled="loading">对比版本</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="result">
      <p role="status">从 {{ versionKey.version }} 到 {{ comparedVersion }}，新增 {{ result.totals.ADDED }} 项，移除 {{ result.totals.REMOVED }} 项，变更 {{ result.totals.CHANGED }} 项。</p>
      <details><summary>TTL 包摘要</summary><p>基准 {{ result.baseline_digest }}</p><p>对比 {{ result.target_digest }}</p></details>
      <p v-if="submittedFilters.action || submittedFilters.query" role="status">筛选命中 {{ result.matched_count }} 项。</p>
      <p v-if="!result.items.length">{{ result.totals.ADDED || result.totals.REMOVED || result.totals.CHANGED ? "没有符合筛选条件的变化。" : "两版的已索引结构一致。" }}</p>
      <ul v-else class="changes" aria-label="结构变化">
        <li v-for="(item, i) in result.items" :key="i">
          <strong>{{ actions[item.action] }}</strong>
          <template v-if="item.type === 'ENTITY'">
            <router-link :to="objectLink(item.iri, item.action)">{{ item.iri }}</router-link>
            <template v-if="item.fields.length">
              <p>变更字段 {{ item.fields.map(field => fields[field] || field).join("、") }}</p>
              <button type="button" :aria-expanded="detailIri === item.iri" :disabled="loading" @click="toggleDetails(item.iri)">
                {{ detailIri === item.iri ? "收起字段值" : "查看字段值" }}
              </button>
              <div v-if="detailIri === item.iri" class="field-details" :aria-busy="detailLoading">
                <p v-if="detailLoading" role="status">正在读取字段值</p>
                <p v-if="detailError" role="alert">{{ detailError }}</p>
                <button v-if="detailError" type="button" @click="loadDetails(item.iri)">重试读取字段值</button>
                <section v-for="entry in detailFields" :key="entry.field">
                  <h3>{{ fields[entry.field] || entry.field }}</h3>
                  <div class="field-values">
                    <div v-for="side in sides" :key="side.key" class="field-value">
                      <strong>{{ side.label }}</strong>
                      <ul v-if="entry[side.key].values.length">
                        <li v-for="(value, index) in entry[side.key].values" :key="index">{{ value || "空字符串" }}</li>
                      </ul>
                      <p v-else>无值</p>
                      <p v-if="entry[side.key].truncated">仅显示部分内容，共 {{ entry[side.key].total }} 项。</p>
                    </div>
                  </div>
                </section>
              </div>
            </template>
          </template>
          <template v-else>
            <span>对象属性投影</span>
            <p>{{ item.source }} → {{ item.predicate }} → {{ item.target }}</p>
          </template>
        </li>
      </ul>
      <button v-if="result.next_offset !== null" type="button" :disabled="loading || detailLoading" @click="more">加载更多变化</button>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { api, APIError, prefix } from "../api";
import { ontologyVersionPath, parseOntologyVersion, type OntologyVersionKey } from "../ontologyVersion";

type Action = "ADDED" | "REMOVED" | "CHANGED";
type Change = { type: "ENTITY"; action: Action; iri: string; fields: string[] }
  | { type: "RELATION"; action: Action; source: string; predicate: string; target: string };
type Result = {
  baseline_digest: string;
  target_digest: string;
  totals: Record<Action, number>;
  items: Change[];
  next_offset: number | null;
  matched_count: number;
};
type Preview = { values: string[]; total: number; truncated: boolean };
type FieldDetail = { field: string; before: Preview; after: Preview };
const sides = [{ key: "before", label: "基准值" }, { key: "after", label: "对比值" }] as const;
const props = defineProps<{ versionKey: OntologyVersionKey }>();
const actions: Record<Action, string> = { ADDED: "新增", REMOVED: "移除", CHANGED: "变更" };
const fields: Record<string, string> = {
  kinds: "类型", labels: "名称", comments: "描述", domains: "定义域", ranges: "值域",
  superclasses: "父类", restrictions: "约束", modeling_status: "建模状态", external_placeholder: "外部占位",
};
const version = ref("");
const comparedVersion = ref("");
const action = ref<Action | "">("");
const query = ref("");
const submittedFilters = ref({ action: "", query: "" });
const result = ref<Result | null>(null);
const loading = ref(false);
const error = ref("");
const request = new AbortController();
const detailIri = ref("");
const detailFields = ref<FieldDetail[]>([]);
const detailLoading = ref(false);
const detailError = ref("");
let detailRequest: AbortController | null = null;
const unavailable = "无法读取对比结果，请核对两个版本的标识和读取权限。";

function compare() {
  if (loading.value) return;
  closeDetails();
  result.value = null;
  const { domain, model, version: baseline } = props.versionKey;
  if (!parseOntologyVersion(domain + "/" + model + "/" + version.value) || version.value === baseline) {
    error.value = "请选择同一模型的另一个精确版本。";
    return;
  }
  comparedVersion.value = version.value;
  submittedFilters.value = { action: action.value, query: query.value };
  void load(0);
}
function more() {
  const offset = result.value?.next_offset;
  if (!detailLoading.value && offset != null) void load(offset);
}
function objectLink(iri: string, action: Action) {
  const { domain, model, version: baseline } = props.versionKey;
  return { path: ontologyVersionPath(domain, model, action === "REMOVED" ? baseline : comparedVersion.value), query: { iri } };
}
async function load(offset: number) {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const page = await api<Result>(prefix + "/authoring/version-comparison", {
      method: "POST", signal: request.signal,
      body: JSON.stringify({ ...props.versionKey, compare_to: comparedVersion.value, offset, ...submittedFilters.value }),
    });
    result.value = { ...page, items: [...(offset ? result.value?.items ?? [] : []), ...page.items] };
  } catch (cause) {
    if (request.signal.aborted) return;
    if (cause instanceof APIError && [401, 403, 404].includes(cause.status)) {
      clearRestrictedResults();
    } else {
      error.value = "版本对比暂不可用，请重试。";
    }
  } finally {
    loading.value = false;
  }
}
function clearRestrictedResults() {
  closeDetails();
  result.value = null;
  error.value = unavailable;
}
function closeDetails() {
  detailRequest?.abort();
  detailRequest = null;
  detailIri.value = "";
  detailFields.value = [];
  detailLoading.value = false;
  detailError.value = "";
}
function toggleDetails(iri: string) {
  if (detailIri.value === iri) closeDetails();
  else void loadDetails(iri);
}
async function loadDetails(iri: string) {
  if (loading.value) return;
  closeDetails();
  const controller = new AbortController();
  detailRequest = controller;
  detailIri.value = iri;
  detailLoading.value = true;
  try {
    const data = await api<{ fields: FieldDetail[] }>(prefix + "/authoring/version-comparison", {
      method: "POST", signal: controller.signal,
      body: JSON.stringify({ ...props.versionKey, compare_to: comparedVersion.value, iri }),
    });
    if (detailRequest === controller) detailFields.value = data.fields;
  } catch (cause) {
    if (detailRequest !== controller) return;
    if (cause instanceof APIError && [401, 403].includes(cause.status)) clearRestrictedResults();
    else detailError.value = "暂时无法读取字段值，请重试。";
  } finally {
    if (detailRequest === controller) detailLoading.value = false;
  }
}
onBeforeUnmount(() => { request.abort(); closeDetails(); });
</script>

<style scoped>
.comparison { padding: 16px; background: white; overflow-wrap: anywhere; }
form { display: flex; flex-wrap: wrap; gap: 8px; align-items: end; }
form label { display: grid; gap: 4px; max-width: 100%; }
input, select, button { min-width: 0; max-width: 100%; padding: 7px; border: 1px solid #bac6d6; border-radius: 6px; background: white; }
.changes { padding-left: 20px; }
.changes li { padding: 8px 4px; }
.changes strong { margin-right: 8px; }
.field-details { margin-top: 8px; }
.field-values { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.field-value { padding: 8px; background: #f5f8fc; }
@media (max-width: 600px) { .field-values { grid-template-columns: minmax(0, 1fr); } }
</style>

<template>
  <section class="comparison" :aria-busy="loading || exporting">
    <p v-if="loading" role="status">正在比较版本结构…</p>
    <form @submit.prevent="compare">
      <ontology-comparison-version-picker v-model="version" :version-key="versionKey" />
      <label>变更类型
        <select v-model="action">
          <option value="">全部变更</option>
          <option v-for="(label, value) in actions" :key="value" :value="value">{{ label }}</option>
        </select>
      </label>
      <label>差异类别
        <select v-model="changeType">
          <option value="">全部类别</option>
          <option value="ENTITY">对象定义</option>
          <option value="RELATION">关系投影</option>
        </select>
      </label>
      <label>筛选 IRI <input v-model.trim="query" maxlength="160" /></label>
      <button type="submit" :disabled="loading || exporting">对比版本</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="result">
      <p role="status">从 {{ versionKey.version }} 到 {{ comparedVersion }}，新增 {{ result.totals.ADDED }} 项，移除 {{ result.totals.REMOVED }} 项，变更 {{ result.totals.CHANGED }} 项。</p>
      <router-link :to="comparisonLocation(comparedVersion, versionKey.version)">交换基准和对比版本</router-link>
      <button type="button" :disabled="loading || exporting" @click="copyComparisonLink(false)">复制对比链接</button>
      <button v-if="hasFilters" type="button" :disabled="loading || exporting" @click="copyComparisonLink(true)">复制筛选链接</button>
      <p v-if="submittedFilters.query">筛选链接会包含已提交的 IRI 关键词。</p>
      <label v-if="manualLink" class="comparison-link">对比链接
        <input ref="linkInput" readonly :value="manualLink" />
      </label>
      <p v-if="linkNotice" role="status">{{ linkNotice }}</p>
      <button v-if="result.matched_count" type="button"
        :disabled="loading || detailLoading || exporting || result.matched_count > comparisonExportLimit"
        @click="exportDifferences">下载筛选结果（JSON）</button>
      <p v-if="result.matched_count > comparisonExportLimit">最多可下载 {{ comparisonExportLimit }} 项，请缩小筛选范围。</p>
      <p v-if="exporting" role="status">正在准备下载</p>
      <p v-if="exportNotice" role="status">{{ exportNotice }}</p>
      <p v-if="exportError" role="alert">{{ exportError }}</p>
      <details><summary>TTL 包摘要</summary><p>基准 {{ result.baseline_digest }}</p><p>对比 {{ result.target_digest }}</p></details>
      <p v-if="hasFilters" role="status">筛选命中 {{ result.matched_count }} 项。</p>
      <p v-if="!result.items.length">{{ result.totals.ADDED || result.totals.REMOVED || result.totals.CHANGED ? "没有符合筛选条件的变化。" : "两版的已索引结构一致。" }}</p>
      <ul v-else class="changes" aria-label="结构变化">
        <li v-for="(item, i) in result.items" :key="i">
          <strong>{{ actions[item.action] }}</strong>
          <template v-if="item.type === 'ENTITY'">
            <template v-if="item.action === 'CHANGED'">
              <span>{{ item.iri }}</span>
              <div class="object-versions">
                <router-link :to="objectLink(item.iri, versionKey.version)" :aria-label="'查看基准版本对象 ' + item.iri">查看基准版本</router-link>
                <router-link :to="objectLink(item.iri, comparedVersion)" :aria-label="'查看对比版本对象 ' + item.iri">查看对比版本</router-link>
              </div>
            </template>
            <router-link v-else :to="objectLink(item.iri, changeVersion(item.action))">{{ item.iri }}</router-link>
            <template v-if="item.fields.length">
              <p>变更字段 {{ item.fields.map(field => fields[field] || field).join("、") }}</p>
              <button type="button" :aria-expanded="detailIri === item.iri" :disabled="loading || exporting" @click="toggleDetails(item.iri)">
                {{ detailIri === item.iri ? "收起字段值" : "查看字段值" }}
              </button>
              <div v-if="detailIri === item.iri" class="field-details" :aria-busy="detailLoading">
                <p v-if="detailLoading" role="status">正在读取字段值</p>
                <p v-if="detailError" role="alert">{{ detailError }}</p>
                <button v-if="detailError" type="button" @click="loadDetails(item.iri)">重试读取字段值</button>
                <label v-if="hasCompleteMarkers" class="changed-values-toggle">
                  <input v-model="onlyChangedValues" type="checkbox" />
                  只看增减值
                </label>
                <p v-if="onlyChangedValues && hasTruncatedFields">截短字段仍显示可用预览。</p>
                <section v-for="entry in displayedFields" :key="entry.field">
                  <h3>{{ fields[entry.field] || entry.field }}</h3>
                  <div class="field-values">
                    <div v-for="side in sides" :key="side.key" class="field-value">
                      <strong>{{ side.label }}</strong>
                      <ul v-if="entry[side.key].rows.length">
                        <li v-for="row in entry[side.key].rows" :key="row.index">
                          <span v-if="row.changed" class="value-marker"
                            :class="side.key === 'before' ? 'value-removed' : 'value-added'">{{ side.key === "before" ? "移除值" : "新增值" }}</span>
                          {{ row.value || "空字符串" }}
                        </li>
                      </ul>
                      <p v-else>{{ entry[side.key].values.length ? "无增减值" : "无值" }}</p>
                      <p v-if="entry[side.key].truncated">仅显示部分内容，共 {{ entry[side.key].total }} 项。</p>
                    </div>
                  </div>
                </section>
              </div>
            </template>
          </template>
          <template v-else>
            <span>对象属性投影</span>
            <p>
              <router-link :to="objectLink(item.source, changeVersion(item.action))" :aria-label="'查看来源对象 ' + item.source">{{ item.source }}</router-link>
              →
              <router-link :to="objectLink(item.predicate, changeVersion(item.action))" :aria-label="'查看关系属性 ' + item.predicate">{{ item.predicate }}</router-link>
              →
              {{ item.target }}
            </p>
          </template>
        </li>
      </ul>
      <button v-if="result.next_offset !== null" type="button" :disabled="loading || detailLoading || exporting" @click="more">加载更多变化</button>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, APIError, prefix } from "../api";
import OntologyComparisonVersionPicker from "./OntologyComparisonVersionPicker.vue";
import { comparisonFilterQuery, parseComparisonFilters, type ComparisonFilters } from "../ontologyComparisonLinks";
import { fieldValueRows, type FieldValuePreview } from "../ontologyFieldValues";
import { collectComparisonExport, comparisonExportLimit } from "../ontologyComparisonExport";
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
type FieldDetail = { field: string; before: FieldValuePreview; after: FieldValuePreview };
const sides = [{ key: "before", label: "基准值" }, { key: "after", label: "对比值" }] as const;
const props = defineProps<{ versionKey: OntologyVersionKey; initialTarget?: string }>();
const router = useRouter();
const route = useRoute();
const actions: Record<Action, string> = { ADDED: "新增", REMOVED: "移除", CHANGED: "变更" };
const fields: Record<string, string> = {
  kinds: "类型", labels: "名称", comments: "描述", domains: "定义域", ranges: "值域",
  superclasses: "父类", restrictions: "约束", modeling_status: "建模状态", external_placeholder: "外部占位",
};
const version = ref(props.initialTarget ?? "");
const manualLink = ref("");
const linkNotice = ref("");
const linkInput = ref<HTMLInputElement | null>(null);
const comparedVersion = ref("");
const initialFilters = parseComparisonFilters(props.initialTarget ? route.query : {});
const action = ref(initialFilters.action);
const changeType = ref(initialFilters.change_type);
const query = ref(initialFilters.query);
const submittedFilters = ref<ComparisonFilters>({ action: "", change_type: "", query: "" });
const hasFilters = computed(() => Object.values(submittedFilters.value).some(Boolean));
const result = ref<Result | null>(null);
const loading = ref(false);
const error = ref("");
const exporting = ref(false);
const exportNotice = ref("");
const exportError = ref("");
const request = new AbortController();
const detailIri = ref("");
const detailFields = ref<FieldDetail[]>([]);
const onlyChangedValues = ref(false);
const hasCompleteMarkers = computed(() => detailFields.value.some(entry =>
  entry.before.changed_indices !== undefined && entry.after.changed_indices !== undefined,
));
const hasTruncatedFields = computed(() => detailFields.value.some(entry => entry.before.truncated || entry.after.truncated));
const displayedFields = computed(() => detailFields.value.map(entry => ({
  field: entry.field,
  before: { ...entry.before, rows: fieldValueRows(entry.before, onlyChangedValues.value) },
  after: { ...entry.after, rows: fieldValueRows(entry.after, onlyChangedValues.value) },
})));
const detailLoading = ref(false);
const detailError = ref("");
let detailRequest: AbortController | null = null;
const unavailable = "无法读取对比结果，请核对两个版本的标识和读取权限。";

function compare() {
  if (loading.value || exporting.value) return;
  exportNotice.value = "";
  exportError.value = "";
  manualLink.value = "";
  linkNotice.value = "";
  closeDetails();
  result.value = null;
  const { domain, model, version: baseline } = props.versionKey;
  if (!parseOntologyVersion(domain + "/" + model + "/" + version.value) || version.value === baseline) {
    error.value = "请选择同一模型的另一个精确版本。";
    return;
  }
  comparedVersion.value = version.value;
  submittedFilters.value = { action: action.value, change_type: changeType.value, query: query.value };
  void load(0);
}
function comparisonLocation(baseline: string, target: string) {
  const { domain, model } = props.versionKey;
  return { path: ontologyVersionPath(domain, model, baseline), query: { compare: target } };
}
function comparisonLink(filtered: boolean) {
  const location = comparisonLocation(props.versionKey.version, comparedVersion.value);
  const href = router.resolve({
    ...location, query: { ...location.query, ...(filtered ? comparisonFilterQuery(submittedFilters.value) : {}) },
  }).href;
  return new URL(href, window.location.origin).href;
}
async function copyComparisonLink(filtered: boolean) {
  const link = comparisonLink(filtered);
  try {
    await navigator.clipboard.writeText(link);
    if (!result.value || comparisonLink(filtered) !== link) return;
    manualLink.value = "";
    linkNotice.value = filtered ? "筛选链接已复制。" : "对比链接已复制。";
  } catch {
    if (!result.value || comparisonLink(filtered) !== link) return;
    manualLink.value = link;
    linkNotice.value = "请手动复制对比链接。";
    await nextTick();
    linkInput.value?.focus();
    linkInput.value?.select();
  }
}
function more() {
  const offset = result.value?.next_offset;
  if (!detailLoading.value && !exporting.value && offset != null) void load(offset);
}
function changeVersion(action: Action) {
  return action === "REMOVED" ? props.versionKey.version : comparedVersion.value;
}
function objectLink(iri: string, version: string) {
  const { domain, model, version: baseline } = props.versionKey;
  return {
    path: ontologyVersionPath(domain, model, version),
    query: { iri, fromBaseline: baseline, fromCompare: comparedVersion.value, ...comparisonFilterQuery(submittedFilters.value) },
  };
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
  onlyChangedValues.value = false;
  detailLoading.value = false;
  detailError.value = "";
}
function toggleDetails(iri: string) {
  if (detailIri.value === iri) closeDetails();
  else void loadDetails(iri);
}
async function loadDetails(iri: string) {
  if (loading.value || exporting.value) return;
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
async function exportDifferences() {
  if (loading.value || detailLoading.value || exporting.value ||
      !result.value?.matched_count || result.value.matched_count > comparisonExportLimit) return;
  exporting.value = true;
  exportError.value = "";
  exportNotice.value = "";
  const baseline = { ...props.versionKey };
  const target = { ...baseline, version: comparedVersion.value };
  const filters = { ...submittedFilters.value };
  try {
    const data = await collectComparisonExport<Change, Result>(offset =>
      api<Result>(prefix + "/authoring/version-comparison", {
        method: "POST", signal: request.signal,
        body: JSON.stringify({ ...baseline, compare_to: target.version, ...filters, offset, export_batch: true }),
      }),
    );
    if (request.signal.aborted) return;
    const documentData = { baseline, target, filters, baseline_digest: data.baseline_digest,
      target_digest: data.target_digest, totals: data.totals, matched_count: data.matched_count, items: data.items };
    const url = URL.createObjectURL(new Blob([JSON.stringify(documentData, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = baseline.model + "-" + baseline.version + "-to-" + target.version + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    exportNotice.value = "已准备 " + data.items.length + " 项差异的下载。";
  } catch (cause) {
    if (request.signal.aborted) return;
    if (cause instanceof APIError && [401, 403, 404].includes(cause.status)) clearRestrictedResults();
    else exportError.value = cause instanceof APIError || !(cause instanceof Error)
      ? "暂时无法下载差异，请重试。" : cause.message;
  } finally {
    exporting.value = false;
  }
}
onMounted(() => { if (props.initialTarget) compare(); });
onBeforeUnmount(() => { request.abort(); closeDetails(); });
</script>

<style scoped>
.comparison { padding: 16px; background: white; overflow-wrap: anywhere; }
form { display: flex; flex-wrap: wrap; gap: 8px; align-items: end; }
form label { display: grid; gap: 4px; max-width: 100%; }
input, select, button { min-width: 0; max-width: 100%; padding: 7px; border: 1px solid #bac6d6; border-radius: 6px; background: white; }
.comparison-link { display: grid; gap: 4px; margin-top: 8px; }
.changes { padding-left: 20px; }
.changes li { padding: 8px 4px; }
.changes strong { margin-right: 8px; }
.object-versions { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 4px; }
.field-details { margin-top: 8px; }
.changed-values-toggle { display: inline-flex; align-items: center; gap: 6px; }
.field-values { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.field-value { padding: 8px; background: #f5f8fc; }
.value-marker { margin-right: 6px; padding: 1px 5px; border-radius: 4px; font-size: 12px; }
.value-removed { background: #fdebec; color: #892a36; }
.value-added { background: #e4f4ea; color: #145d36; }
@media (max-width: 600px) { .field-values { grid-template-columns: minmax(0, 1fr); } }
</style>

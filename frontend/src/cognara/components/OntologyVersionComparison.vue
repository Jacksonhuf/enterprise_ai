<template>
  <section class="comparison" :aria-busy="loading">
    <form @submit.prevent="compare">
      <label>对比版本标识 <input v-model.trim="version" maxlength="64" required /></label>
      <button type="submit" :disabled="loading">对比版本</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="result">
      <p role="status">从 {{ versionKey.version }} 到 {{ comparedVersion }}，新增 {{ result.totals.ADDED }} 项，移除 {{ result.totals.REMOVED }} 项，变更 {{ result.totals.CHANGED }} 项。</p>
      <details><summary>TTL 包摘要</summary><p>基准 {{ result.baseline_digest }}</p><p>对比 {{ result.target_digest }}</p></details>
      <p v-if="!result.items.length">两版的已索引结构一致。</p>
      <ul v-else class="changes" aria-label="结构变化">
        <li v-for="(item, i) in result.items" :key="i">
          <strong>{{ actions[item.action] }}</strong>
          <template v-if="item.type === 'ENTITY'">
            <router-link :to="objectLink(item.iri, item.action)">{{ item.iri }}</router-link>
            <p v-if="item.fields.length">变更字段 {{ item.fields.map(field => fields[field] || field).join("、") }}</p>
          </template>
          <template v-else>
            <span>对象属性投影</span>
            <p>{{ item.source }} → {{ item.predicate }} → {{ item.target }}</p>
          </template>
        </li>
      </ul>
      <button v-if="result.next_offset !== null" type="button" :disabled="loading" @click="more">加载更多变化</button>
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
};
const props = defineProps<{ versionKey: OntologyVersionKey }>();
const actions: Record<Action, string> = { ADDED: "新增", REMOVED: "移除", CHANGED: "变更" };
const fields: Record<string, string> = {
  kinds: "类型", labels: "名称", comments: "描述", domains: "定义域", ranges: "值域",
  superclasses: "父类", restrictions: "约束", modeling_status: "建模状态", external_placeholder: "外部占位",
};
const version = ref("");
const comparedVersion = ref("");
const result = ref<Result | null>(null);
const loading = ref(false);
const error = ref("");
const request = new AbortController();

function compare() {
  if (loading.value) return;
  result.value = null;
  const { domain, model, version: baseline } = props.versionKey;
  if (!parseOntologyVersion(domain + "/" + model + "/" + version.value) || version.value === baseline) {
    error.value = "请选择同一模型的另一个精确版本。";
    return;
  }
  comparedVersion.value = version.value;
  void load(0);
}
function more() {
  const offset = result.value?.next_offset;
  if (offset != null) void load(offset);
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
      body: JSON.stringify({ ...props.versionKey, compare_to: comparedVersion.value, offset }),
    });
    result.value = { ...page, items: [...(offset ? result.value?.items ?? [] : []), ...page.items] };
  } catch (cause) {
    if (request.signal.aborted) return;
    if (cause instanceof APIError && [401, 403, 404].includes(cause.status)) {
      result.value = null;
      error.value = "无法读取对比结果，请核对两个版本的标识和读取权限。";
    } else {
      error.value = "版本对比暂不可用，请重试。";
    }
  } finally {
    loading.value = false;
  }
}
onBeforeUnmount(() => request.abort());
</script>

<style scoped>
.comparison { padding: 16px; background: white; overflow-wrap: anywhere; }
form { display: flex; flex-wrap: wrap; gap: 8px; }
input, button { max-width: 100%; padding: 7px; border: 1px solid #bac6d6; border-radius: 6px; background: white; }
.changes { padding-left: 20px; }
.changes li { padding: 8px 4px; }
.changes strong { margin-right: 8px; }
</style>

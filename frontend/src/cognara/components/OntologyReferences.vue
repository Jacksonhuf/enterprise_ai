<template>
  <section class="reference-panel" :aria-busy="loading">
    <form @submit.prevent="loadReferences">
      <label>引用方向
        <select v-model="direction">
          <option value="outgoing">引用其他模型</option>
          <option value="incoming">被其他模型引用</option>
        </select>
      </label>
      <label>其他模型的精确版本{{ direction === "outgoing" ? "（可选）" : "" }}
        <input v-model.trim="otherVersion" :required="direction === 'incoming'" placeholder="业务域/模型标识/版本" maxlength="194" />
      </label>
      <label>{{ direction === "incoming" ? "当前版本的目标 IRI" : "当前版本的来源 IRI（可选）" }}
        <input v-model.trim="iri" :required="direction === 'incoming'" maxlength="1024" />
      </label>
      <button v-if="selectedIri" type="button" @click="iri = selectedIri">使用当前所选对象</button>
      <button type="submit" :disabled="loading">查询引用</button>
    </form>
    <p v-if="loading" role="status">正在读取引用…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="result">
      <p v-if="!result.items.length" role="status">没有匹配的引用记录。</p>
      <p v-if="result.truncated" role="status">仅显示前 100 条，请用对象 IRI 缩小范围。</p>
      <ul class="references-list">
        <li v-for="(item, index) in result.items" :key="JSON.stringify([item.source, item.source_iri, item.relation_iri, item.target_iri, index])">
          <p>{{ item.source_iri }} → {{ item.relation_iri }} → {{ item.target_iri }}</p>
          <span>{{ statusLabels[item.status] || item.status }}</span>
          <router-link v-if="item.counterpart" :to="objectLink(item.counterpart, item.counterpartIri)">
            打开 {{ item.counterpart.domain }}/{{ item.counterpart.model }}/{{ item.counterpart.version }} 的对象
          </router-link>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { api, APIError, prefix } from "../api";
import { ontologyVersionPath, parseOntologyVersion, type OntologyVersionKey } from "../ontologyVersion";

type Reference = {
  source: OntologyVersionKey;
  target: OntologyVersionKey | null;
  source_iri: string;
  relation_iri: string;
  target_iri: string;
  status: string;
};
type DisplayReference = Reference & { counterpart: OntologyVersionKey | null; counterpartIri: string };
const props = defineProps<{ versionKey: OntologyVersionKey; selectedIri?: string }>();
const direction = ref<"outgoing" | "incoming">("outgoing");
const otherVersion = ref("");
const iri = ref("");
const loading = ref(false);
const error = ref("");
const result = ref<{ items: DisplayReference[]; truncated: boolean } | null>(null);
const request = new AbortController();
const statusLabels: Record<string, string> = { RESOLVED: "已解析", UNRESOLVED: "未解析", AMBIGUOUS: "存在多个候选" };

function objectLink(key: OntologyVersionKey, objectIri: string) {
  return { path: ontologyVersionPath(key.domain, key.model, key.version), query: { iri: objectIri } };
}

async function loadReferences() {
  if (loading.value) return;
  const mode = direction.value;
  const other = otherVersion.value ? parseOntologyVersion(otherVersion.value) : null;
  result.value = null;
  error.value = "";
  if ((otherVersion.value && !other) || other?.domain === props.versionKey.domain ||
      (mode === "incoming" && (!other || !iri.value))) {
    error.value = "请核对其他业务域的版本标识及必填的对象 IRI。";
    return;
  }
  loading.value = true;
  try {
    const response = await api<{ items: Reference[]; truncated: boolean }>(prefix + "/authoring/version-references", {
      method: "POST", signal: request.signal,
      body: JSON.stringify({ ...props.versionKey, direction: mode, other, iri: iri.value || null }),
    });
    result.value = {
      truncated: response.truncated,
      items: response.items.map(item => ({
        ...item, counterpart: mode === "incoming" ? item.source : item.target,
        counterpartIri: mode === "incoming" ? item.source_iri : item.target_iri,
      })),
    };
  } catch (cause) {
    if (request.signal.aborted) return;
    error.value = cause instanceof APIError && [401, 403, 404].includes(cause.status)
      ? "无法读取引用，请核对版本存在性和访问权限。" : "引用查询失败，请核对标识后重试。";
  } finally {
    loading.value = false;
  }
}
onBeforeUnmount(() => request.abort());
</script>

<style scoped>
.reference-panel { padding: 16px; background: white; }
form, label { display: grid; gap: 8px; }
form { max-width: 540px; }
input, select, button { min-width: 0; padding: 8px; border: 1px solid #bac6d6; border-radius: 6px; background: white; }
.references-list { padding-left: 20px; overflow-wrap: anywhere; }
.references-list li { padding-bottom: 8px; }
.references-list a { margin-left: 8px; }
</style>

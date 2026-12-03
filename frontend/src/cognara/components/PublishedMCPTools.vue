<template>
  <details v-if="tools.length" class="mcp-tools">
    <summary>应用工具</summary>
    <form @submit.prevent="invoke">
      <label>请选择 MCP 工具
        <select v-model.number="selected" :disabled="busy">
          <option :value="-1" disabled>请选择工具</option>
          <option v-for="(tool, index) in tools" :key="JSON.stringify(tool)" :value="index">{{ tool.tool_name }} · {{ tool.service_id }}</option>
        </select>
      </label>
      <label>工具参数（JSON 对象）
        <textarea v-model="args" rows="3" maxlength="12000" :disabled="busy" spellcheck="false" />
      </label>
      <button type="submit" :disabled="busy || selected < 0">{{ busy ? "调用中…" : "运行工具" }}</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <pre v-if="result" role="status">{{ result }}</pre>
  </details>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { api, formatAPIError, isFailClosedStatus, prefix } from "../api";
import type { MCPToolRef } from "../types";
const props = defineProps<{ appId: string }>();
const tools = ref<MCPToolRef[]>([]), releaseID = ref("");
const selected = ref(-1), args = ref("{}"), result = ref(""), error = ref(""), busy = ref(false);
let controller = new AbortController();
const path = () => prefix + "/apps/" + encodeURIComponent(props.appId) + "/mcp-tools";

async function loadTools() {
  controller.abort();
  controller = new AbortController();
  const { signal } = controller;
  releaseID.value = "";
  tools.value = [];
  selected.value = -1;
  args.value = "{}";
  result.value = error.value = "";
  busy.value = false;
  try {
    const data = await api<{items: MCPToolRef[] | null; release_id: string}>(path(), { signal });
    if (!signal.aborted) {
      tools.value = data.items || [];
      releaseID.value = data.release_id;
    }
  } catch {
    // A denied or unavailable application must not display stale tools.
  }
}

async function invoke() {
  const tool = tools.value[selected.value];
  if (busy.value || !tool) return;
  const { signal } = controller;
  error.value = result.value = "";
  let input: unknown;
  try {
    input = JSON.parse(args.value);
    if (!input || typeof input !== "object" || Array.isArray(input)) throw new Error();
  } catch {
    error.value = "请输入有效的 JSON 参数对象。";
    return;
  }
  busy.value = true;
  try {
    const response = await api<{text: string}>(path() + "/call", {
      method: "POST", body: JSON.stringify({ ...tool, release_id: releaseID.value, arguments: input }), signal,
    });
    if (!signal.aborted) result.value = response.text;
  } catch (e) {
    if (!signal.aborted) {
      error.value = formatAPIError(e);
      if (isFailClosedStatus(e)) args.value = "{}";
    }
  } finally {
    if (!signal.aborted) busy.value = false;
  }
}
watch(() => props.appId, loadTools);
watch(selected, () => { args.value = "{}"; error.value = result.value = ""; });
onMounted(loadTools);
onBeforeUnmount(() => controller.abort());
</script>

<style scoped>
.mcp-tools { margin: 8px 0; padding: 8px 12px; border: 1px solid #dbe3ee; border-radius: 8px; }
form, label { display: grid; gap: 6px; }
form { margin: 8px 0; }
select, textarea { max-width: 100%; }
button { justify-self: start; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>

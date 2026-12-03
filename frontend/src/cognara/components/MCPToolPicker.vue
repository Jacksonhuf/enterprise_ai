<template>
  <div class="mcp-picker">
    <ul v-if="modelValue.length">
      <li v-for="ref in modelValue" :key="JSON.stringify(ref)">
        {{ services.find(item => item.id === ref.service_id)?.name || ref.service_id }} / {{ ref.tool_name }}
        <button type="button" :disabled="disabled" @click="remove(ref)" :aria-label="'移除 ' + ref.tool_name">移除</button>
      </li>
    </ul>
    <button v-if="!loaded" type="button" :disabled="disabled || busy" @click="loadServices">读取 MCP 服务</button>
    <template v-else-if="services.length">
      <label>MCP 服务
        <select v-model="serviceID" :disabled="disabled">
          <option value="">请选择服务</option>
          <option v-for="service in services" :key="service.id" :value="service.id">{{ service.name }}</option>
        </select>
      </label>
      <label v-if="serviceID">只读工具
        <select v-model="toolName" :disabled="disabled || busy">
          <option value="" disabled>请选择工具</option>
          <option v-for="tool in tools" :key="tool.name" :value="tool.name">{{ tool.name }}</option>
        </select>
      </label>
      <button type="button" :disabled="disabled || busy || !toolName || modelValue.length >= 8" @click="add">加入应用</button>
    </template>
    <p v-else>没有启用的 MCP 服务。</p>
    <p v-if="busy" role="status">正在读取目录…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p class="muted">发布前会核验工作区管理员的只读策略。</p>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";
import { api, formatAPIError } from "../api";
import type { MCPToolRef } from "../types";

type Service = {id: string; name: string; enabled: boolean};
type Tool = {name: string; require_approval?: boolean; annotations?: {readOnlyHint?: boolean; destructiveHint?: boolean}};
const props = defineProps<{ modelValue: MCPToolRef[]; disabled: boolean }>();
const emit = defineEmits<{ "update:modelValue": [MCPToolRef[]] }>();
const services = ref<Service[]>([]), tools = ref<Tool[]>([]);
const serviceID = ref(""), toolName = ref(""), error = ref("");
const loaded = ref(false), busy = ref(false);
const lifetime = new AbortController();
let directory = new AbortController();

async function loadServices() {
  busy.value = true;
  error.value = "";
  try {
    const { data } = await api<{data: Service[] | null}>("/api/v1/mcp-services", { signal: lifetime.signal });
    if (lifetime.signal.aborted) return;
    services.value = (data || []).filter(item => item.enabled);
    loaded.value = true;
  } catch (e) {
    if (!lifetime.signal.aborted) error.value = formatAPIError(e);
  } finally {
    busy.value = false;
  }
}
watch(serviceID, async id => {
  directory.abort();
  directory = new AbortController();
  const { signal } = directory;
  tools.value = [];
  toolName.value = "";
  error.value = "";
  busy.value = Boolean(id);
  if (!id) return;
  try {
    const { data } = await api<{data: Tool[] | null}>("/api/v1/mcp-services/" + encodeURIComponent(id) + "/tools", { signal });
    if (!signal.aborted) {
      tools.value = (data || []).filter(tool => tool.annotations?.readOnlyHint && !tool.annotations.destructiveHint && !tool.require_approval);
      if (!tools.value.length) error.value = "服务没有声明可选的只读工具。";
    }
  } catch (e) {
    if (!signal.aborted) error.value = formatAPIError(e);
  } finally {
    if (!signal.aborted) busy.value = false;
  }
});
function add() {
  if (!tools.value.some(tool => tool.name === toolName.value) || props.modelValue.length >= 8) return;
  const ref = { service_id: serviceID.value, tool_name: toolName.value };
  if (props.modelValue.some(item => item.service_id === ref.service_id && item.tool_name === ref.tool_name)) return;
  emit("update:modelValue", [...props.modelValue, ref]);
}
function remove(ref: MCPToolRef) {
  emit("update:modelValue", props.modelValue.filter(item => item.service_id !== ref.service_id || item.tool_name !== ref.tool_name));
}
onBeforeUnmount(() => { lifetime.abort(); directory.abort(); });
</script>

<style scoped>
.mcp-picker { display: grid; gap: 8px; width: 100%; }
label { display: grid; gap: 4px; }
select { max-width: 100%; }
button { justify-self: start; }
</style>

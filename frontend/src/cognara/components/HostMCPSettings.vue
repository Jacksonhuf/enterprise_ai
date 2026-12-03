<template>
  <section class="mcp-settings">
    <details>
      <summary>添加 MCP 服务</summary>
      <form @submit.prevent="addService">
        <label>服务名称 <input v-model.trim="name" maxlength="100" required /></label>
        <label>服务地址 <input v-model.trim="url" type="url" required /></label>
        <label>连接方式
          <select v-model="transport">
            <option value="http-streamable">Streamable HTTP</option>
            <option value="sse">SSE</option>
          </select>
        </label>
        <label>认证方式
          <select v-model="authType">
            <option value="">无认证</option>
            <option value="bearer">Bearer</option>
            <option value="api_key">API Key</option>
          </select>
        </label>
        <button type="submit" :disabled="busy">添加服务</button>
      </form>
    </details>
    <label>管理服务
      <select v-model="serviceID" :disabled="busy">
        <option value="">请选择服务</option>
        <option v-for="service in services" :key="service.id" :value="service.id">{{ service.name }}</option>
      </select>
    </label>
    <template v-if="serviceID">
      <form v-if="selectedService?.auth_config?.auth_type === 'bearer' || selectedService?.auth_config?.auth_type === 'api_key'" @submit.prevent="saveCredential">
        <label>服务凭证 <input v-model="secret" type="password" autocomplete="off" required /></label>
        <button type="submit" :disabled="busy">保存凭证</button>
      </form>
      <button type="button" :disabled="busy" @click="testService">测试连接并读取工具</button>
      <ul v-if="tools.length">
        <li v-for="tool in tools" :key="tool.name">
          <strong>{{ tool.name }}</strong>
          <span v-if="policyFor(tool.name)?.enabled === false"> · 已停用</span>
          <span v-else-if="policyFor(tool.name)?.risk === 'read'"> · 已标记只读</span>
          <span v-if="policyFor(tool.name)?.require_approval || tool.require_approval"> · 需要人工审批</span>
          <button v-if="tool.annotations?.readOnlyHint && !tool.annotations.destructiveHint" type="button" :disabled="busy"
            @click="setPolicy(tool, true)">启用并标记只读</button>
          <button type="button" :disabled="busy" @click="setPolicy(tool, false)">停用</button>
        </li>
      </ul>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="feedback" role="status">{{ feedback }}</p>
    <p class="muted">只读策略应与服务提供方的实际行为一致。应用中发布工具引用后，用户才可调用。</p>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { api, formatAPIError } from "../api";

type Service = {id: string; name: string; auth_config?: {auth_type?: string}};
type Tool = {name: string; require_approval?: boolean; annotations?: {readOnlyHint?: boolean; destructiveHint?: boolean}};
type Policy = {tool_name: string; risk: string; enabled: boolean; require_approval: boolean};
const services = ref<Service[]>([]), tools = ref<Tool[]>([]), policies = ref<Policy[]>([]);
const name = ref(""), url = ref(""), transport = ref("http-streamable"), authType = ref("");
const serviceID = ref(""), secret = ref(""), feedback = ref(""), error = ref(""), busy = ref(false);
const lifetime = new AbortController();
const selectedService = computed(() => services.value.find(service => service.id === serviceID.value));
const path = () => "/api/v1/mcp-services/" + encodeURIComponent(serviceID.value);
const policyFor = (tool: string) => policies.value.find(item => item.tool_name === tool);

function send<T>(url: string, method: string, body: unknown) {
  return api<T>(url, { method, body: JSON.stringify(body), signal: lifetime.signal });
}
async function run(work: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  error.value = feedback.value = "";
  try {
    await work();
  } catch (e) {
    if (!lifetime.signal.aborted) error.value = formatAPIError(e);
  } finally {
    busy.value = false;
  }
}
async function loadServices() {
  const { data } = await api<{data: Service[] | null}>("/api/v1/mcp-services", { signal: lifetime.signal });
  services.value = data || [];
}
async function loadPolicies() {
  const { data } = await api<{data: Policy[] | null}>(path() + "/tool-approvals", { signal: lifetime.signal });
  policies.value = data || [];
}
function addService() {
  return run(async () => {
    const { data } = await send<{data: Service}>("/api/v1/mcp-services", "POST", {
      name: name.value, url: url.value, transport_type: transport.value, enabled: true,
      ...(authType.value ? { auth_config: { auth_type: authType.value } } : {}),
    });
    await loadServices();
    serviceID.value = data.id;
    name.value = url.value = "";
    feedback.value = "服务已添加。";
  });
}
function saveCredential() {
  return run(async () => {
    const field = selectedService.value?.auth_config?.auth_type === "bearer" ? "token" : "api_key";
    const value = secret.value;
    secret.value = "";
    await send(path() + "/credentials", "PUT", { [field]: value });
    feedback.value = "服务凭证已保存。";
  });
}
function testService() {
  return run(async () => {
    tools.value = [];
    policies.value = [];
    const probe = await send<{data: {success: boolean}}>(path() + "/test", "POST", {});
    if (!probe.data?.success) throw new Error("连接测试失败，请检查服务地址、凭证或服务状态。");
    const { data } = await api<{data: Tool[] | null}>(path() + "/tools", { signal: lifetime.signal });
    tools.value = data || [];
    await loadPolicies();
    feedback.value = tools.value.length ? "连接成功，工具目录已更新。" : "连接成功，服务没有返回工具。";
  });
}
function setPolicy(tool: Tool, enabled: boolean) {
  return run(async () => {
    await send(path() + "/tool-approvals/" + encodeURIComponent(tool.name), "PUT", enabled ? { enabled, risk: "read" } : { enabled });
    await loadPolicies();
    feedback.value = "工具策略已保存。";
  });
}
watch(serviceID, () => { tools.value = []; policies.value = []; secret.value = ""; error.value = ""; });
onMounted(() => run(loadServices));
onBeforeUnmount(() => lifetime.abort());
</script>

<style scoped>
.mcp-settings, form, label { display: grid; gap: 8px; }
form { margin: 10px 0; }
input, select { max-width: 100%; padding: 6px; }
button { justify-self: start; }
li + li { margin-top: 8px; }
</style>

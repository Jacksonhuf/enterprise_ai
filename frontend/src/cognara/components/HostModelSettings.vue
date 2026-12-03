<template>
  <details class="host-model-settings">
    <summary>添加 WeKnora 模型</summary>
    <form @submit.prevent="createModel">
      <label>模型标识 <input v-model.trim="name" required /></label>
      <label>显示名称 <input v-model.trim="displayName" /></label>
      <label>OpenAI 兼容接口地址 <input v-model.trim="baseURL" type="url" required placeholder="https://provider.example/v1" /></label>
      <t-button type="submit" theme="primary" :loading="busy" :disabled="busy">添加模型</t-button>
    </form>
    <form v-if="models.length" @submit.prevent="saveCredential">
      <label>模型
        <select v-model="selected" required>
          <option value="" disabled>请选择模型</option>
          <option v-for="model in models" :key="model.id" :value="model.id">{{ model.name }}</option>
        </select>
      </label>
      <label>API 密钥 <input v-model.trim="apiKey" type="password" autocomplete="off" required /></label>
      <t-button type="submit" :loading="busy" :disabled="busy">保存凭证</t-button>
    </form>
    <p v-if="feedback" :role="failed ? 'alert' : 'status'">{{ feedback }}</p>
  </details>
</template>

<script setup lang="ts">
import { Button as TButton } from "tdesign-vue-next/es/button";
import { ref } from "vue";
import { post, put, formatAPIError } from "../api";

defineProps<{ models: {id: string; name: string}[] }>();
const emit = defineEmits<{ changed: [] }>();
const name = ref(""), displayName = ref(""), baseURL = ref("");
const selected = ref(""), apiKey = ref(""), busy = ref(false);
const feedback = ref(""), failed = ref(false);
async function createModel() {
  if (busy.value) return;
  busy.value = true;
  feedback.value = "";
  try {
    const response = await post<{data: {id: string}}>("/api/v1/models", {
      name: name.value, display_name: displayName.value, type: "KnowledgeQA", source: "remote",
      parameters: { base_url: baseURL.value, provider: "generic" },
    });
    selected.value = response.data.id;
    name.value = "";
    displayName.value = "";
    baseURL.value = "";
    failed.value = false;
    feedback.value = "模型已添加，可保存凭证并测试连接。";
    emit("changed");
  } catch (e) {
    failed.value = true;
    feedback.value = formatAPIError(e);
  } finally {
    busy.value = false;
  }
}
async function saveCredential() {
  if (busy.value || !selected.value || !apiKey.value) return;
  busy.value = true;
  feedback.value = "";
  try {
    await put("/api/v1/models/" + encodeURIComponent(selected.value) + "/credentials", { api_key: apiKey.value });
    failed.value = false;
    feedback.value = "凭证已保存，可测试连接。";
    emit("changed");
  } catch (e) {
    failed.value = true;
    feedback.value = formatAPIError(e);
  } finally {
    apiKey.value = "";
    busy.value = false;
  }
}
</script>

<style scoped>
.host-model-settings { margin: 12px 0; }
form { display: flex; align-items: end; flex-wrap: wrap; gap: 12px; margin: 12px 0; }
label { display: grid; gap: 4px; max-width: 100%; }
input, select { padding: 7px; border: 1px solid #aab5c4; border-radius: 6px; max-width: 100%; }
</style>

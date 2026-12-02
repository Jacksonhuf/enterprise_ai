<template>
  <section class="model-search" aria-labelledby="ontology-search-title" :aria-busy="loading">
    <h2 id="ontology-search-title">搜索可访问的模型</h2>
    <form @submit.prevent="search">
      <label>模型名称、业务域或标识
        <input v-model.trim="query" maxlength="160" />
      </label>
      <button type="submit" :disabled="loading">搜索模型</button>
    </form>
    <p v-if="loading" role="status">正在搜索模型…</p>
    <p v-if="error" role="alert">
      {{ error }}
      <button type="button" :disabled="loading" @click="search">重试搜索</button>
    </p>
    <template v-if="result">
      <p role="status">{{ result.items.length ? "已加载 " + result.items.length + " 个模型。" : "没有匹配的可访问模型。" }}</p>
      <ul>
        <li v-for="item in result.items" :key="item.domain">
          <button type="button" @click="emit('open', item)">{{ item.name }}</button>
          <span> {{ item.domain }} / {{ item.model }}</span>
        </li>
      </ul>
      <button v-if="result.next_after" type="button" :disabled="loading" @click="more">加载更多模型</button>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { api, APIError, prefix } from "../api";

type Model = { name: string; domain: string; model: string };
type Result = { items: Model[]; next_after: string | null };
const emit = defineEmits<{ open: [model: Model] }>();
const query = ref("");
const submittedQuery = ref("");
const result = ref<Result | null>(null);
const error = ref("");
const loading = ref(false);
const request = new AbortController();

function search() {
  if (loading.value) return;
  result.value = null;
  submittedQuery.value = query.value;
  void load("");
}
function more() {
  if (result.value?.next_after) void load(result.value.next_after);
}
async function load(after: string) {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const page = await api<Result>(prefix + "/authoring/model-discovery", {
      method: "POST", body: JSON.stringify({ query: submittedQuery.value, after }), signal: request.signal,
    });
    result.value = { next_after: page.next_after, items: [...(after ? result.value?.items ?? [] : []), ...page.items] };
  } catch (cause) {
    if (request.signal.aborted) return;
    if (cause instanceof APIError && [401, 403, 503].includes(cause.status)) {
      result.value = null;
      error.value = "当前无法搜索模型。已知模型标识时，可直接查询版本。";
    } else {
      error.value = "模型查询失败，请重试。";
    }
  } finally {
    loading.value = false;
  }
}
onBeforeUnmount(() => request.abort());
</script>

<style scoped>
.model-search { max-width: 540px; margin-bottom: 12px; padding: 16px; border-radius: 10px; background: white; }
form, label { display: grid; gap: 8px; }
input, button { max-width: 100%; min-width: 0; padding: 7px; border: 1px solid #bac6d6; border-radius: 6px; background: white; color: inherit; }
li { margin: 6px 0; overflow-wrap: anywhere; }
</style>

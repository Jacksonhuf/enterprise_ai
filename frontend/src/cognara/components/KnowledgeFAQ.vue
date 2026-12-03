<template>
  <div class="faq-grid">
    <section class="panel" aria-labelledby="faq-entries">
      <h2 id="faq-entries">标准问答</h2>
      <form v-if="canEdit" @submit.prevent="addEntry">
        <label>标准问题 <input v-model.trim="question" maxlength="1000" required /></label>
        <label>标准答案 <textarea v-model.trim="answer" rows="4" maxlength="8000" required /></label>
        <button type="submit" :disabled="loading || writing">添加问答</button>
      </form>
      <p v-if="writeError" role="alert">{{ writeError }}</p>
      <button type="button" :disabled="loading" @click="loadEntries()">刷新问答</button>
      <p v-if="listError" role="alert">{{ listError }}</p>
      <p v-else-if="loading" role="status">正在读取问答…</p>
      <p v-else-if="!entries.length">暂无标准问答。</p>
      <ul v-else>
        <li v-for="entry in entries" :key="entry.id">
          <strong>{{ entry.standard_question }}</strong>
          <span> · {{ entry.is_enabled ? "已启用" : "已停用" }}</span>
          <p v-for="(text, index) in entry.answers" :key="index">{{ text }}</p>
          <button v-if="canEdit" type="button" :disabled="loading || writing"
            @click="toggleEntry(entry)">{{ entry.is_enabled ? "停用" : "启用" }}</button>
        </li>
      </ul>
      <div v-if="total > pageSize" role="group" aria-label="问答分页">
        <button type="button" :disabled="loading || page === 1" @click="loadEntries(page - 1)">上一页</button>
        <span> 第 {{ page }} 页 </span>
        <button type="button" :disabled="loading || page * pageSize >= total" @click="loadEntries(page + 1)">下一页</button>
      </div>
    </section>
    <section class="panel" aria-labelledby="faq-search">
      <h2 id="faq-search">检索标准答案</h2>
      <form @submit.prevent="search">
        <label>检索问题 <input v-model.trim="query" maxlength="1000" required /></label>
        <button type="submit" :disabled="searching">检索问答</button>
      </form>
      <p v-if="searchError" role="alert">{{ searchError }}</p>
      <p v-else-if="searching" role="status">正在检索…</p>
      <p v-else-if="matches?.length === 0" role="status">未找到已启用的标准答案。</p>
      <ul v-else-if="matches?.length">
        <li v-for="entry in matches" :key="entry.chunk_id || entry.id">
          <strong>{{ entry.standard_question }}</strong>
          <p v-for="(text, index) in entry.answers" :key="index">{{ text }}</p>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { api, formatAPIError, isFailClosedStatus } from "../api";

type Entry = {id: number; chunk_id: string; standard_question: string; answers: string[]; is_enabled: boolean};
const props = defineProps<{ libraryId: string; canEdit: boolean }>();
const emit = defineEmits<{ inaccessible: [error: unknown] }>();
const entries = ref<Entry[]>([]), matches = ref<Entry[] | null>(null);
const question = ref(""), answer = ref(""), query = ref("");
const listError = ref(""), writeError = ref(""), searchError = ref("");
const loading = ref(false), writing = ref(false), searching = ref(false);
const page = ref(1), total = ref(0), pageSize = 20;
const lifetime = new AbortController();
let searchRequest = new AbortController();
const path = "/api/v1/knowledge-bases/" + encodeURIComponent(props.libraryId) + "/faq";

function write(url: string, method: string, body: unknown) {
  return api(url, { method, body: JSON.stringify(body), signal: lifetime.signal });
}

async function loadEntries(next = page.value) {
  if (loading.value) return;
  loading.value = true;
  listError.value = "";
  try {
    const { data } = await api<{data: {data: Entry[] | null; total: number}}>(
      path + "/entries?page=" + next + "&page_size=" + pageSize + (props.canEdit ? "" : "&is_enabled=true"),
      { signal: lifetime.signal },
    );
    if (lifetime.signal.aborted) return;
    entries.value = (data.data || []).filter(entry => props.canEdit || entry.is_enabled);
    total.value = data.total;
    page.value = next;
  } catch (e) {
    if (lifetime.signal.aborted) return;
    listError.value = formatAPIError(e);
    if (isFailClosedStatus(e)) emit("inaccessible", e);
  } finally {
    loading.value = false;
  }
}

async function update(action: () => Promise<unknown>) {
  if (!props.canEdit || loading.value || writing.value) return;
  writing.value = true;
  writeError.value = "";
  try {
    await action();
    searchRequest.abort();
    searching.value = false;
    matches.value = null;
    searchError.value = "";
    await loadEntries();
  } catch (e) {
    if (!lifetime.signal.aborted) writeError.value = formatAPIError(e);
  } finally {
    writing.value = false;
  }
}

function addEntry() {
  if (!question.value || !answer.value) return;
  return update(async () => {
    await write(path + "/entry", "POST", {
      standard_question: question.value, answers: [answer.value],
      similar_questions: [], negative_questions: [], is_enabled: true,
    });
    question.value = answer.value = "";
  });
}

function toggleEntry(entry: Entry) {
  if (!Number.isSafeInteger(entry.id) || entry.id <= 0) return;
  return update(() => write(path + "/entries/fields", "PUT", {
    by_id: { [entry.id]: { is_enabled: !entry.is_enabled } },
  }));
}

async function search() {
  if (searching.value || !query.value) return;
  searchRequest.abort();
  searchRequest = new AbortController();
  const { signal } = searchRequest;
  searching.value = true;
  searchError.value = "";
  matches.value = null;
  try {
    const { data } = await api<{data: Entry[] | null}>(path + "/search", {
      method: "POST", body: JSON.stringify({ query_text: query.value, match_count: 10 }), signal,
    });
    if (!signal.aborted) matches.value = (data || []).filter(entry => entry.is_enabled);
  } catch (e) {
    if (signal.aborted) return;
    searchError.value = formatAPIError(e);
    if (isFailClosedStatus(e)) emit("inaccessible", e);
  } finally {
    if (!signal.aborted) searching.value = false;
  }
}

onMounted(() => loadEntries());
onBeforeUnmount(() => { lifetime.abort(); searchRequest.abort(); });
</script>

<style scoped>
.faq-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); gap: 16px; margin-top: 16px; }
form, label { display: grid; gap: 6px; }
form { margin: 10px 0; }
input, textarea { padding: 8px; max-width: 100%; }
button { justify-self: start; }
li + li { margin-top: 12px; }
li p { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>

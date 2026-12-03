<template>
  <section>
    <header class="page-header">
      <h1>知识库</h1>
      <button type="button" :disabled="listing" @click="loadLibraries">重新加载</button>
    </header>
    <p v-if="listing" role="status">正在读取知识库…</p>
    <p v-if="catalogError" role="alert">{{ catalogError }}</p>
    <details v-if="auth.canBuild" class="panel">
      <summary>新建知识库</summary>
      <form class="knowledge-form" @submit.prevent="createLibrary">
        <label for="knowledge-name">知识库名称</label>
        <input id="knowledge-name" v-model.trim="name" maxlength="100" required />
        <label for="knowledge-type">知识库类型</label>
        <select id="knowledge-type" v-model="libraryType">
          <option value="document">文档知识库</option>
          <option value="faq">FAQ 知识库</option>
        </select>
        <label for="knowledge-embedding">向量模型</label>
        <select id="knowledge-embedding" v-model="embeddingID" required>
          <option value="" disabled>请选择 WeKnora 向量模型</option>
          <option v-for="model in embeddingModels" :key="model.id" :value="model.id">
            {{ model.display_name || model.name }}
          </option>
        </select>
        <p v-if="modelsError" role="alert">{{ modelsError }}</p>
        <p v-else-if="!embeddingModels.length">当前工作区没有可选向量模型，请先在 WeKnora 配置。</p>
        <button type="submit" :disabled="creating || !embeddingID">创建知识库</button>
        <p v-if="createError" role="alert">{{ createError }}</p>
      </form>
    </details>
    <p v-if="!listing && !catalogError && !libraries.length" role="status">当前工作区没有知识库。</p>
    <template v-if="libraries.length">
      <label for="knowledge-library">当前知识库</label>
      <select id="knowledge-library" v-model="libraryID">
        <option v-for="library in libraries" :key="library.id" :value="library.id">{{ library.name }}{{ library.type === "faq" ? " · FAQ" : "" }}</option>
      </select>
      <KnowledgeFAQ v-if="selectedLibrary?.type === 'faq'" :key="libraryID" :library-id="libraryID"
        :can-edit="Boolean(canEdit)" @inaccessible="removeInaccessibleLibrary" />
      <div v-else-if="selectedLibrary" class="knowledge-grid">
        <section class="panel" aria-labelledby="knowledge-files-heading">
          <h2 id="knowledge-files-heading">文档</h2>
          <form v-if="canEdit" class="knowledge-form" @submit.prevent="upload">
            <label for="knowledge-file">添加文档</label>
            <input id="knowledge-file" :key="libraryID" type="file" required @change="selectFile" />
            <button type="submit" :disabled="uploading || !file">上传文档</button>
            <p v-if="uploadStatus" role="status">{{ uploadStatus }}</p>
          </form>
          <button type="button" :disabled="reading" @click="loadDocuments()">刷新文档状态</button>
          <p v-if="documentsError" role="alert">{{ documentsError }}</p>
          <p v-else-if="reading" role="status">正在读取文档…</p>
          <p v-else-if="!documents.length" role="status">暂无文档。</p>
          <ul v-else>
            <li v-for="document in documents" :key="document.id">
              {{ document.title || document.file_name || "未命名文档" }} · {{ parseLabel(document.parse_status) }}
            </li>
          </ul>
          <div v-if="total > pageSize" role="group" aria-label="文档分页">
            <button type="button" :disabled="reading || page === 1" @click="loadDocuments(page - 1)">上一页</button>
            <span> 第 {{ page }} 页 </span>
            <button type="button" :disabled="reading || page * pageSize >= total" @click="loadDocuments(page + 1)">下一页</button>
          </div>
        </section>
        <section class="panel" aria-labelledby="knowledge-search-heading">
          <h2 id="knowledge-search-heading">检索文档</h2>
          <form class="knowledge-form" @submit.prevent="search">
            <label for="knowledge-query">检索内容</label>
            <input id="knowledge-query" v-model.trim="query" maxlength="1000" required />
            <button type="submit" :disabled="searching || !query">检索</button>
          </form>
          <p v-if="searchError" role="alert">{{ searchError }}</p>
          <p v-else-if="searching" role="status">正在检索…</p>
          <p v-else-if="results && !results.length" role="status">没有找到匹配的文档片段。</p>
          <ul v-else-if="results?.length">
            <li v-for="result in results" :key="result.id">
              <strong>{{ result.knowledge_title || "文档片段" }}</strong>
              <p class="knowledge-snippet">{{ result.content }}</p>
            </li>
          </ul>
        </section>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import KnowledgeFAQ from "../components/KnowledgeFAQ.vue";
import { api, formatAPIError, isFailClosedStatus } from "../api";
import { useCognaraAuth } from "../stores/auth";

type Library = { id: string; name: string; type: string; is_temporary?: boolean; tenant_id: number; creator_id?: string };
type Document = { id: string; title?: string; file_name?: string; parse_status: string };
type Hit = { id: string; knowledge_title?: string; content: string };
type Model = { id: string; name: string; display_name?: string; type: string; status: string };
const auth = useCognaraAuth();
const collection = "/api/v1/knowledge-bases";
const libraries = ref<Library[]>([]), embeddingModels = ref<Model[]>([]);
const libraryID = ref(""), name = ref(""), embeddingID = ref("");
const libraryType = ref<"document" | "faq">("document");
const catalogError = ref(""), modelsError = ref(""), createError = ref("");
const listing = ref(false), creating = ref(false);
const documents = ref<Document[]>([]), file = ref<File | null>(null);
const documentsError = ref(""), uploadStatus = ref("");
const reading = ref(false), uploading = ref(false);
const page = ref(1), total = ref(0);
const pageSize = 20;
const query = ref(""), results = ref<Hit[] | null>(null), searchError = ref(""), searching = ref(false);
const lifetime = new AbortController();
let selection = new AbortController();
const selectedLibrary = computed(() => libraries.value.find(item => item.id === libraryID.value));
const canEdit = computed(() => {
  const library = selectedLibrary.value;
  return library && String(library.tenant_id) === auth.user?.tenant_id &&
    (auth.isAdmin || (auth.canBuild && library.creator_id === auth.user?.actor_user_id));
});
const libraryPath = () => collection + "/" + encodeURIComponent(libraryID.value);

function post<T>(path: string, body: unknown, signal: AbortSignal) {
  return api<T>(path, { method: "POST", body: JSON.stringify(body), signal });
}

async function loadLibraries() {
  catalogError.value = "";
  listing.value = true;
  try {
    const { data } = await api<{ data: Library[] }>(collection, { signal: lifetime.signal });
    libraries.value = data.filter(item => (item.type === "document" || item.type === "faq") && !item.is_temporary);
    if (!libraries.value.some(item => item.id === libraryID.value)) libraryID.value = libraries.value[0]?.id || "";
  } catch (error) {
    if (lifetime.signal.aborted) return;
    catalogError.value = formatAPIError(error);
    if (isFailClosedStatus(error)) {
      libraryID.value = "";
      libraries.value = [];
    }
  } finally {
    listing.value = false;
  }
}

async function createLibrary() {
  if (creating.value || !name.value || !embeddingID.value) return;
  creating.value = true;
  createError.value = "";
  try {
    const { data } = await post<{ data: Library }>(collection, {
      name: name.value, type: libraryType.value, embedding_model_id: embeddingID.value,
      ...(libraryType.value === "faq" ? {
        faq_config: { index_mode: "question_answer", question_index_mode: "combined" },
        indexing_strategy: { vector_enabled: true, keyword_enabled: false, wiki_enabled: false, graph_enabled: false },
      } : {}),
    }, lifetime.signal);
    libraries.value = [...libraries.value, data];
    libraryID.value = data.id;
    name.value = "";
  } catch (error) {
    if (!lifetime.signal.aborted) createError.value = formatAPIError(error);
  } finally {
    creating.value = false;
  }
}

function removeInaccessibleLibrary(error: unknown) {
  if (!isFailClosedStatus(error)) return;
  catalogError.value = formatAPIError(error);
  libraries.value = libraries.value.filter(item => item.id !== libraryID.value);
  libraryID.value = "";
}

async function loadDocuments(nextPage = page.value) {
  if (selectedLibrary.value?.type !== "document" || reading.value) return;
  const { signal } = selection;
  reading.value = true;
  documentsError.value = "";
  try {
    const response = await api<{ data: Document[] | null; total: number }>(
      libraryPath() + "/knowledge?page=" + nextPage + "&page_size=" + pageSize, { signal },
    );
    if (signal.aborted) return;
    documents.value = response.data || [];
    total.value = response.total;
    page.value = nextPage;
  } catch (error) {
    if (signal.aborted) return;
    documentsError.value = formatAPIError(error);
    removeInaccessibleLibrary(error);
  } finally {
    if (!signal.aborted) reading.value = false;
  }
}

function selectFile(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0] || null;
}

async function upload(event: Event) {
  const selectedFile = file.value;
  if (uploading.value || !selectedFile || !canEdit.value) return;
  const form = event.currentTarget as HTMLFormElement;
  const { signal } = selection;
  const data = new FormData();
  data.append("file", selectedFile);
  uploading.value = true;
  uploadStatus.value = "";
  try {
    await api(libraryPath() + "/knowledge/file", { method: "POST", body: data, signal });
    if (signal.aborted) return;
    form.reset();
    file.value = null;
    uploadStatus.value = "文档已提交，解析状态请在文档列表查看。";
    await loadDocuments(1);
  } catch (error) {
    if (!signal.aborted) {
      uploadStatus.value = formatAPIError(error);
    }
  } finally {
    if (!signal.aborted) uploading.value = false;
  }
}

async function search() {
  if (searching.value || !query.value) return;
  const { signal } = selection;
  searching.value = true;
  searchError.value = "";
  results.value = null;
  try {
    const response = await post<{ data: Hit[] | null }>(
      libraryPath() + "/hybrid-search", { query_text: query.value, match_count: 10 }, signal,
    );
    if (!signal.aborted) results.value = response.data || [];
  } catch (error) {
    if (!signal.aborted) {
      searchError.value = formatAPIError(error);
      removeInaccessibleLibrary(error);
    }
  } finally {
    if (!signal.aborted) searching.value = false;
  }
}

function parseLabel(status: string) {
  return ({ pending: "排队中", processing: "解析中", finalizing: "索引处理中", completed: "可检索",
    failed: "解析失败", cancelled: "已取消", deleting: "删除中" } as Record<string, string>)[status] || "状态未知";
}

watch(libraryID, () => {
  selection.abort();
  selection = new AbortController();
  documents.value = [];
  results.value = null;
  file.value = null;
  query.value = "";
  documentsError.value = searchError.value = uploadStatus.value = "";
  reading.value = uploading.value = searching.value = false;
  total.value = 0;
  page.value = 1;
  void loadDocuments();
});

onMounted(() => {
  void loadLibraries();
  if (auth.canBuild) {
    void api<{ data: Model[] }>("/api/v1/models", { signal: lifetime.signal }).then(({ data }) => {
      embeddingModels.value = data.filter(model => model.type === "Embedding" && model.status === "active");
    }).catch(error => {
      if (!lifetime.signal.aborted) modelsError.value = formatAPIError(error);
    });
  }
});
onBeforeUnmount(() => {
  lifetime.abort();
  selection.abort();
});
</script>

<style scoped>
.knowledge-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); gap: 16px; margin-top: 16px; }
.knowledge-form { display: grid; gap: 8px; margin: 12px 0; }
.knowledge-form button { justify-self: start; }
input, select { max-width: 100%; padding: 8px; }
.knowledge-snippet { white-space: pre-wrap; overflow-wrap: anywhere; }
details { margin-bottom: 16px; }
</style>

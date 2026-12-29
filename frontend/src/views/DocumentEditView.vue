<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { api, formatError } from "../api";
import { authoring, saveDraft } from "../authoring";
import PageHeader from "../components/PageHeader.vue";
import { returnTarget } from "../listState";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const libraryId = computed(() => String(route.params.id || ""));
const docId = computed(() => String(route.params.docId || ""));
const creating = computed(() => route.path.endsWith("/new"));
const editing = computed(() => creating.value || route.query.edit === "1");
const libraryName = ref("文档库");
const domain = ref("");
const name = ref("");
const docType = ref("制度");
const source = ref("");
const storage = ref("");
const summary = ref("");
const fileName = ref("");
const dirty = ref(false);
const error = ref("");
const saved = ref("");
const title = computed(() => (creating.value ? "登记文档" : editing.value ? "编辑文档" : name.value || "文档"));
const fromDetail = computed(() => typeof route.query.from === "string" && Boolean(docId.value) && route.query.from.includes("/docs/" + docId.value) && !String(route.query.from).includes("edit=1"));
const backLabel = computed(() => (creating.value || !fromDetail.value ? "返回列表" : "返回详情"));

onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));

onMounted(async () => {
  try {
    const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(libraryId.value) + "/context?level=STANDARD");
    libraryName.value = String(detail.name || "文档库");
    domain.value = String(detail.domain || detail.professional_domain || "");
    if (!docId.value) return;
    const docs = Array.isArray(detail.documents) ? (detail.documents as Record<string, unknown>[]) : [];
    const current = docs.find((item) => String(item.id || item.document_id) === docId.value);
    if (current) {
      name.value = String(current.name || "");
      docType.value = String(current.type || docType.value);
      source.value = String(current.source || "");
      storage.value = String(current.storage || "");
      summary.value = String(current.summary || "");
    } else {
      error.value = "服务端未返回该文档。";
    }
  } catch (cause) {
    error.value = formatError(cause);
  }
});

async function save() {
  error.value = "";
  if (!name.value.trim() || !domain.value) {
    error.value = "请填写文档名称并确认业务域。";
    return;
  }
  const body = { library_id: libraryId.value, name: name.value, domain: domain.value, type: docType.value, source: source.value, storage: storage.value, summary: summary.value };
  try {
    await saveDraft("/documents/save", body, () => authoring("/documents", body));
    dirty.value = false;
    saved.value = "已提交登记。最终状态以服务端回读为准。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}

function back() {
  router.push(returnTarget(route.query.from, "/data/sources/" + libraryId.value + "/docs"));
}
</script>

<template>
  <div class="form-page">
    <PageHeader :back-label="backLabel" :title="title" :owner="session.user?.name || ''" @back="back">
      <button v-if="!editing && session.build" class="create edit-action" type="button" @click="router.replace({ query: { ...route.query, edit: '1', from: route.fullPath } })">编辑</button>
    </PageHeader>
    <div class="form-body">
      <section class="sheet">
        <h2>基本信息</h2>
        <div class="pair">
          <label class="field">文档名称 <em>*</em><input v-model="name" :disabled="!editing" placeholder="请输入文档名称" @input="dirty = true" /></label>
          <label class="field">业务域 <em>*</em>
            <select :value="domain" disabled><option :value="domain">{{ domain || "—" }}</option></select>
          </label>
        </div>
      </section>
      <section class="sheet">
        <h2>登记文档</h2>
        <div class="pair">
          <div class="field"><span>所属文档库</span><p>{{ libraryName }}</p></div>
          <label class="field">类型
            <select v-model="docType" :disabled="!editing" @change="dirty = true">
              <option>制度</option>
              <option>流程规范</option>
              <option>业务说明</option>
              <option>报告</option>
              <option>其他</option>
            </select>
          </label>
        </div>
        <label class="field">来源或归属<input v-model="source" :disabled="!editing" @input="dirty = true" /></label>
        <label class="field">存储位置或文件名<input v-model="storage" :disabled="!editing" @input="dirty = true" /></label>
        <label v-if="editing" class="field">选择文件
          <span class="file-pick">
            <input class="file-native" type="file" @change="fileName = (($event.target as HTMLInputElement).files?.[0]?.name || ''); storage = storage || fileName; dirty = true" />
            <span class="file-btn">选择文件</span>
            <small>{{ fileName || "未选择文件" }}</small>
          </span>
        </label>
        <label class="field">摘要<textarea v-model="summary" :disabled="!editing" @input="dirty = true" /></label>
      </section>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="saved" class="notice">{{ saved }}</p>
    </div>
    <footer v-if="editing" class="form-foot">
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="back">取消</button>
      <button class="create" type="button" @click="save">保存</button>
    </footer>
  </div>
</template>

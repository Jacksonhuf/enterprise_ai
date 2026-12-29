<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { returnTarget } from "../listState";
import { formatError } from "../api";
import { authoring, encodeFile, saveDraft } from "../authoring";
import PageHeader from "../components/PageHeader.vue";
import ontologyIcon from "../assets/icon-ontology.svg";
import { loadAllCatalog } from "../catalog";
import { domainChoices } from "../forms";
import { checkTtlBatch, checkTtlBytes, type TtlFileCheck } from "../ttl";

function groupRows(item: TtlFileCheck) {
  const groups = item.groups || { objects: [], dataProps: [], relations: [], constraints: [] };
  return [
    { title: "业务对象", items: groups.objects },
    { title: "数据属性", items: groups.dataProps },
    { title: "对象关系", items: groups.relations },
    { title: "约束", items: groups.constraints },
  ];
}

const route = useRoute();
const router = useRouter();

function goBack() {
  router.push(returnTarget(route.query.from, "/assets/ontology"));
}
const domain = ref("");
const name = ref("");
const domains = ref<string[]>([]);
const files = ref<File[]>([]);
const checks = ref<TtlFileCheck[]>([]);
const dirty = ref(false);
const error = ref("");
const catalogError = ref("");
const receipt = ref("");
const tab = ref<"result" | "issues">("result");
const publishOpen = ref(false);
const note = ref("");
const checked = ref(false);
const locate = ref<TtlFileCheck | null>(null);
const replaceIndex = ref(-1);
const replaceInput = ref<HTMLInputElement | null>(null);
const stamps = ref<Record<string, string>>({});
const passed = computed(() => checks.value.length > 0 && checks.value.every((item) => item.ok));
const canPublish = computed(() => passed.value && Boolean(name.value.trim() && domain.value && checked.value));
const triples = computed(() => checks.value.reduce((sum, item) => sum + item.triples, 0));

onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));

onMounted(async () => {
  try {
    const page = await loadAllCatalog("");
    domains.value = domainChoices(page.items);
  } catch (cause) {
    catalogError.value = formatError(cause);
  }
});

function stampOf(file: File) {
  return file.name + ":" + file.size + ":" + file.lastModified;
}

async function readFiles(list: File[]) {
  error.value = "";
  locate.value = null;
  const batch = checkTtlBatch(list);
  if (batch) {
    error.value = batch;
    return;
  }
  const next: TtlFileCheck[] = [];
  const nextStamps: Record<string, string> = {};
  for (const file of list) {
    const stamp = stampOf(file);
    nextStamps[file.name] = stamp;
    const previous = checks.value.find((item) => item.name === file.name);
    if (previous && stamps.value[file.name] === stamp) {
      next.push(previous);
      continue;
    }
    const bytes = new Uint8Array(await file.arrayBuffer());
    next.push(checkTtlBytes(file.name, bytes));
  }
  files.value = list;
  checks.value = next;
  stamps.value = nextStamps;
  tab.value = next.every((item) => item.ok) ? "result" : "issues";
  checked.value = false;
  dirty.value = true;
}

function removeFile(name: string) {
  readFiles(files.value.filter((file) => file.name !== name));
}

function askReplace(index: number) {
  replaceIndex.value = index;
  replaceInput.value?.click();
}

function onReplace(event: Event) {
  const input = event.target as HTMLInputElement;
  const next = input.files?.[0];
  input.value = "";
  if (!next || replaceIndex.value < 0) return;
  const list = files.value.slice();
  list.splice(replaceIndex.value, 1, next);
  replaceIndex.value = -1;
  readFiles(list);
}

function onPick(event: Event) {
  readFiles(Array.from((event.target as HTMLInputElement).files || []));
}

function onDrop(event: DragEvent) {
  event.preventDefault();
  readFiles(Array.from(event.dataTransfer?.files || []));
}

async function publish() {
  error.value = "";
  receipt.value = "";
  if (!canPublish.value) {
    error.value = "请补齐名称、业务域、语法校验和核对确认后再发布。";
    return;
  }
  try {
    const members = await Promise.all(files.value.map(async (file) => ({ name: file.name, content_base64: await encodeFile(file) })));
    const body = { domain: domain.value, name: name.value, members, note: note.value };
    const result = await saveDraft("/model-imports/publish", body, () => authoring<{ digest?: string; version?: string }>("/model-imports/publish", body));
    dirty.value = false;
    receipt.value = result.version ? "服务端已返回发布结果，版本 " + result.version : result.digest ? "服务端已返回发布结果，包摘要 " + result.digest : "服务端已接收发布请求。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}

async function save() {
  error.value = "";
  receipt.value = "";
  if (!domain.value || !name.value.trim() || !files.value.length) {
    error.value = "请选择业务域、填写资产名称，并选择 TTL 文件。";
    return;
  }
  try {
    const members = await Promise.all(files.value.map(async (file) => ({ name: file.name, content_base64: await encodeFile(file) })));
    const body = { domain: domain.value, name: name.value, members };
    const result = await saveDraft("/model-imports", body, () => authoring<{ digest?: string }>("/model-imports", body));
    dirty.value = false;
    receipt.value = result.digest ? "服务端已返回导入结果，包摘要 " + result.digest : "服务端已接收导入请求。";
  } catch (cause) {
    error.value = formatError(cause);
  }
}
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回列表" title="新建本体模型" @back="goBack">
      <template #icon><img class="title-icon" :src="ontologyIcon" alt="" /></template>
    </PageHeader>
    <div class="form-body">
      <section class="sheet triple">
        <label class="field">资产名称 <em>*</em><input v-model="name" placeholder="请输入资产名称" @input="dirty = true" /></label>
        <label class="field">业务域 <em>*</em>
          <select v-model="domain" @change="dirty = true"><option value="">请选择业务域</option><option v-for="item in domains" :key="item" :value="item">{{ item }}</option></select>
        </label>
        <div class="field ver-box"><span>预计发布版本</span><p>v1.0.0　<small>自动生成</small></p></div>
      </section>
      <section class="sheet">
        <h2>TTL 模型包</h2>
        <label class="drop" @dragover.prevent @drop="onDrop">
          <strong>拖放 TTL 文件到此处，或选择文件</strong>
          <span>支持多个 .ttl 文件，最多 16 个，每个 512 KiB，合计 2 MiB。导入后自动解析并检查语法</span>
          <input type="file" accept=".ttl" multiple @change="onPick" />
        </label>
        <div v-if="files.length" class="ttl-result">
          <ul class="file-list">
            <li v-for="(item, index) in checks" :key="item.name">
              <button class="text-link" type="button" @click="locate = item">{{ item.name }}</button>
              　{{ item.ok ? "语法通过" : item.issue }}
              <button class="text-link file-action" type="button" @click="askReplace(index)">替换</button>
              <button class="text-link file-action" type="button" @click="removeFile(item.name)">移除</button>
            </li>
          </ul>
          <input ref="replaceInput" type="file" accept=".ttl" hidden @change="onReplace" />
          <div class="tabs">
            <button type="button" :class="{ active: tab === 'result' }" @click="tab = 'result'">解析结果</button>
            <button type="button" :class="{ active: tab === 'issues' }" @click="tab = 'issues'">问题清单</button>
          </div>
          <div v-if="tab === 'result'">
            <p>已检查 {{ checks.length }} 个文件，语法通过后合计 {{ triples }} 条三元组。解析结果仅供核对。</p>
            <details v-for="item in checks.filter((entry) => entry.ok)" :key="item.name" class="ttl-groups" open>
              <summary>{{ item.name }}　·　{{ item.triples }} 条三元组</summary>
              <section v-for="group in groupRows(item)" :key="group.title">
                <h3>{{ group.title }}　{{ group.items.length }}</h3>
                <p v-for="entry in group.items" :key="entry">{{ entry }}</p>
                <p v-if="!group.items.length" class="empty-inline">未识别到该类声明。</p>
              </section>
            </details>
          </div>
          <ul v-if="tab === 'issues'">
            <li v-for="item in checks.filter((entry) => !entry.ok)" :key="item.name">
              <button class="text-link" type="button" @click="locate = item">{{ item.name }}{{ item.line ? " 第 " + item.line + " 行" : "" }}：{{ item.issue }}</button>
              <small v-if="item.snippet">　{{ item.snippet }}</small>
            </li>
          </ul>
          <p class="ack-row"><label><input v-model="checked" type="checkbox" /> 已核对模型内容</label></p>
          <pre v-if="locate?.source" class="ttl-source"><span v-for="(line, index) in locate.source.split(/\r?\n/)" :key="index" :class="{ on: locate.line === index + 1 }">{{ index + 1 }}　{{ line }}</span></pre>
        </div>
      </section>
      <p v-if="catalogError" class="error">{{ catalogError }}</p>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="receipt" class="notice">{{ receipt }}</p>
    </div>
    <footer class="form-foot">
      <span>保存后不占用发布版本</span>
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="goBack">取消</button>
      <button class="ghost" type="button" @click="save">保存草稿</button>
      <button class="create" type="button" :disabled="!canPublish" @click="publishOpen = true">发布</button>
    </footer>
    <div v-if="publishOpen" class="overlay" @click.self="publishOpen = false">
      <div class="dialog" role="dialog" aria-label="确认发布">
        <button class="close" type="button" aria-label="关闭" @click="publishOpen = false">×</button>
        <h2>确认发布</h2>
        <p>资产名称：{{ name }}</p>
        <p>业务域：{{ domain }}</p>
        <p>发布版本：v1.0.0</p>
        <p>语法校验：{{ passed ? "全部通过" : "未通过" }}</p>
        <label class="field">变更说明　<small>选填</small><textarea v-model="note" /></label>
        <div class="dialog-actions">
          <button class="ghost" type="button" @click="publishOpen = false">取消</button>
          <button class="create" type="button" @click="publishOpen = false; publish()">确认发布</button>
        </div>
      </div>
    </div>
  </div>
</template>

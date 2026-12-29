<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { api, formatError } from "../api";
import { authoring, saveDraft } from "../authoring";
import ObjectPicker from "../components/ObjectPicker.vue";
import PageHeader from "../components/PageHeader.vue";
import TermNamePicker from "../components/TermNamePicker.vue";
import type { TermSourceItem } from "../semantic";
import { loadAllCatalog, type CatalogItem } from "../catalog";
import { isDocumentLibrary } from "../data";
import { aliasError, domainChoices, isReviewKind, publishBlocked, termSaveError } from "../forms";
import { returnTarget } from "../listState";
import { kindCodes, kindLabels } from "../nav";
import { localName } from "../ontology";
import { loadBusinessObjects, termNameSources, termSourceLine, type BusinessObject, type ModelBundle } from "../semantic";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const kind = computed(() => String(route.params.kind || ""));
const id = computed(() => String(route.params.id || ""));
const creating = computed(() => route.path.endsWith("/new"));
const fromDetail = computed(() => typeof route.query.from === "string" && route.query.from.includes("/" + id.value) && !String(route.query.from).endsWith("/edit"));
const name = ref("");
const domain = ref("");
const definition = ref("");
const objectId = ref("");
const source = ref("");
const roles = ref("");
const documentRef = ref("");
const scope = ref("");
const body = ref("");
const sourceNote = ref("");
const io = ref("");
const control = ref("");
const exceptions = ref("");
const clause = ref("");
const moreOpen = ref(false);
const aliases = ref<string[]>([]);
const aliasInput = ref("");
const objects = ref<BusinessObject[]>([]);
const models = ref<CatalogItem[]>([]);
const bundles = ref(new Map<string, ModelBundle>());
const sources = ref<TermSourceItem[]>([]);
const metrics = ref<CatalogItem[]>([]);
const domains = ref<string[]>([]);
const documents = ref<CatalogItem[]>([]);
const revision = ref<number | null>(null);
const dirty = ref(false);
const error = ref("");
const saved = ref("");
const sourceNotice = ref("");
const publishOpen = ref(false);
const note = ref("");
const title = computed(() => (creating.value ? "新建" : "编辑") + (kindLabels[kind.value] || "资产"));
const blocked = computed(() => publishBlocked(kind.value) || isReviewKind(kind.value));
const selectedObject = computed(() => objects.value.find((item) => item.id === objectId.value) || null);
const selectedSource = computed(() => sources.value.find((item) => item.id === source.value) || null);
const unboundName = computed(() => kind.value === "terms" && !creating.value && Boolean(name.value) && !selectedSource.value);
const objectPlaceholder = computed(() => {
  if (!domain.value) return "请先选择业务域";
  if (!objects.value.length) return "当前业务域暂无可选对象";
  return "搜索并选择业务对象";
});
const sourceLine = computed(() => {
  const picked = selectedSource.value;
  if (!picked) return "";
  return termSourceLine(picked);
});
const saveLabel = computed(() => (kind.value === "terms" ? "保存" : "保存草稿"));
const processPolicy = computed(() => kind.value === "processes" || kind.value === "policies");

function mark() { dirty.value = true; }

onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));

async function loadDirectory() {
  try {
    const page = await loadAllCatalog("");
    domains.value = domainChoices(page.items);
    models.value = page.items.filter((item) => item.kind === "ontology");
    metrics.value = page.items.filter((item) => item.kind === "metrics");
    const libraries = page.items.filter((item) => item.kind === "data" && isDocumentLibrary(item));
    const found: CatalogItem[] = [];
    for (const library of libraries) {
      try {
        const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(library.id) + "/context?level=STANDARD");
        const raw = detail.documents || detail.items;
        if (!Array.isArray(raw)) continue;
        for (const item of raw as Record<string, unknown>[]) {
          const docId = String(item.id || item.document_id || "");
          if (!docId) continue;
          found.push({
            ...library,
            id: docId,
            name: String(item.name || "未命名文档"),
            summary: String(item.summary || library.name),
          });
        }
      } catch {
        // A single library may be unauthorized; keep documents from the others.
      }
    }
    documents.value = found;
  } catch (e) {
    error.value = formatError(e);
  }
}

async function loadObjects() {
  objects.value = [];
  bundles.value = new Map();
  if (!domain.value) return;
  try {
    const page = await loadBusinessObjects(models.value, domain.value);
    objects.value = page.objects;
    bundles.value = page.bundles;
  } catch (e) {
    error.value = formatError(e);
  }
}

function loadSources() {
  sources.value = [];
  if (!objectId.value) return;
  const selected = selectedObject.value;
  if (!selected) return;
  const bundle = bundles.value.get(selected.modelId);
  sources.value = termNameSources(selected, bundle?.entities || [], metrics.value);
}

const ready = ref(false);
watch(domain, async () => {
  if (!ready.value) {
    await loadObjects();
    loadSources();
    return;
  }
  if (!creating.value) return;
  if (kind.value === "terms") {
    objectId.value = "";
    source.value = "";
    name.value = "";
  }
  await loadObjects();
  loadSources();
  mark();
});
watch(objectId, () => {
  if (!ready.value) {
    loadSources();
    return;
  }
  const hadName = Boolean(source.value || name.value);
  source.value = "";
  if (kind.value === "terms") name.value = "";
  loadSources();
  sourceNotice.value = hadName ? "原名称来源已清除，请重新选择并核对定义与别名。" : "";
  mark();
});
watch(source, () => {
  const picked = sources.value.find((item) => item.id === source.value);
  if (picked && kind.value === "terms") {
    name.value = picked.name;
    sourceNotice.value = "";
  }
  if (ready.value) mark();
});

onMounted(async () => {
  await loadDirectory();
  if (creating.value || !id.value) {
    await loadObjects();
    return;
  }
  try {
    const detail = await api<Record<string, unknown>>("/api/v1/cognitive/selectors/assets/" + encodeURIComponent(id.value) + "/context?level=STANDARD");
    name.value = String(detail.name || "");
    domain.value = String(detail.domain || detail.professional_domain || "");
    definition.value = String(detail.summary || detail.definition || "");
    objectId.value = String(detail.subject || detail.object_id || "");
    source.value = String(detail.source || detail.name_source || "");
    roles.value = String(detail.roles || "");
    documentRef.value = String(detail.document || "");
    aliases.value = Array.isArray(detail.aliases) ? detail.aliases.map(String) : [];
    scope.value = String(detail.scope || "");
    body.value = String(detail.body || "");
    sourceNote.value = String(detail.source_note || "");
    io.value = String(detail.io || "");
    control.value = String(detail.control || "");
    exceptions.value = String(detail.exceptions || "");
    clause.value = String(detail.clause || "");
    const raw = detail.lifecycle_revision ?? detail.draft_revision;
    revision.value = typeof raw === "number" ? raw : null;
    await loadObjects();
    loadSources();
    dirty.value = false;
  } catch (e) {
    error.value = formatError(e);
  } finally {
    await nextTick();
    ready.value = true;
  }
});

if (creating.value) ready.value = true;

function checkAlias() {
  error.value = "";
  if (!aliases.value.length) {
    error.value = "当前没有别名需要检查。";
    return;
  }
  const clash = aliases.value.find((item, index) => aliases.value.findIndex((entry) => entry.toLowerCase() === item.toLowerCase()) !== index || item.toLowerCase() === name.value.toLowerCase());
  error.value = clash ? "与当前术语名称或已添加别名重复：" + clash : "当前未发现重复。";
}

function addAlias() {
  const issue = aliasError(name.value, aliases.value, aliasInput.value);
  if (issue) {
    error.value = issue;
    return;
  }
  aliases.value.push(aliasInput.value.trim());
  aliasInput.value = "";
  mark();
}

function validate() {
  if (kind.value === "terms") return termSaveError({ domain: domain.value, objectId: objectId.value, source: source.value, name: name.value });
  if (!name.value.trim()) return "请填写名称。";
  if (!domain.value) return "请选择业务域。";
  return "";
}

async function save() {
  error.value = validate();
  saved.value = "";
  if (error.value) return;
  try {
    const key = crypto.randomUUID();
    const kindCode = kindCodes[kind.value] || kind.value;
    const content = { definition: definition.value, object_id: objectId.value, source: source.value, aliases: aliases.value, roles: roles.value, document: documentRef.value, scope: scope.value, body: body.value, source_note: sourceNote.value, io: io.value, control: control.value, exceptions: exceptions.value, clause: clause.value };
    let savedId = id.value;
    if (creating.value) {
      const created = await saveDraft<Record<string, unknown>>("/drafts/create", { name: name.value, domain_id: domain.value, kind: kindCode, content }, () =>
        authoring("/assets", {
          professional_ref: { kind: kindCode, object_id: objectId.value || name.value, domain: domain.value },
          owner: { kind: "USER", subject: session.user?.actor_user_id || "" },
        }), key);
      savedId = String(created.draft_id || created.asset_id || created.id || "");
    } else {
      if (revision.value == null) {
        error.value = "服务端未返回当前修订号，本次没有提交，以避免覆盖他人修改。";
        return;
      }
      await saveDraft("/drafts/save", {
        draft_id: id.value,
        expected_draft_revision: revision.value,
        name: name.value,
        domain_id: domain.value,
        kind: kindCode,
        content,
        references: [],
      }, () => authoring("/assets", {
        professional_ref: { kind: kindCode, object_id: id.value, domain: domain.value },
        owner: { kind: "USER", subject: session.user?.actor_user_id || "" },
      }), key);
    }
    dirty.value = false;
    saved.value = "已保存为待生效。";
    if (savedId) {
      await router.push({ path: "/assets/" + kind.value + "/" + savedId, query: { from: typeof route.query.from === "string" ? route.query.from : "/assets/" + kind.value } });
    }
  } catch (e) {
    error.value = formatError(e);
  }
}

async function publish() {
  error.value = validate();
  saved.value = "";
  if (error.value || blocked.value) return;
  try {
    if (dirty.value || creating.value) await save();
    if (error.value) return;
    const draftId = id.value;
    if (!draftId) {
      error.value = "请先保存草稿，再提交发布。";
      return;
    }
    if (revision.value == null && !creating.value) {
      error.value = "服务端未返回当前修订号，本次没有提交发布。";
      return;
    }
    await saveDraft("/drafts/publish", {
      draft_id: draftId,
      expected_draft_revision: revision.value,
      note: note.value,
    }, () => authoring("/publish", { id: draftId, note: note.value }), crypto.randomUUID());
    dirty.value = false;
    saved.value = "服务端已返回发布结果。";
  } catch (e) {
    error.value = formatError(e);
  }
}

function goBack() {
  router.push(returnTarget(route.query.from, creating.value ? "/assets/" + kind.value : fromDetail.value ? "/assets/" + kind.value + "/" + id.value : "/assets/" + kind.value));
}
</script>

<template>
  <div class="form-page">
    <PageHeader :back-label="creating || !fromDetail ? '返回列表' : '返回详情'" :title="title" @back="goBack" />
    <div class="form-body">
      <p v-if="isReviewKind(kind)" class="notice">该类型的专业正文字段仍在 #476 评审中。当前只保存服务端已经接受的名称、业务域和定义。</p>
      <section v-if="kind === 'terms'" class="sheet">
        <div class="pair">
          <label class="field">业务域 <em>*</em>
            <select v-model="domain" :disabled="!creating && Boolean(domain)"><option value="">请选择业务域</option><option v-for="item in domains" :key="item" :value="item">{{ item }}</option></select>
          </label>
          <ObjectPicker v-model="objectId" label="相关对象" required :disabled="!domain" :placeholder="objectPlaceholder" :items="objects.map((item) => ({ id: item.id, name: item.name, hint: item.hint }))" />
        </div>
        <TermNamePicker v-model="source" :items="sources" :disabled="!objectId" />
        <small v-if="selectedSource" class="source-line">名称来源　{{ sourceLine }}</small>
        <div v-if="selectedSource?.description">
          <small class="source-line">来源说明</small>
          <p class="source-desc">{{ selectedSource.description }}</p>
        </div>
        <p v-else-if="unboundName" class="warn-inline">原名称「{{ name }}」。编辑保存前需补选名称来源。</p>
        <small v-else-if="!selectedSource" class="hint">从相关对象、其属性或已生效指标中选择。</small>
        <p v-if="sourceNotice" class="warn-inline">{{ sourceNotice }}</p>
        <label class="field">正式定义（选填）<textarea v-model="definition" placeholder="说明术语的业务含义、适用范围和判断条件。" @input="mark" /></label>
        <div class="field">
          <span>同义词与别名</span>
          <div class="chips"><button v-for="item in aliases" :key="item" class="chip" type="button" @click="aliases = aliases.filter((entry) => entry !== item); mark()">{{ item }} ×</button></div>
          <input v-model="aliasInput" placeholder="输入别名后按回车添加" @keydown.enter.prevent="addAlias" />
          <button class="text-link" type="button" @click="checkAlias">检查重名</button>
        </div>
      </section>
      <template v-else-if="processPolicy">
        <section class="sheet">
          <h2>{{ kind === 'processes' ? '流程定义' : '制度与知识定义' }}</h2>
          <div class="triple">
            <label class="field">{{ kind === 'processes' ? '流程名称' : '制度与知识名称' }} <em>*</em><input v-model="name" :placeholder="kind === 'processes' ? '请输入流程名称' : '请输入制度与知识名称'" @input="mark" /></label>
            <label class="field">业务域 <em>*</em><select v-model="domain" :disabled="!creating && Boolean(domain)" @change="mark"><option value="">请选择业务域</option><option v-for="item in domains" :key="item" :value="item">{{ item }}</option></select></label>
            <label v-if="kind === 'processes'" class="field">责任角色<input v-model="roles" placeholder="请输入责任角色" @input="mark" /></label>
            <label v-else class="field">文档引用
              <select v-model="documentRef" @change="mark"><option value="">请选择文档</option><option v-for="item in documents" :key="item.id" :value="item.id">{{ item.name }}</option></select>
            </label>
          </div>
          <label class="field">业务定义<textarea v-model="definition" placeholder="说明业务内容和适用边界" @input="mark" /></label>
        </section>
        <section class="sheet">
          <h2>{{ kind === 'processes' ? '流程与责任' : '制度与条款' }}</h2>
          <label class="field">适用范围<textarea v-model="scope" @input="mark" /></label>
          <label class="field">{{ kind === 'processes' ? '步骤与责任 · 每行一项' : '制度条款 · 每行一项' }}<textarea v-model="body" @input="mark" /></label>
          <label class="field">来源<textarea v-model="sourceNote" @input="mark" /></label>
          <button class="more-info" type="button" @click="moreOpen = !moreOpen">选填 · 更多专业信息</button>
          <template v-if="moreOpen && kind === 'processes'">
            <label class="field">输入与输出<textarea v-model="io" @input="mark" /></label>
            <label class="field">控制点<textarea v-model="control" @input="mark" /></label>
            <label class="field">异常处理<textarea v-model="exceptions" @input="mark" /></label>
          </template>
          <label v-else-if="moreOpen" class="field">条款位置<input v-model="clause" @input="mark" /></label>
        </section>
      </template>
      <section v-else class="sheet">
        <div class="pair">
          <label class="field">名称 <em>*</em><input v-model="name" @input="mark" /></label>
          <label class="field">业务域 <em>*</em><select v-model="domain" @change="mark"><option value="">请选择业务域</option><option v-for="item in domains" :key="item" :value="item">{{ item }}</option></select></label>
        </div>
        <label class="field">定义<textarea v-model="definition" @input="mark" /></label>
      </section>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="saved" class="notice">{{ saved }}</p>
    </div>
    <footer class="form-foot">
      <span v-if="publishBlocked(kind)">本版本暂不开放发布</span>
      <span v-else-if="isReviewKind(kind)">专业字段仍在评审，当前暂不发布</span>
      <span class="spacer"></span>
      <button v-if="!processPolicy" class="ghost" type="button" @click="goBack">取消</button>
      <button class="ghost" type="button" :disabled="Boolean(validate())" @click="save">{{ saveLabel }}</button>
      <button class="create" type="button" :disabled="blocked || Boolean(validate())" :title="blocked ? '本版本暂不开放发布' : ''" @click="publishOpen = true">发布</button>
    </footer>
    <div v-if="publishOpen" class="overlay" @click.self="publishOpen = false">
      <div class="dialog" role="dialog" aria-label="确认发布">
        <button class="close" type="button" aria-label="关闭" @click="publishOpen = false">×</button>
        <h2>确认发布</h2>
        <p>资产名称：{{ name || "—" }}</p>
        <p>业务域：{{ domain || "—" }}</p>
        <label class="field">变更说明　<small>选填</small><textarea v-model="note" placeholder="简要说明本次发布的内容" /></label>
        <div class="dialog-actions">
          <button class="ghost" type="button" @click="publishOpen = false">取消</button>
          <button class="create" type="button" @click="publishOpen = false; publish()">确认发布</button>
        </div>
      </div>
    </div>
  </div>
</template>

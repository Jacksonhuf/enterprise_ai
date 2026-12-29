<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, APIError, accessNotice } from "../api";
import PageHeader from "../components/PageHeader.vue";
import VersionHistory from "../components/VersionHistory.vue";
import { loadAllCatalog } from "../catalog";
import { isReviewKind } from "../forms";
import { returnTarget } from "../listState";
import { kindLabels, lifecycleLabel } from "../nav";
import { localName } from "../ontology";
import { loadBusinessObjects, matchTermSource, termNameSources, termSourceLine, type TermSourceItem } from "../semantic";
import { useSession } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSession();
const kind = computed(() => String(route.params.kind || ""));
const id = computed(() => String(route.params.id || ""));
const detail = ref<Record<string, unknown> | null>(null);
const error = ref("");
const denied = ref(false);
const historyOpen = ref(false);
const versions = computed(() => {
  const raw = detail.value?.versions || detail.value?.history;
  return Array.isArray(raw) ? raw.map((item) => String(typeof item === "string" ? item : (item as Record<string, unknown>).version || (item as Record<string, unknown>).name || "")).filter(Boolean) : [];
});
const currentVersion = computed(() => String(detail.value?.version || detail.value?.model_version || ""));
const status = computed(() => lifecycleLabel(String(detail.value?.status || detail.value?.display_status || "")));
const actionLabel = computed(() => (status.value === "待生效" ? "继续编辑" : status.value === "已失效" ? "修订" : "编辑"));
const aliases = computed(() => {
  const raw = detail.value?.aliases;
  return Array.isArray(raw) ? raw.map(String) : [];
});
const resolvedSource = ref<TermSourceItem | null>(null);
const sourceLine = computed(() => {
  const kindName = String(detail.value?.source_kind || detail.value?.name_source_kind || "");
  const rawName = String(detail.value?.source_name || "");
  const rawSource = String(detail.value?.name_source || detail.value?.source || detail.value?.name_source_id || "");
  const name = rawName ? (rawName.includes(":") || rawName.includes("/") || rawName.includes("#") ? localName(rawName) : rawName) : "";
  const version = String(detail.value?.source_version || detail.value?.name_source_version || "");
  const subject = String(detail.value?.subject_id || detail.value?.object_id || detail.value?.subject || "");
  const inferredKind = !kindName && rawSource && subject && localName(rawSource) === localName(subject) ? "对象" : kindName;
  const inferredName = name || (inferredKind === "对象" ? String(detail.value?.subject_name || "") : "");
  return termSourceLine(resolvedSource.value, { kind: inferredKind, name: inferredName, id: rawSource, version });
});
const sourceDescription = computed(() => String(detail.value?.source_desc || detail.value?.source_description || resolvedSource.value?.description || ""));
const relatedObject = computed(() => {
  const name = String(detail.value?.subject_name || "");
  const raw = String(detail.value?.subject_id || detail.value?.object_id || detail.value?.subject || "");
  const ident = raw ? localName(raw) : "";
  const shown = name || (raw && raw === ident ? raw : "");
  if (shown && ident && shown !== ident) return shown + " · " + ident;
  return shown || ident || "—";
});

async function resolveTermSource(record: Record<string, unknown>) {
  resolvedSource.value = null;
  if (kind.value !== "terms") return;
  const sourceId = String(record.name_source || record.source || record.name_source_id || "");
  const objectId = String(record.subject || record.object_id || record.subject_id || "");
  if (!sourceId || !objectId) return;
  try {
    const page = await loadAllCatalog("");
    const models = page.items.filter((item) => item.kind === "ontology");
    const metrics = page.items.filter((item) => item.kind === "metrics");
    const loaded = await loadBusinessObjects(models, String(record.domain || record.professional_domain || ""));
    const object = loaded.objects.find((item) => item.id === objectId || localName(item.id) === localName(objectId));
    if (!object) return;
    const bundle = loaded.bundles.get(object.modelId);
    resolvedSource.value = matchTermSource(termNameSources(object, bundle?.entities || [], metrics), sourceId);
  } catch {
    resolvedSource.value = null;
  }
}

onMounted(async () => {
  try {
    detail.value = await api<Record<string, unknown>>(
      "/api/v1/cognitive/selectors/assets/" + encodeURIComponent(id.value) + "/context?level=STANDARD",
    );
    if (detail.value) await resolveTermSource(detail.value);
  } catch (e) {
    denied.value = e instanceof APIError && (e.status === 401 || e.status === 403);
    error.value = accessNotice(e, "当前账户没有查看该资产的权限。");
  }
});

function back() {
  router.push(returnTarget(route.query.from, "/assets/" + kind.value));
}
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回列表" :title="String(detail?.name || kindLabels[kind] || '资产')" :status="detail ? status : ''" @back="back">
      <button v-if="session.build && detail" class="create edit-action" type="button" @click="router.push({ path: '/assets/' + kind + '/' + id + '/edit', query: { from: route.fullPath } })">{{ actionLabel }}</button>
    </PageHeader>
    <div class="form-body">
      <p v-if="denied" class="error">{{ error }}</p>
      <p v-else-if="error" class="error">{{ error }}</p>
      <p v-else-if="isReviewKind(kind)" class="notice">该类型的专业查看排版仍在 #476 评审中。当前只展示服务端已经返回的字段。</p>
      <p v-if="(kind === 'processes' || kind === 'policies') && status === '待生效'" class="notice">本版本暂不开放发布。保存为待生效后，可继续编辑。</p>
      <p v-if="detail && versions.length > 1" class="version-line">当前版本　{{ currentVersion || "—" }}　<button class="text-link" type="button" @click="historyOpen = true">版本历史</button></p>
      <section v-if="detail && kind === 'terms'" class="sheet">
        <div class="pair">
          <div><small>业务域</small><p>{{ detail.domain || detail.professional_domain || "—" }}</p></div>
          <div><small>相关对象</small><p>{{ relatedObject }}</p></div>
        </div>
        <div>
          <small>术语名称</small>
          <p>{{ detail.name || "—" }}</p>
          <small v-if="sourceLine">名称来源　{{ sourceLine }}</small>
          <p v-else-if="detail.name" class="warn-inline">原术语「{{ detail.name }}」需补选名称来源。</p>
          <div v-if="sourceDescription">
            <small>来源说明</small>
            <p class="source-desc">{{ sourceDescription }}</p>
          </div>
        </div>
        <div>
          <small>正式定义（选填）</small>
          <p>{{ detail.summary || detail.definition || "—" }}</p>
        </div>
        <div>
          <small>同义词与别名</small>
          <div class="alias-box">
            <span v-for="item in aliases" :key="item" class="chip">{{ item }}</span>
            <span v-if="!aliases.length">—</span>
          </div>
        </div>
      </section>
      <template v-else-if="detail && (kind === 'processes' || kind === 'policies')">
        <section class="sheet">
          <h2>{{ kind === 'processes' ? '流程定义' : '制度与知识定义' }}</h2>
          <div class="triple">
            <div><small>{{ kind === 'processes' ? '流程名称' : '制度与知识名称' }}</small><p>{{ detail.name || "—" }}</p></div>
            <div><small>业务域</small><p>{{ detail.domain || detail.professional_domain || "—" }}</p></div>
            <div v-if="kind === 'processes'"><small>责任角色</small><p>{{ detail.roles || "—" }}</p></div>
            <div v-else><small>文档引用</small><p>{{ detail.document || detail.source || "—" }}</p></div>
          </div>
          <div><small>业务定义</small><p>{{ detail.summary || detail.definition || "—" }}</p></div>
        </section>
        <section class="sheet">
          <h2>{{ kind === 'processes' ? '流程与责任' : '制度与条款' }}</h2>
          <div><small>适用范围</small><p>{{ detail.scope || "—" }}</p></div>
          <div><small>{{ kind === 'processes' ? '步骤与责任 · 每行一项' : '制度条款 · 每行一项' }}</small><p class="pre">{{ detail.body || "—" }}</p></div>
          <div><small>来源</small><p>{{ detail.source_note || detail.source || "—" }}</p></div>
          <template v-if="kind === 'processes'">
            <div><small>输入与输出</small><p class="pre">{{ detail.io || "—" }}</p></div>
            <div><small>控制点</small><p class="pre">{{ detail.control || "—" }}</p></div>
            <div><small>异常处理</small><p class="pre">{{ detail.exceptions || "—" }}</p></div>
          </template>
          <div v-else><small>条款位置</small><p>{{ detail.clause || "—" }}</p></div>
        </section>
      </template>
      <section v-else-if="detail" class="sheet">
        <div class="pair">
          <div><small>名称</small><p>{{ detail.name || "—" }}</p></div>
          <div><small>业务域</small><p>{{ detail.domain || detail.professional_domain || "—" }}</p></div>
        </div>
        <div>
          <small>定义</small>
          <p>{{ detail.summary || detail.definition || "服务端未返回定义。" }}</p>
        </div>
      </section>
    </div>
    <VersionHistory v-if="historyOpen" :versions="versions" :current="currentVersion" @close="historyOpen = false" />
  </div>
</template>

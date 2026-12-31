<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { accessNotice, APIError } from "../api";
import PageHeader from "../components/PageHeader.vue";
import KnowledgeEditor from "../components/workbench/KnowledgeEditor.vue";
import MetricEditor from "../components/workbench/MetricEditor.vue";
import RuleEditor from "../components/workbench/RuleEditor.vue";
import TermEditor from "../components/workbench/TermEditor.vue";
import { returnTarget } from "../listState";
import { kindLabels } from "../nav";
import { call, domainsFor, explain, holds, isConflict, latest, learnNames, loadAccess, readRecord, versionsOf, Writer, type Access } from "../workbench";
import {
  baseFromQuery, baseQuery, can, conflictReasons, emptyKnowledge, emptyMetric, emptyRule, issueLine, knowledgeSave, publishBody, queryBody,
  readKnowledge, readMetric, readRule, selector, specs, termCheck, termSave, writeKnowledge, writeMetric, writeRule,
  type Issue, type Json, type Target,
} from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const kind = String(route.params.kind);
const spec = specs[kind];
const access = ref<Access>({ connected: false, direct: [], delegated: [] });
const form = ref<any>(null);
const target = ref<Target>({});
const actions = ref<string[]>([]);
const domains = ref<string[]>([]);
const issues = ref<Issue[]>([]);
const checked = ref(false);
const summary = ref<Json | null>(null);
const conflicts = ref<Json | null>(null);
const confirmed = ref(false);
const owner = ref("");
const loading = ref(true);
const fatal = ref("");
const error = ref("");
const stale = ref(false);
const saved = ref("");
const busy = ref(false);
const asking = ref(false);
const unknown = ref(false);
const readonly = ref("");
const snapshot = ref("");
const editor = ref<{ flush?: () => boolean } | null>(null);
const writer = new Writer();
let settle: ((out: Json) => Promise<void>) | null = null;

const isDraftRoute = () => route.path.includes("/drafts/");
const locked = computed(() => Boolean(target.value.draftId || target.value.base));
const title = computed(() => (locked.value ? "编辑" : "新建") + kindLabels[kind]);
const choices = computed(() => (form.value?.domain && !domains.value.includes(form.value.domain) ? [form.value.domain, ...domains.value] : domains.value));
const canCheck = computed(() => holds(access.value, spec, spec.group === "terms" ? "b2.check_conflicts" : "draft.read"));
const canSave = computed(() => !readonly.value && can(actions.value, target.value.draftId ? "save" : target.value.base ? "revise" : "create"));

function body(): Json {
  const f = form.value;
  if (!f.domain) throw new Error("请选择业务域。");
  if (spec.group === "terms") {
    if (!f.subject) throw new Error("请选择相关对象。");
    if (!f.name_source) throw new Error("请选择术语名称。");
    return termCheck(f, {});
  }
  if (!f.name.trim()) throw new Error("请填写资产名称。");
  return spec.group === "metrics" ? writeMetric(f) : spec.group === "rules" ? writeRule(f) : writeKnowledge(f);
}
function saveBody(): Json {
  const f = form.value;
  const out = body();
  if (spec.group === "terms") return termSave(f, target.value);
  if (spec.group === "knowledge") return knowledgeSave(f, target.value);
  return { ...out, ...selector(target.value) };
}
function fingerprint() {
  if (!form.value) return "";
  try {
    return JSON.stringify([body(), spec.group === "terms" ? form.value.definition.trim() : ""]);
  } catch {
    return "invalid" + JSON.stringify(form.value);
  }
}
const dirty = computed(() => fingerprint() !== snapshot.value);
const canPublish = computed(() => {
  if (readonly.value) return false;
  if (target.value.draftId && !dirty.value) return can(actions.value, "publish");
  // The draft's own allowed_actions decide once the pending edits are saved.
  return canSave.value && holds(access.value, spec, "draft.publish");
});
const needsConfirm = computed(() => spec.group === "terms" && Boolean(conflicts.value?.conflicts?.length));
const mayConfirm = computed(() => holds(access.value, spec, "b2.confirm_conflicts"));

watch(fingerprint, () => {
  if (!dirty.value) return;
  saved.value = "";
  checked.value = false;
  conflicts.value = null;
});

onBeforeRouteLeave((to) => {
  if (target.value.draftId && to.path === `/assets/${kind}/drafts/${target.value.draftId}`) return true;
  return !dirty.value || window.confirm("有未保存的更改，确认离开？");
});

function readForm(view: Json) {
  if (spec.group === "terms") return { domain: view.domain, name: view.name || "", subject: view.subject, name_source: view.name_source, definition: view.definition || "", aliases: [...(view.aliases || [])] };
  if (spec.group === "metrics") return readMetric(view.form);
  if (spec.group === "rules") return readRule(view.form);
  return readKnowledge(view);
}
function showCheck(out: Json) {
  if (spec.group === "terms") {
    conflicts.value = out.check_status ? out : null;
    confirmed.value = false;
  } else {
    checked.value = true;
    summary.value = out.summary || null;
  }
  if (out.issues) issues.value = out.issues;
}

async function load() {
  loading.value = true;
  fatal.value = error.value = saved.value = readonly.value = "";
  stale.value = checked.value = false;
  conflicts.value = summary.value = null;
  issues.value = [];
  form.value = null;
  try {
    access.value = await loadAccess();
    const id = String(route.params.id || "");
    if (!id) {
      target.value = {};
      domains.value = await domainsFor();
      form.value = spec.group === "terms" ? { domain: "", name: "", definition: "", aliases: [] }
        : spec.group === "metrics" ? emptyMetric() : spec.group === "rules" ? emptyRule() : emptyKnowledge(spec.code);
      const wanted = String(route.query.domain || "");
      form.value.domain = domains.value.includes(wanted) ? wanted : domains.value.length === 1 ? domains.value[0] : "";
      snapshot.value = fingerprint();
      return;
    }
    let view: Json;
    if (isDraftRoute()) {
      view = await readRecord(spec, { draft_id: id });
      target.value = { draftId: view.draft_id, revision: view.draft_revision, base: view.base };
    } else {
      const base = baseFromQuery(id, route.query) || latest(await versionsOf(spec, id))?.base;
      if (!base) throw new Error("没有可访问的正式版本。");
      view = await readRecord(spec, base);
      target.value = { base: view.base || base };
    }
    if (spec.group === "knowledge" && view.kind !== spec.code) throw new Error("该记录不属于" + kindLabels[kind] + "。");
    actions.value = view.allowed_actions || [];
    owner.value = view.owner_display || view.editor_display || "";
    form.value = readForm(view);
    snapshot.value = fingerprint();
    learnNames(view);
    issues.value = view.issues || [];
    if (view.redacted) readonly.value = "该工作稿的引用已变化或无权查看，内容暂不可编辑。";
    else if (!canSave.value) readonly.value = "当前账户只能查看该内容。";
    if (target.value.draftId && !view.redacted) {
      showCheck(view);
      if (spec.group === "terms" && canCheck.value && view.name_source) await call("/terms/conflicts", termCheck(form.value, target.value)).then(showCheck, () => undefined);
    }
  } catch (e) {
    fatal.value = accessNotice(e, "当前账户没有查看该资产的权限。");
  } finally {
    loading.value = false;
  }
}
onMounted(load);
watch(() => route.path, () => {
  if (String(route.params.id || "") !== (target.value.draftId || target.value.base?.asset_id || "")) load();
});
watch(() => form.value?.domain, async (domain) => {
  if (locked.value) return;
  actions.value = [];
  if (!domain) return;
  try {
    const page = await call(`/${spec.group}/drafts`, { ...queryBody(spec, domain), limit: 1 });
    if (!locked.value && form.value?.domain === domain) actions.value = page.can_create ? ["create"] : [];
  } catch (e) {
    error.value = explain(e);
  }
});

function fail(e: unknown) {
  error.value = explain(e);
  stale.value = isConflict(e);
  unknown.value = Boolean(writer.pending);
  if (e instanceof APIError && e.issues.length) {
    issues.value = e.issues;
    checked.value = true;
  }
}
async function run(work: () => Promise<void>) {
  if (busy.value) return;
  error.value = "";
  stale.value = false;
  busy.value = true;
  try {
    if (editor.value?.flush && !editor.value.flush()) throw new Error("请检查别名。");
    await work();
  } catch (e) {
    fail(e);
  } finally {
    busy.value = false;
  }
}
async function write(path: string, payload: Json, done: (out: Json) => Promise<void>) {
  settle = done;
  await done(await writer.send(path, payload));
}
const retry = () => run(async () => {
  const out = await writer.retry();
  unknown.value = false;
  await settle!(out);
});

const check = () => run(async () => {
  const out = body();
  showCheck(spec.group === "terms" ? await call("/terms/conflicts", termCheck(form.value, target.value)) : await call(`/${spec.group}/check`, out));
});

async function save() {
  const payload = saveBody();
  const mark = fingerprint();
  const refs = (payload.references || []).map((r: Json) => r.ref_id);
  await write(`/${spec.group}/save`, payload, async (out) => {
    const moved = !target.value.draftId;
    target.value = { draftId: out.draft_id, revision: out.draft_revision, base: target.value.base };
    actions.value = out.allowed_actions || [];
    if (spec.group === "knowledge") form.value.saved = refs;
    snapshot.value = mark;
    showCheck(out);
    saved.value = `已保存为待生效（工作稿 r${out.draft_revision}）。`;
    if (moved) await router.replace({ path: `/assets/${kind}/drafts/${out.draft_id}`, query: route.query.from ? { from: route.query.from } : {} });
  });
}

const ask = () => run(async () => {
  if (dirty.value || !target.value.draftId) await save();
  if (!can(actions.value, "publish")) throw new Error(issues.value.length ? "已保存为待生效。请补齐下列内容后再发布。" : "已保存为待生效。当前账户不能发布该工作稿。");
  if (spec.group === "terms" && canCheck.value && !conflicts.value) showCheck(await call("/terms/conflicts", termCheck(form.value, target.value)));
  if (spec.group === "knowledge" && issues.value.length) throw new Error("请补齐下列内容后再发布。");
  confirmed.value = false;
  asking.value = true;
});

const publish = () => run(async () => {
  asking.value = false;
  const token = needsConfirm.value ? conflicts.value!.confirmation || "" : "";
  try {
    await write(`/${spec.group}/publish`, publishBody(spec, target.value.draftId!, target.value.revision!, token), async (out) => {
      snapshot.value = fingerprint();
      const back = returnTarget(route.query.from, "/assets/" + kind);
      const from = back.startsWith(`/assets/${kind}/`) ? "/assets/" + kind : back;
      await router.replace({ path: `/assets/${kind}/${out.base.asset_id}`, query: { ...baseQuery(out.base), from } });
    });
  } catch (e) {
    if (e instanceof APIError && e.code === "TERM_CONFLICT" && canCheck.value) {
      await call("/terms/conflicts", termCheck(form.value, target.value)).then(showCheck, () => undefined);
    }
    throw e;
  }
});

const back = () => router.push(returnTarget(route.query.from, "/assets/" + kind));
const checkNote: Record<string, string> = { DENIED: "当前账户没有查重权限。", UNAVAILABLE: "查重暂时不可用，请稍后重试。", STALE: "工作稿已变化，请重新查重。" };
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回" :title="title" :status="target.draftId ? '待生效' : ''" :owner="owner" @back="back" />
    <div class="form-body">
      <p v-if="loading" class="notice">正在读取。</p>
      <p v-else-if="fatal" class="error">{{ fatal }}　<button class="text-link" type="button" @click="load">重试</button></p>
      <template v-else-if="form">
        <p v-if="readonly" class="warn">{{ readonly }}</p>
        <p v-else-if="target.base" class="version-line">基于正式版本 v{{ target.base.revision }} 修订。发布前，原版本继续生效。</p>
        <p v-if="!locked && !domains.length" class="warn">没有可访问的业务域。请先发布本体模型。</p>
        <fieldset class="wb-fieldset" :disabled="Boolean(readonly) || busy || unknown">
          <TermEditor v-if="spec.group === 'terms'" ref="editor" :form="form" :domains="choices" :locked="locked" :can-check="canCheck" @check="check" />
          <MetricEditor v-else-if="spec.group === 'metrics'" :form="form" :domains="choices" :locked="locked" />
          <RuleEditor v-else-if="spec.group === 'rules'" :form="form" :domains="choices" :locked="locked" />
          <KnowledgeEditor v-else ref="editor" :form="form" :spec="spec" :domains="choices" :locked="locked" />
        </fieldset>

        <section v-if="conflicts" class="sheet" aria-label="查重结果">
          <h2>查重结果</h2>
          <p v-if="conflicts.check_status !== 'CHECKED'">{{ checkNote[conflicts.check_status] || "查重未完成。" }}</p>
          <p v-else-if="!conflicts.conflicts?.length" class="wb-ok">未发现重复的术语或别名。</p>
          <ul v-else><li v-for="c in conflicts.conflicts" :key="c.object_id + c.reason">{{ conflictReasons[c.reason] || c.reason }}：{{ c.name }}（{{ c.domain }} · v{{ c.revision }}）<template v-if="c.matched?.length">，命中 {{ c.matched.join("、") }}</template></li></ul>
        </section>
        <section v-if="summary" class="sheet">
          <h2>规则预览 <small v-if="!checked">内容已修改，重新检查后更新</small></h2>
          <p>适用范围：{{ summary.applicability }}</p>
          <p v-for="g in summary.groups" :key="g.id">{{ g.id }} {{ g.name === g.id ? "" : g.name }}：{{ g.decision }}</p>
          <p>判定：{{ summary.decision }}</p>
        </section>
        <section v-if="issues.length" class="sheet wb-issues" aria-label="待处理项">
          <h2>发布前需处理 <small v-if="!checked && !readonly">内容已修改，保存或检查后更新</small></h2>
          <ul><li v-for="(issue, i) in issues" :key="i">{{ issueLine(issue) }}</li></ul>
        </section>
        <p v-else-if="checked && !issues.length" class="notice wb-ok">检查通过，内容完整。</p>
      </template>
    </div>
    <div v-if="error || saved" class="wb-flash" role="status" :class="{ bad: error }">
      {{ error || saved }}
      <button v-if="unknown" class="text-link" type="button" :disabled="busy" @click="retry">重试原操作</button>
      <button v-else-if="stale" class="text-link" type="button" @click="load">放弃修改并重新读取</button>
      <button v-else-if="error && issues.length" class="text-link" type="button" @click="($event.target as HTMLElement).closest('.form-page')?.querySelector('.wb-issues')?.scrollIntoView({ behavior: 'smooth' })">查看 {{ issues.length }} 项</button>
    </div>
    <footer v-if="form && !loading" class="form-foot">
      <span v-if="target.draftId" class="owner-text">工作稿 r{{ target.revision }}{{ dirty ? " · 有未保存的更改" : canSave && !canPublish ? (issues.length ? " · 补齐待处理项后可发布" : " · 当前不可发布") : "" }}</span>
      <span v-else-if="!locked && form.domain && !canSave" class="owner-text">当前账户不能在该业务域新建。</span>
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="back">{{ readonly ? "返回" : "取消" }}</button>
      <button v-if="spec.group !== 'terms' && canCheck && canSave" class="ghost" type="button" :disabled="busy || unknown" @click="check">检查</button>
      <button v-if="canSave" class="ghost" type="button" :disabled="busy || unknown || (Boolean(target.draftId) && !dirty)" @click="run(save)">保存</button>
      <button v-if="canPublish" class="create" type="button" :disabled="busy || unknown" @click="ask">发布</button>
    </footer>
    <div v-if="asking" class="overlay" @click.self="asking = false">
      <div class="dialog" role="dialog" aria-label="确认发布">
        <button class="close" type="button" aria-label="关闭" @click="asking = false">×</button>
        <h2>确认发布</h2>
        <p>资产名称：{{ form.name }}</p>
        <p>业务域：{{ form.domain }}</p>
        <p>发布后立即生效{{ target.base ? `，并替代 v${target.base.revision}` : "" }}。</p>
        <template v-if="needsConfirm">
          <ul><li v-for="c in conflicts!.conflicts" :key="c.object_id + c.reason">{{ conflictReasons[c.reason] || c.reason }}：{{ c.name }}（{{ c.domain }} · v{{ c.revision }}）</li></ul>
          <label v-if="mayConfirm" class="wb-check"><input v-model="confirmed" type="checkbox" />我已核对以上重复项，仍要发布</label>
          <p v-else class="wb-error">当前账户没有确认重复术语的权限。</p>
        </template>
        <div class="dialog-actions">
          <button class="ghost" type="button" @click="asking = false">取消</button>
          <button class="create" type="button" :disabled="needsConfirm && !confirmed" @click="publish">确认发布</button>
        </div>
      </div>
    </div>
  </div>
</template>

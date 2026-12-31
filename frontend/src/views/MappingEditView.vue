<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { onBeforeRouteLeave, useRoute, useRouter } from "vue-router";
import { APIError } from "../api";
import PageHeader from "../components/PageHeader.vue";
import { classesOf, dataError, granted, listResources, listSources, liveModels, membersOf, readStructure, termName, unknownOutcome, type Members, type Term } from "../dataApi";
import {
  defaultStem, edgeChoices, emptyMapping, fits, graphScalars, issueText, itemId, keyChoices, mappable, mappingBody, mappingKinds, readMapping,
  removeObject, scalarLabels, scalarOf, templateOf, usedResources, type FieldForm, type LinkForm, type MappingForm, type ObjectForm,
} from "../dataWorkbench";
import { returnTarget } from "../listState";
import { call, loadAccess } from "../workbench";
import { samePackage, shortName, type Json, type Package } from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const id = String(route.params.id || "");
const form = ref<MappingForm | null>(null);
const revision = ref<number>();
const allowed = ref(false);
const canCheck = ref(false);
const models = ref<{ name: string; pkg: Package }[]>([]);
const classes = ref<Term[]>([]);
const members = reactive<Record<string, Members>>({});
const resources = ref<Json[]>([]);
const shapes = reactive<Record<string, Json>>({});
const shapeErrors = reactive<Record<string, string>>({});
const fatal = ref("");
const error = ref("");
const ok = ref("");
const issues = ref<Json[]>([]);
const stale = ref(false);
const busy = ref(false);
const snapshot = ref("");

const f = computed(() => form.value!);
const graph = computed(() => f.value.kind === "PROPERTY_GRAPH");
const dirty = computed(() => Boolean(form.value) && JSON.stringify(form.value) !== snapshot.value);
const back = () => router.push(returnTarget(route.query.from, "/data/mappings"));
onBeforeRouteLeave(() => !dirty.value || window.confirm("有未保存的更改，确认离开？"));
const modelKey = (p: Package | null) => (p ? `${p.domain}/${p.model}/${p.version}` : "");
const outdated = computed(() => Boolean(f.value.b1) && !models.value.some((m) => samePackage(m.pkg, f.value.b1!)));

async function load() {
  fatal.value = error.value = ok.value = "";
  stale.value = false;
  form.value = null;
  issues.value = [];
  try {
    const access = await loadAccess();
    allowed.value = granted(access, id ? "a5.revise" : "a5.create");
    canCheck.value = granted(access, "a5.validate");
    let next = emptyMapping(route.query.kind === "PROPERTY_GRAPH" ? "PROPERTY_GRAPH" : "RELATIONAL");
    if (id) {
      const row = await call("/mappings/read", { mapping_id: id });
      revision.value = row.revision;
      next = readMapping(id, row.candidate);
    }
    const [live, sources, list] = await Promise.all([liveModels(), listSources(), listResources({ kind: next.kind === "PROPERTY_GRAPH" ? "GRAPH" : "RELATIONAL" })]);
    models.value = live;
    const byId = new Map(sources.items.map((s) => [s.source_id, s]));
    resources.value = list.items.filter((r) => byId.get(r.source_id)?.enabled).map((r) => ({ ...r, source_revision: byId.get(r.source_id)!.source_revision, source_title: byId.get(r.source_id)!.title }));
    if (!next.b1 && live.length === 1) next.b1 = live[0].pkg;
    form.value = next;
    snapshot.value = JSON.stringify(next);
    if (next.b1) {
      classes.value = await classesOf(next.b1);
      await Promise.all([...next.objects.map((o) => learn(o.iri)), learn(next.graph.start), learn(next.graph.end), ...usedResources(next).map(shape)]);
    }
  } catch (e) {
    fatal.value = dataError(e, "当前账户没有配置数据映射所需的权限。");
  }
}
onMounted(load);

async function learn(iri: string) {
  if (iri && f.value.b1 && !members[iri]) members[iri] = await membersOf(f.value.b1, iri);
}
const loadingShapes = new Map<string, Promise<void>>();
function shape(r: string) {
  if (!r || shapes[r]) return Promise.resolve();
  if (!loadingShapes.has(r)) loadingShapes.set(r, fetchShape(r).finally(() => loadingShapes.delete(r)));
  return loadingShapes.get(r)!;
}
async function fetchShape(r: string) {
  delete shapeErrors[r];
  const row = resources.value.find((x) => x.resource_id === r);
  if (!row) { shapeErrors[r] = "该数据资源不可用。"; return; }
  try { shapes[r] = await readStructure(row); } catch (e) { shapeErrors[r] = dataError(e, "当前账户没有查看该数据结构的权限。"); }
}
const guard = (work: () => Promise<unknown>) => work().catch((e) => { error.value = dataError(e); });

function setModel(k: string) {
  if ((f.value.objects.length || f.value.graph.start) && !window.confirm("更换本体模型会清空已配置的映射项，确认更换？")) return;
  f.value.b1 = models.value.find((m) => modelKey(m.pkg) === k)?.pkg || null;
  Object.assign(f.value, { objects: [], fields: [], links: [], graph: { ...emptyMapping("").graph, resource: f.value.graph.resource } });
  for (const m of Object.keys(members)) delete members[m];
  classes.value = [];
  if (f.value.b1) guard(async () => (classes.value = await classesOf(f.value.b1!)));
}

// ---------- relational ----------
const columns = (r: string): Json[] => (shapes[r]?.columns || []).filter(mappable);
const fieldsOf = (o: ObjectForm) => f.value.fields.filter((x) => x.subject === o.id);
const termsOf = (iri: string) => members[iri]?.fields || [];
const linksOf = (iri: string) => members[iri]?.links || [];
const objectOf = (oid: string) => f.value.objects.find((o) => o.id === oid);
const keysFor = (o: ObjectForm) => {
  const all = keyChoices(shapes[o.resource]);
  return o.keys.length && !all.some((k) => k.join() === o.keys.join()) ? [o.keys, ...all] : all;
};

function addObject() {
  f.value.objects.push({ id: itemId(f.value, "object"), iri: "", resource: "", keys: [], stem: "", raw: {} });
}
function setClass(o: ObjectForm, iri: string) {
  f.value.fields = f.value.fields.filter((x) => x.subject !== o.id);
  f.value.links = f.value.links.filter((l) => l.subject !== o.id && l.object !== o.id);
  o.iri = iri;
  o.stem = iri ? defaultStem(iri) : "";
  if (iri && !o.raw.item_id) o.id = itemId(f.value, iri);
  guard(() => learn(iri));
}
async function setTable(o: ObjectForm, r: string) {
  o.resource = r;
  o.keys = [];
  for (const x of fieldsOf(o)) x.column = "";
  f.value.links = f.value.links.filter((l) => l.subject !== o.id && l.object !== o.id);
  await shape(r);
  if (o.resource === r) o.keys = [...(keyChoices(shapes[r])[0] || [])];
}
function setKeys(o: ObjectForm, v: string) {
  o.keys = v ? v.split(",") : [];
  f.value.links = f.value.links.filter((l) => l.subject !== o.id && l.object !== o.id);
}
const freeTerms = (o: ObjectForm, x?: FieldForm) => termsOf(o.iri).filter((t) => t.iri === x?.iri || !fieldsOf(o).some((y) => y.iri === t.iri));
function addField(o: ObjectForm, t?: Term, column = "") {
  f.value.fields.push({ id: itemId(f.value, t?.iri || "field"), subject: o.id, iri: t?.iri || "", column, datatype: t?.datatype || "", raw: {} });
}
function setField(o: ObjectForm, x: FieldForm, iri: string) {
  const t = termsOf(o.iri).find((y) => y.iri === iri);
  x.iri = iri;
  x.datatype = t?.datatype || "";
  if (iri && !x.raw.item_id) x.id = itemId(f.value, iri);
  const cols = columns(o.resource).filter((c) => fits(x.datatype, c));
  if (!cols.some((c) => c.name === x.column)) x.column = t ? guess(t, cols) : "";
}
const guess = (t: Term, cols: Json[]) => cols.find((c) => fits(t.datatype || "", c) && (c.name.toLowerCase() === shortName(t.iri).toLowerCase() || (c.comment && c.comment === t.name)))?.name || "";
function autoMatch(o: ObjectForm) {
  let n = 0;
  for (const t of freeTerms(o)) {
    const col = guess(t, columns(o.resource));
    if (col) { addField(o, t, col); n++; }
  }
  error.value = n ? "" : "没有找到名称或注释相同的数据列，请手动添加。";
  ok.value = n ? `已自动匹配 ${n} 个属性。` : "";
}

const linkChoices = computed(() => f.value.objects.flatMap((s) => linksOf(s.iri).flatMap((t) =>
  f.value.objects.filter((o) => o.iri === t.target && o.keys.length && s.keys.length).map((o) => ({ key: JSON.stringify([s.id, t.iri, o.id]), s, o, t })))));
function addLink() {
  f.value.links.push({ id: itemId(f.value, "link"), subject: "", object: "", iri: "", via: "", from: [], to: [], raw: {} });
}
function setLink(l: LinkForm, k: string) {
  const hit = linkChoices.value.find((x) => x.key === k);
  Object.assign(l, { subject: hit?.s.id || "", iri: hit?.t.iri || "", object: hit?.o.id || "" });
  if (hit) {
    if (!l.raw.item_id) l.id = itemId(f.value, hit.t.iri);
    setVia(l, hit.s.resource);
  }
}
function setVia(l: LinkForm, via: string) {
  const side = (o?: ObjectForm) => (o ? o.keys.map((k) => (o.resource === via ? k : "")) : []);
  Object.assign(l, { via, from: side(objectOf(l.subject)), to: side(objectOf(l.object)) });
  shape(via);
}
const linkKey = (l: LinkForm) => (l.iri ? JSON.stringify([l.subject, l.iri, l.object]) : "");

// ---------- graph ----------
const g = computed(() => f.value.graph);
const manifest = computed(() => shapes[g.value.resource]);
const edges = computed(() => edgeChoices(manifest.value));
const edge = computed(() => edges.value.find((e) => e.key === g.value.edge));
const owners: Record<string, string> = { START: "起点", END: "终点", EDGE: "关系" };
function setGraph(r: string) { Object.assign(g.value, { resource: r, edge: "", fields: [] }); shape(r); }
function setStart(iri: string) { Object.assign(g.value, { start: iri, predicate: "", end: "", fields: [] }); guard(() => learn(iri)); }
function setPredicate(k: string) {
  const [predicate, end] = k ? JSON.parse(k) : ["", ""];
  Object.assign(g.value, { predicate, end, fields: [] });
  guard(() => learn(end));
}
function graphProps(owner: string): string[] {
  if (!edge.value) return [];
  if (owner === "EDGE") return edge.value.properties;
  const n = manifest.value.nodes.find((x: Json) => x.label === (owner === "START" ? edge.value!.start : edge.value!.end));
  return n ? n.properties.filter((p: string) => !n.keys.includes(p)) : [];
}
const graphTerms = (owner: string) => termsOf(owner === "START" ? g.value.start : g.value.end).filter((t) => !t.datatype || graphScalars.includes(t.datatype));
function setGraphTerm(x: Json, iri: string) {
  x.iri = iri;
  x.datatype = graphTerms(x.owner).find((t) => t.iri === iri)?.datatype || x.datatype;
}

// ---------- submit ----------
function where(item?: string | null) {
  if (!item) return "";
  const hit = [...f.value.objects, ...f.value.fields, ...f.value.links].find((x) => x.id === item);
  if (hit) return termName(hit.iri) + "：";
  const fixed: Record<string, string> = { START: "起点", END: "终点", predicate: "业务关系", relationship: "图关系" };
  const n = /^field\.(\d+)$/.exec(item);
  return (fixed[item] || (n ? `第 ${Number(n[1]) + 1} 个图属性` : item)) + "：";
}
async function run(save: boolean) {
  if (busy.value) return;
  error.value = ok.value = "";
  issues.value = [];
  stale.value = false;
  busy.value = true;
  try {
    await Promise.all(usedResources(f.value).map(shape));
    await new Promise((done) => setTimeout(done));
    const body = mappingBody(f.value, shapes, revision.value);
    if (canCheck.value) {
      const out = await call("/mappings/check", body);
      if (!out.valid) { issues.value = out.issues; error.value = `检查发现 ${out.issues.length} 个问题。`; return; }
      if (!save) { ok.value = "检查通过。"; return; }
    }
    let out: Json;
    try { out = await call("/mappings/save", body); } catch (e) {
      if (unknownOutcome(e)) throw new Error("暂时无法确认保存结果。请先返回列表核对，避免重复提交。");
      throw e;
    }
    snapshot.value = JSON.stringify(f.value);
    const path = `/data/mappings/${encodeURIComponent(out.mapping_id)}`;
    const from = returnTarget(route.query.from, "/data/mappings");
    await router.replace({ path, query: { from: from.split("?")[0] === path ? "/data/mappings" : from } });
  } catch (e) {
    error.value = dataError(e, "当前账户没有保存该映射的权限。");
    if (e instanceof APIError) { issues.value = e.issues; stale.value = Boolean(id) && e.code === "REVISION_CONFLICT"; }
  } finally { busy.value = false; }
}
const val = (e: Event) => (e.target as HTMLSelectElement).value;
const resLabel = (r: Json) => `${r.title} · ${r.source_title}`;
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回" :title="(id ? '编辑' : '新建') + (form ? mappingKinds[form.kind] : '数据映射')" @back="back" />
    <div class="form-body">
      <p v-if="fatal" class="error">{{ fatal }}　<button class="text-link" type="button" @click="load">重试</button></p>
      <p v-else-if="!form" class="notice">正在读取。</p>
      <template v-else>
        <p v-if="!allowed" class="warn">当前账户没有修改数据映射的权限。</p>
        <p v-else-if="id" class="version-line">基于 v{{ revision }} 修订。保存后生成新版本，发布前原版本继续有效。</p>
        <p v-if="outdated" class="warn">该映射引用的本体模型版本已不是当前生效版本，发布前需要改用生效版本。</p>
        <p v-if="!models.length" class="warn">没有已生效的本体模型。</p>
        <fieldset class="wb-fieldset" :disabled="!allowed || busy">
          <section class="sheet">
            <h2>基本信息</h2>
            <div class="pair">
              <label class="field">映射名称 <em>*</em><input v-model="f.name" maxlength="160" /></label>
              <label class="field">标识 <em>*</em><input v-model="f.id" maxlength="64" :disabled="Boolean(id)" /></label>
              <label class="field span-2">本体模型 <em>*</em>
                <select :value="modelKey(f.b1)" @change="setModel(val($event)); ($event.target as HTMLSelectElement).value = modelKey(f.b1)">
                  <option value="">请选择本体模型</option>
                  <option v-if="outdated" :value="modelKey(f.b1)">{{ f.b1!.model }} · {{ f.b1!.version }}</option>
                  <option v-for="m in models" :key="modelKey(m.pkg)" :value="modelKey(m.pkg)">{{ m.name }} · {{ m.pkg.version }}（{{ m.pkg.domain }}）</option>
                </select>
              </label>
            </div>
            <label class="field">说明（选填）<textarea v-model="f.description" class="wb-short" maxlength="2000" /></label>
          </section>

          <template v-if="f.b1 && !graph">
            <section v-for="(o, n) in f.objects" :key="n" class="sheet" :aria-label="`业务对象 ${n + 1}`">
              <div class="wb-row wb-tools"><h2 class="wb-grow">{{ o.iri ? termName(o.iri) : `业务对象 ${n + 1}` }}</h2><button class="text-link wb-danger" type="button" @click="removeObject(f, o.id)">移除对象</button></div>
              <div class="pair">
                <label class="field">语义对象 <em>*</em>
                  <select :value="o.iri" @change="setClass(o, val($event))"><option value="">请选择</option><option v-for="t in classes" :key="t.iri" :value="t.iri">{{ t.name }}</option></select>
                </label>
                <label class="field">数据表 <em>*</em>
                  <select :value="o.resource" @change="setTable(o, val($event))"><option value="">请选择</option><option v-for="r in resources" :key="r.resource_id" :value="r.resource_id">{{ resLabel(r) }}</option></select>
                  <p v-if="shapeErrors[o.resource]" class="wb-error">{{ shapeErrors[o.resource] }}</p>
                </label>
                <label class="field">标识列 <em>*</em>
                  <select :value="o.keys.join(',')" :disabled="!shapes[o.resource]" @change="setKeys(o, val($event))"><option value="">请选择</option><option v-for="k in keysFor(o)" :key="k.join()" :value="k.join(',')">{{ k.join("、") }}</option></select>
                  <small v-if="shapes[o.resource] && !keysFor(o).length">该表没有可用的非空主键或唯一键。</small>
                </label>
                <label class="field">标识前缀 <em>*</em><input v-model.trim="o.stem" maxlength="400" /><small v-if="o.stem && o.keys.length">{{ templateOf(o.stem, o.keys) }}</small></label>
              </div>
              <template v-if="o.iri && shapes[o.resource]">
                <div class="wb-row wb-tools"><span class="wb-label wb-grow">属性映射</span>
                  <button class="wb-btn" type="button" @click="autoMatch(o)">按名称匹配</button>
                  <button class="wb-btn" type="button" :disabled="!freeTerms(o).length" @click="addField(o)">添加属性</button>
                </div>
                <p v-if="members[o.iri] && !termsOf(o.iri).length" class="wb-note">该对象在本体中没有可映射的属性。</p>
                <div v-for="(x, i) in fieldsOf(o)" :key="i" class="wb-row wb-tools">
                  <select class="wb-input wb-grow" aria-label="业务属性" :value="x.iri" @change="setField(o, x, val($event))">
                    <option value="">选择业务属性</option>
                    <option v-if="x.iri && !termsOf(o.iri).some((t) => t.iri === x.iri)" :value="x.iri">{{ termName(x.iri) }}</option>
                    <option v-for="t in freeTerms(o, x)" :key="t.iri" :value="t.iri">{{ t.name }}{{ t.datatype ? ` · ${scalarLabels[t.datatype]}` : "" }}</option>
                  </select>
                  <span>←</span>
                  <select v-model="x.column" class="wb-input wb-grow" aria-label="数据列">
                    <option value="">选择数据列</option>
                    <option v-for="c in columns(o.resource).filter((c) => fits(x.datatype, c) || c.name === x.column)" :key="c.name" :value="c.name">{{ c.name }}{{ c.comment ? ` · ${c.comment}` : "" }}（{{ c.column_type || scalarOf(c) }}）</option>
                  </select>
                  <button class="text-link wb-danger" type="button" @click="f.fields.splice(f.fields.indexOf(x), 1)">移除</button>
                </div>
              </template>
            </section>
            <section class="sheet">
              <div class="wb-row"><button class="wb-btn" type="button" @click="addObject">添加业务对象</button><span v-if="!resources.length" class="wb-note">没有可用的数据表，请先在数据管理中登记。</span></div>
            </section>
            <section v-if="linkChoices.length || f.links.length" class="sheet">
              <div class="wb-row wb-tools"><h2 class="wb-grow">关系映射 <small>跨表关联需要数据库外键</small></h2><button class="wb-btn" type="button" :disabled="!linkChoices.length" @click="addLink">添加关系</button></div>
              <div v-for="(l, i) in f.links" :key="i" class="wb-group">
                <div class="wb-row">
                  <select class="wb-input wb-grow" aria-label="业务关系" :value="linkKey(l)" @change="setLink(l, val($event))">
                    <option value="">选择业务关系</option>
                    <option v-if="l.iri && !linkChoices.some((x) => x.key === linkKey(l))" :value="linkKey(l)">{{ termName(l.iri) }}</option>
                    <option v-for="x in linkChoices" :key="x.key" :value="x.key">{{ termName(x.s.iri) }} —{{ x.t.name }}→ {{ termName(x.o.iri) }}</option>
                  </select>
                  <select v-if="l.iri" class="wb-input wb-grow" aria-label="关联表" :value="l.via" @change="setVia(l, val($event))"><option v-for="r in resources" :key="r.resource_id" :value="r.resource_id">关联表：{{ r.title }}</option></select>
                  <button class="text-link wb-danger" type="button" @click="f.links.splice(i, 1)">移除</button>
                </div>
                <p v-if="shapeErrors[l.via]" class="wb-error">{{ shapeErrors[l.via] }}</p>
                <div v-for="side in (['from', 'to'] as const)" :key="side" class="wb-row wb-gap" v-show="l.iri">
                  <span class="wb-label">{{ side === "from" ? "起点列" : "终点列" }}</span>
                  <label v-for="(_, k) in l[side]" :key="k" class="wb-inline">{{ objectOf(side === "from" ? l.subject : l.object)?.keys[k] }} =
                    <select v-model="l[side][k]" class="wb-input"><option value="">选择列</option><option v-for="c in columns(l.via)" :key="c.name" :value="c.name">{{ c.name }}</option></select>
                  </label>
                </div>
              </div>
            </section>
          </template>

          <section v-if="f.b1 && graph" class="sheet">
            <h2>图关系</h2>
            <div class="pair">
              <label class="field span-2">图数据 <em>*</em>
                <select :value="g.resource" @change="setGraph(val($event))"><option value="">{{ resources.length ? "请选择" : "没有可用的图数据" }}</option><option v-for="r in resources" :key="r.resource_id" :value="r.resource_id">{{ resLabel(r) }}</option></select>
                <p v-if="shapeErrors[g.resource]" class="wb-error">{{ shapeErrors[g.resource] }}</p>
              </label>
              <label class="field">起点对象 <em>*</em><select :value="g.start" @change="setStart(val($event))"><option value="">请选择</option><option v-for="t in classes" :key="t.iri" :value="t.iri">{{ t.name }}</option></select></label>
              <label class="field">业务关系 <em>*</em>
                <select :value="g.predicate ? JSON.stringify([g.predicate, g.end]) : ''" :disabled="!g.start" @change="setPredicate(val($event))">
                  <option value="">{{ g.start && members[g.start] && !linksOf(g.start).length ? "该对象没有发出的关系" : "请选择" }}</option>
                  <option v-for="t in linksOf(g.start)" :key="t.iri + t.target" :value="JSON.stringify([t.iri, t.target])">{{ t.name }} → {{ termName(t.target!) }}</option>
                </select>
              </label>
              <label class="field span-2">对应的图关系 <em>*</em>
                <select v-model="g.edge" :disabled="!manifest" @change="g.fields = []"><option value="">请选择</option><option v-for="e in edges" :key="e.key" :value="e.key">{{ e.label }}</option></select>
              </label>
            </div>
            <template v-if="edge && g.predicate">
              <div class="wb-row wb-tools"><span class="wb-label wb-grow">图属性（选填）</span><button class="wb-btn" type="button" @click="g.fields.push({ owner: 'START', name: '', iri: '', datatype: 'string' })">添加属性</button></div>
              <div v-for="(x, i) in g.fields" :key="i" class="wb-row wb-tools">
                <select v-model="x.owner" class="wb-input" aria-label="所属" @change="Object.assign(x, { name: '', iri: '' })"><option v-for="(label, k) in owners" :key="k" :value="k">{{ label }}</option></select>
                <select v-model="x.name" class="wb-input wb-grow" aria-label="图属性"><option value="">选择图属性</option><option v-for="p in graphProps(x.owner)" :key="p">{{ p }}</option></select>
                <select v-if="x.owner !== 'EDGE'" class="wb-input wb-grow" aria-label="业务属性" :value="x.iri" @change="setGraphTerm(x, val($event))"><option value="">选择业务属性</option><option v-for="t in graphTerms(x.owner)" :key="t.iri" :value="t.iri">{{ t.name }}</option></select>
                <select v-model="x.datatype" class="wb-input" aria-label="类型"><option v-for="t in graphScalars" :key="t" :value="t">{{ scalarLabels[t] }}</option></select>
                <button class="text-link wb-danger" type="button" @click="g.fields.splice(i, 1)">移除</button>
              </div>
            </template>
          </section>
        </fieldset>
        <section v-if="issues.length" class="sheet wb-issues" aria-label="待处理项"><h2>待处理项</h2><ul><li v-for="(i, n) in issues" :key="n">{{ where(i.item_id) }}{{ issueText(i.code) }}</li></ul></section>
      </template>
    </div>
    <div v-if="error || ok" class="wb-flash" role="status" :class="{ bad: error }">{{ error || ok }}
      <button v-if="stale" class="text-link" type="button" @click="load">放弃修改并重新读取</button>
      <button v-else-if="issues.length" class="text-link" type="button" @click="($event.target as HTMLElement).closest('.form-page')?.querySelector('.wb-issues')?.scrollIntoView({ behavior: 'smooth' })">查看问题</button>
    </div>
    <footer v-if="form && !fatal" class="form-foot">
      <span class="owner-text">保存后可在详情页发布。</span>
      <span class="spacer"></span>
      <button class="ghost" type="button" @click="back">取消</button>
      <button v-if="allowed && canCheck" class="ghost" type="button" :disabled="busy" @click="run(false)">检查</button>
      <button v-if="allowed" class="create" type="button" :disabled="busy || (Boolean(id) && !dirty)" @click="run(true)">保存</button>
    </footer>
  </div>
</template>

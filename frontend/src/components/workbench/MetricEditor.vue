<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import FieldPicker from "./FieldPicker.vue";
import FilterEditor from "./FilterEditor.vue";
import SubjectPicker from "./SubjectPicker.vue";
import { call, explain, fieldsOf, isDenied, nameOf, publishedMappings, type MappingChoice } from "../../workbench";
import {
  aggregates, emptyClause, emptyResult, expectsOperand, fieldPath, formulaTerms, mathLabels, mergeLabels, modeLabels, nextTermId,
  pathKey, pathLabel, refKey, sameRef, specs, type FieldPath, type Json, type MetricForm, type Piece, type Ref,
} from "../../workbenchDraft";

const props = defineProps<{ form: MetricForm; domains: string[]; locked: boolean }>();
const f = computed(() => props.form);
const dims = ref<Json[]>([]);
const mappings = ref<MappingChoice[]>([]);
const mappingNote = ref("");
const columns = ref<Json[]>([]);
const terms = computed(() => formulaTerms(f.value.pieces));
const wantsOperand = computed(() => expectsOperand(f.value.pieces));
const openParens = computed(() => f.value.pieces.reduce((n, p) => n + (p.t === "(" ? 1 : p.t === ")" ? -1 : 0), 0));

function add(piece: Piece) {
  f.value.pieces.push(piece);
}
function addTerm(op: string) {
  add({ t: "term", term: { id: nextTermId(f.value.pieces), op, where: emptyClause(), extra: {} } });
}
const counting = (op: string) => op === "COUNT" || op === "COUNT_DISTINCT";

function setSubject(subject: Ref | undefined) {
  if (sameRef(subject, f.value.subject)) return;
  Object.assign(f.value, { subject, pieces: [], where: emptyClause(), dimensions: [], date_field: undefined, mappings: [], result: emptyResult(), date_policy: "UNSET" });
}
function setDomain(domain: string) {
  f.value.domain = domain;
  setSubject(undefined);
}

watch(() => refKey(f.value.subject), async () => {
  const subject = f.value.subject;
  dims.value = [];
  mappings.value = [];
  mappingNote.value = "";
  if (!subject) return;
  fieldsOf(specs.metrics, subject, "dimension").then((items) => {
    if (!sameRef(subject, f.value.subject)) return;
    dims.value = items.filter((i) => i.field && i.valid);
    const types = new Map(items.filter((i) => i.field).map((i) => [refKey(i.field), i.datatype]));
    for (const clause of [f.value.where, ...terms.value.map((t) => t.where)]) {
      for (const item of clause.items) item.datatype ||= types.get(refKey(item.field?.field)) || "";
    }
  }).catch(() => undefined);
  mappingNote.value = "正在读取数据映射…";
  try {
    const found = await publishedMappings(subject);
    if (!sameRef(subject, f.value.subject)) return;
    mappings.value = found;
    mappingNote.value = found.length ? "" : "该模型版本下没有已发布的数据映射。可先保存，发布前需补选映射。";
  } catch (e) {
    mappingNote.value = isDenied(e) ? "当前账户没有查看数据映射的权限。" : explain(e);
  }
}, { immediate: true });

const hasDim = (path: FieldPath) => f.value.dimensions.some((d) => pathKey(d) === pathKey(path));
function toggleDim(path: FieldPath) {
  f.value.dimensions = hasDim(path) ? f.value.dimensions.filter((d) => pathKey(d) !== pathKey(path)) : [...f.value.dimensions, path];
}
const otherDims = computed(() => f.value.dimensions.filter((d) => !dims.value.some((i) => pathKey(fieldPath(i.field)) === pathKey(d))));

const mapKey = (m?: Json) => (m ? `${m.mapping_id}@${m.revision}#${m.generation}` : "");
const chosen = computed(() => mappings.value.find((m) => mapKey(m.ref) === mapKey(f.value.mode === "RESULT" ? f.value.result.mapping : f.value.mappings[0])));
const current = computed<Json | undefined>(() => (f.value.mode === "RESULT" ? f.value.result.mapping : f.value.mappings[0]));

function setMapping(key: string) {
  const hit = mappings.value.find((m) => mapKey(m.ref) === key);
  if (f.value.mode === "FACTS") f.value.mappings = hit ? [hit.ref] : [];
  else {
    f.value.result = { ...emptyResult(), mapping: hit?.ref };
    const list = hit?.candidate.resources || [];
    if (list.length === 1) setResource(list[0].resource_id);
  }
}

const usage = computed(() => {
  const items: Json[] = chosen.value?.candidate.items || [];
  const rows: [string, FieldPath | undefined][] = [
    ...terms.value.map((t): [string, FieldPath | undefined] => [`${t.op}（${t.id}）`, t.field]),
    ...[...f.value.where.items, ...terms.value.flatMap((t) => t.where.items)].map((i): [string, FieldPath | undefined] => ["筛选", i.field]),
    ...f.value.dimensions.map((d, i): [string, FieldPath | undefined] => [`维度 ${i + 1}`, d]),
    ...(f.value.date_policy === "FIELD" ? [["统计日期", f.value.date_field] as [string, FieldPath | undefined]] : []),
  ];
  return rows.filter(([, p]) => p).map(([use, p]) => {
    const steps = p!.steps || [];
    const owner = steps.length ? steps[steps.length - 1].target : f.value.subject;
    const cls = items.filter((i) => i.kind === "CLASS" && i.iri === owner?.iri);
    const col = items.find((i) => i.kind === "DATA_PROPERTY" && i.iri === p!.field?.iri && cls.some((c) => c.item_id === i.subject));
    const table = cls.find((c) => c.item_id === col?.subject)?.resource_id;
    return { use, name: pathLabel(p, nameOf), column: col ? `${table}.${col.column}` : "" };
  });
});

// RESULT mode
const r = computed(() => f.value.result);
const resourceClass = computed<Json | undefined>(() => chosen.value?.candidate.items.find((i: Json) => i.kind === "CLASS" && i.resource_id === r.value.resource?.resource_id));
const usable = computed(() => {
  if (!resourceClass.value) return columns.value;
  const allowed = new Set<string>([...resourceClass.value.keys, ...chosen.value!.candidate.items.filter((i: Json) => i.kind === "DATA_PROPERTY" && i.subject === resourceClass.value!.item_id).map((i: Json) => i.column)]);
  return columns.value.filter((c) => allowed.has(c.name));
});
const numeric = computed(() => usable.value.filter((c) => /int|decimal|numeric|float|double|real/.test(c.data_type)));
const dates = computed(() => usable.value.filter((c) => /date|timestamp/.test(c.data_type)));
const others = computed(() => usable.value.filter((c) => c.name !== r.value.measure));

async function loadColumns() {
  columns.value = [];
  const res = r.value.resource;
  if (!res) return null;
  try {
    const shape = await call("/resources/resources/structure", res);
    columns.value = shape.columns || [];
    return shape;
  } catch (e) {
    mappingNote.value = explain(e);
    return null;
  }
}
async function setResource(id: string) {
  const hit = chosen.value;
  const res = hit?.candidate.resources.find((x: Json) => x.resource_id === id);
  f.value.result = { ...emptyResult(), mapping: hit?.ref };
  if (!res) return;
  const key = { source_id: res.source_id, source_revision: res.source_revision, resource_id: res.resource_id, resource_revision: res.revision };
  try {
    const shape = await call("/resources/resources/structure", key);
    columns.value = shape.columns || [];
    f.value.result.resource = { ...key, digest: shape.digest };
    f.value.result.row_key = [...(resourceClass.value?.keys || [])];
  } catch (e) {
    mappingNote.value = explain(e);
  }
}
onMounted(loadColumns);
</script>

<template>
  <section class="sheet">
    <h2>指标定义</h2>
    <div class="pair">
      <label class="field">资产名称 <em>*</em><input v-model="f.name" maxlength="160" placeholder="请输入指标名称" /></label>
      <label class="field">业务域 <em>*</em>
        <select :value="f.domain" :disabled="locked" @change="setDomain(($event.target as HTMLSelectElement).value)">
          <option value="">请选择业务域</option><option v-for="d in domains" :key="d" :value="d">{{ d }}</option>
        </select>
      </label>
      <SubjectPicker :spec="specs.metrics" :domain="f.domain" label="统计主体" :model-value="f.subject" @update:model-value="setSubject" />
      <label class="field">指标值来源 <em>*</em>
        <select v-model="f.mode" @change="f.date_policy = 'UNSET'"><option v-for="(label, mode) in modeLabels" :key="mode" :value="mode">{{ label }}</option></select>
      </label>
    </div>
    <label class="field">指标说明（选填）<textarea v-model="f.definition" class="wb-short" maxlength="2000" placeholder="说明这个指标衡量什么" /></label>
    <div class="triple">
      <label class="field">数值类型<select v-model="f.output"><option value="decimal">小数</option><option value="integer">整数</option></select></label>
      <label class="field">单位 <em>*</em><input v-model="f.unit" maxlength="160" placeholder="如 件、元、%" /></label>
      <label v-if="f.output === 'decimal'" class="field">小数位数 <em>*</em><input v-model="f.scale" type="number" min="0" max="12" /></label>
    </div>
  </section>

  <p v-if="!f.subject" class="notice">请先选择统计主体，再配置计算定义和数据映射。</p>
  <template v-else-if="f.mode === 'FACTS'">
    <section class="sheet">
      <h2>明细计算</h2>
      <div class="wb-label">计算定义 <em>*</em></div>
      <div class="wb-row wb-tools">
        <button v-for="op in aggregates" :key="op" class="wb-btn" type="button" :disabled="!wantsOperand" @click="addTerm(op)">{{ op.replace("_", " ") }}</button>
        <button class="wb-btn" type="button" :disabled="!wantsOperand" @click="add({ t: 'num', value: '' })">常数</button>
        <button v-for="(label, op) in mathLabels" :key="op" class="wb-btn" type="button" :disabled="wantsOperand" @click="add({ t: 'op', op })">{{ label }}</button>
        <button class="wb-btn" type="button" :disabled="!wantsOperand" @click="add({ t: '(' })">(</button>
        <button class="wb-btn" type="button" :disabled="wantsOperand || !openParens" @click="add({ t: ')' })">)</button>
        <button class="wb-btn" type="button" :disabled="!f.pieces.length" @click="f.pieces.pop()">⌫ 撤销</button>
      </div>
      <div class="wb-formula" aria-label="计算定义">
        <span v-if="!f.pieces.length" class="placeholder">选择上方函数开始，再为函数选择属性。</span>
        <template v-for="(p, i) in f.pieces" :key="i">
          <span v-if="p.t === 'term'" class="wb-term">
            <small>{{ p.term.id }}</small>
            <select v-model="p.term.op" class="wb-input" aria-label="聚合函数" @change="!counting(p.term.op) && (p.term.field = undefined)">
              <option v-for="op in aggregates" :key="op" :value="op">{{ op.replace("_", " ") }}</option>
            </select>(
            <FieldPicker :spec="specs.metrics" :subject="f.subject" :position="counting(p.term.op) ? 'dimension' : 'measure'" :model-value="p.term.field" @pick="(path) => (p.term.field = path)" />)
          </span>
          <input v-else-if="p.t === 'num'" v-model="p.value" class="wb-input wb-num" aria-label="常数" placeholder="常数" />
          <select v-else-if="p.t === 'op'" v-model="p.op" class="wb-input" aria-label="运算符"><option v-for="(label, op) in mathLabels" :key="op" :value="op">{{ label }}</option></select>
          <b v-else>{{ p.t }}</b>
        </template>
      </div>
      <details v-for="t in terms" :key="t.id" class="wb-more" :open="t.where.items.length > 0 || Boolean(t.where.kept)">
        <summary>计算项筛选 · 仅作用于 {{ t.id }} {{ t.op }}({{ t.field ? pathLabel(t.field, nameOf) : "…" }})</summary>
        <FilterEditor :clause="t.where" :subject="f.subject" />
      </details>
      <div class="wb-label wb-gap">整体计算条件（选填）</div>
      <FilterEditor :clause="f.where" :subject="f.subject" />
    </section>

    <section class="sheet">
      <h2>分析方式</h2>
      <div class="wb-label">可分析维度 <small>已选 {{ f.dimensions.length }}，可多选或留空。查询时再决定分组。</small></div>
      <div class="wb-checks">
        <label v-for="d in dims" :key="refKey(d.field)"><input type="checkbox" :checked="hasDim(fieldPath(d.field))" @change="toggleDim(fieldPath(d.field))" />{{ d.name }}</label>
        <label v-for="d in otherDims" :key="pathKey(d)"><input type="checkbox" checked @change="toggleDim(d)" />{{ pathLabel(d, nameOf) }}</label>
      </div>
      <FieldPicker :spec="specs.metrics" :subject="f.subject" position="dimension" label="选择关联维度" @pick="(p) => !hasDim(p) && f.dimensions.push(p)" />
      <div class="pair wb-gap">
        <label class="field">统计日期选择 <em>*</em>
          <select v-model="f.date_policy"><option value="UNSET">暂不指定</option><option value="NONE">不限定默认日期</option><option value="FIELD">按日期属性统计</option></select>
        </label>
        <div v-if="f.date_policy === 'FIELD'" class="field">日期属性 <em>*</em>
          <div class="wb-full"><FieldPicker :spec="specs.metrics" :subject="f.subject" position="time" :types="['date']" label="选择日期属性" :model-value="f.date_field" @pick="(p) => (f.date_field = p)" /></div>
        </div>
        <div class="field">缺值处理<p class="locked-value">保留未知</p></div>
      </div>
    </section>
  </template>

  <section v-if="f.subject" class="sheet">
    <h2>{{ f.mode === "FACTS" ? "数据映射" : "结果来源" }}</h2>
    <label class="field">已发布的数据映射 <em>*</em>
      <select :value="mapKey(current)" @change="setMapping(($event.target as HTMLSelectElement).value)">
        <option value="">请选择数据映射</option>
        <option v-if="current && !chosen" :value="mapKey(current)">{{ current.mapping_id }} · v{{ current.revision }}</option>
        <option v-for="m in mappings" :key="mapKey(m.ref)" :value="mapKey(m.ref)">{{ m.name }}（{{ m.ref.mapping_id }}）· v{{ m.ref.revision }}</option>
      </select>
    </label>
    <p v-if="mappingNote" class="wb-note">{{ mappingNote }}</p>
    <table v-if="f.mode === 'FACTS' && chosen && usage.length" class="table wb-table">
      <thead><tr><th>用途</th><th>业务属性</th><th>数据字段</th></tr></thead>
      <tbody><tr v-for="(row, i) in usage" :key="i"><td>{{ row.use }}</td><td>{{ row.name }}</td><td :class="{ 'wb-danger': !row.column }">{{ row.column || "未映射" }}</td></tr></tbody>
    </table>

    <template v-if="f.mode === 'RESULT'">
      <label v-if="chosen" class="field">数据表或视图 <em>*</em>
        <select :value="r.resource?.resource_id || ''" @change="setResource(($event.target as HTMLSelectElement).value)">
          <option value="">请选择结构化资源</option>
          <option v-for="x in chosen.candidate.resources" :key="x.resource_id" :value="x.resource_id">{{ x.resource_id }} · v{{ x.revision }}</option>
        </select>
      </label>
      <template v-if="r.resource">
        <div class="pair">
          <label class="field">度量字段 <em>*</em>
            <select v-model="r.measure"><option value="">请选择</option><option v-for="c in numeric" :key="c.name" :value="c.name">{{ c.name }} {{ c.comment }}</option></select>
          </label>
          <label class="field">结果批次 <em>*</em><input v-model="r.batch" maxlength="160" /></label>
        </div>
        <div class="wb-label">行键 <small>{{ r.row_key.join("、") || "—" }}</small></div>
        <div class="wb-label">结果粒度 <em>*</em></div>
        <div class="wb-checks"><label v-for="c in others" :key="c.name"><input v-model="r.grain" type="checkbox" :value="c.name" />{{ c.name }}</label></div>
        <div class="wb-label">可分析维度</div>
        <div class="wb-checks"><label v-for="c in others" :key="c.name"><input v-model="r.dimensions" type="checkbox" :value="c.name" />{{ c.name }}</label></div>
        <label class="wb-check"><input v-model="r.confirmed" type="checkbox" />已确认该度量支持的维度</label>
        <div class="triple wb-gap">
          <label class="field">统计日期选择 <em>*</em>
            <select v-model="f.date_policy"><option value="UNSET">暂不指定</option><option value="NONE">不限定默认日期</option><option value="FIELD">按日期字段统计</option></select>
          </label>
          <template v-if="f.date_policy === 'FIELD'">
            <label class="field">日期字段 <em>*</em><select v-model="r.date_column"><option value="">请选择</option><option v-for="c in dates" :key="c.name" :value="c.name">{{ c.name }}</option></select></label>
            <label class="field">时间角色 <em>*</em><input v-model="r.time_role" maxlength="160" /></label>
          </template>
        </div>
        <div class="triple">
          <label class="field">合并策略<select v-model="r.merge"><option v-for="(label, k) in mergeLabels" :key="k" :value="k">{{ label }}</option></select></label>
          <template v-if="r.merge === 'RATIO' || r.merge === 'WEIGHTED_AVG'">
            <label class="field">分子字段<select v-model="r.numerator"><option value="">请选择</option><option v-for="c in numeric" :key="c.name" :value="c.name">{{ c.name }}</option></select></label>
            <label class="field">分母字段<select v-model="r.denominator"><option value="">请选择</option><option v-for="c in numeric" :key="c.name" :value="c.name">{{ c.name }}</option></select></label>
          </template>
        </div>
      </template>
    </template>
  </section>
</template>

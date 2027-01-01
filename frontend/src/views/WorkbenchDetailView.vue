<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { accessNotice } from "../api";
import PageHeader from "../components/PageHeader.vue";
import { returnTarget } from "../listState";
import { kindLabels, lifecycleLabel } from "../nav";
import { explain, findFormal, latest, learnNames, metricView, nameOf, readRecord, refLabel, versionsOf } from "../workbench";
import {
  baseFromQuery, baseQuery, can, combinationText, constraintLabels, filterText, formulaText, mergeLabels, metricSlots, modeLabels,
  necessityLabels, pathLabel, readKnowledge, refKey, refKind, refType, refVersion, sectionGroups, sectionLabels, specs, typeLabels,
  type Json, type Ref,
} from "../workbenchDraft";

const route = useRoute();
const router = useRouter();
const kind = String(route.params.kind);
const spec = specs[kind];
const view = ref<Json | null>(null);
const versions = ref<Json[]>([]);
const archived = ref<Json | null>(null);
const error = ref("");
const note = ref("");
const history = ref(false);
const slotNames = reactive<Record<string, string>>({});
let seq = 0;

const id = computed(() => String(route.params.id));
const f = computed<Json>(() => view.value?.form || view.value || {});
const src = computed<Json>(() => f.value.source || {});
const knowledge = computed(() => (view.value && spec.group === "knowledge" ? readKnowledge(view.value) : null));
const from = computed(() => returnTarget(route.query.from, "/assets/" + kind));
const shown = (path: Json) => pathLabel(path, nameOf);
const show = (r?: Ref) => (r ? refLabel(r) : "—");
const termFilters = (node: Json | undefined, out: Json[] = []): Json[] => {
  if (!node) return out;
  if (node.where) out.push(node);
  termFilters(node.left, out);
  termFilters(node.right, out);
  return out;
};
const filtered = computed(() => termFilters(src.value.expression));
const bindings = computed(() => {
  const out: { ref: Ref; map: Record<string, string> }[] = [];
  const seen = new Set<string>();
  const walk = (node: any) => {
    if (!node || typeof node !== "object") return;
    if (node.reference && node.bindings && Object.keys(node.bindings).length) {
      const key = refKey(node.reference) + JSON.stringify(node.bindings);
      if (!seen.has(key)) out.push({ ref: node.reference, map: node.bindings });
      seen.add(key);
    }
    Object.values(node).forEach(walk);
  };
  walk([f.value.applies, f.value.groups]);
  return out;
});
const inputName = (name: string) => (f.value.inputs || []).find((i: Json) => i.name === name)?.purpose || name;
const refOf = (rid?: string) => knowledge.value?.references.find((r) => r.ref_id === rid);
const legacy = computed(() => Boolean(view.value?.original) && (spec.group === "metrics" ? !f.value.source : view.value?.check_status === "REVIEW_REQUIRED"));

async function load() {
  const current = ++seq;
  view.value = archived.value = null;
  error.value = note.value = "";
  history.value = false;
  try {
    const exact = baseFromQuery(id.value, route.query);
    let list: Json[] = [];
    try {
      list = await versionsOf(spec, id.value);
    } catch (e) {
      if (!exact) throw e;
    }
    if (current !== seq) return;
    versions.value = list;
    const base = exact || latest(list)?.base;
    if (!base) throw new Error("没有可访问的正式版本。");
    const row = list.find((v) => v.base.lifecycle_revision === base.lifecycle_revision && v.base.digest === base.digest);
    if (row && row.display_status !== "EFFECTIVE" && spec.group !== "knowledge") {
      archived.value = row;
      return;
    }
    const out = await readRecord(spec, base);
    if (current !== seq) return;
    if (spec.group === "knowledge" && out.kind !== spec.code) throw new Error("该记录不属于" + kindLabels[kind] + "。");
    view.value = out;
    learnNames(out);
    if (spec.group === "rules") {
      for (const b of bindings.value) {
        metricView(b.ref, out.form.domain).then((m) => {
          for (const s of metricSlots({}, m)) slotNames[refKey(b.ref) + s.key] = s.label;
        }).catch(() => undefined);
      }
    }
  } catch (e) {
    if (current === seq) error.value = accessNotice(e, "当前账户没有查看该资产的权限。");
  }
}
watch(() => [route.params.id, route.query.lr, route.query.digest], load, { immediate: true });

const openVersion = (v: Json) => {
  history.value = false;
  router.push({ path: route.path, query: { ...baseQuery(v.base), from: from.value } });
};
async function follow(r: Ref) {
  const target = refKind(r);
  note.value = "";
  try {
    const hit = await findFormal(r, f.value.domain);
    const list = hit && hit.base.digest !== r.digest ? await versionsOf(specs[target], hit.base.asset_id) : [];
    const base = hit?.base.digest === r.digest ? hit!.base : list.find((v) => v.base.digest === r.digest)?.base;
    if (!base) throw new Error("所引用的版本当前不可访问。");
    router.push({ path: `/assets/${target}/${base.asset_id}`, query: { ...baseQuery(base), from: route.fullPath } });
  } catch (e) {
    note.value = explain(e);
  }
}
const linkable = (r?: Ref) => Boolean(r && specs[refKind(r)]);
const when = (t: string) => (t ? new Date(t).toLocaleString("zh-CN", { hour12: false }) : "");
const datePolicy = (p: string) => (p === "NONE" ? "不限定默认日期" : "—");
const slotName = (r: Ref, key: string) => slotNames[refKey(r) + key] || ({ start: "开始日期", end: "结束日期" } as Record<string, string>)[key] || key;
</script>

<template>
  <div class="form-page">
    <PageHeader back-label="返回" :title="f.name || archived?.name || kindLabels[kind]" :status="view || archived ? lifecycleLabel((view || archived)!.display_status) : ''" :owner="view?.owner_display" @back="router.push(from)">
      <button v-if="view && can(view.allowed_actions, 'revise')" class="create edit-action" type="button" @click="router.push({ path: route.path + '/edit', query: { ...baseQuery(view.base), from: route.fullPath } })">编辑</button>
    </PageHeader>
    <div class="form-body wb-detail">
      <p v-if="error" class="error">{{ error }}　<button class="text-link" type="button" @click="load">重试</button></p>
      <p v-else-if="!view && !archived" class="notice">正在读取。</p>
      <template v-else>
        <p class="version-line">
          版本 v{{ (view || archived)!.base.revision }}　<span :title="(view || archived)!.base.digest">摘要 {{ (view || archived)!.base.digest.slice(0, 12) }}</span>
          <button v-if="versions.length" class="text-link" type="button" @click="history = true">　版本历史（{{ versions.length }}）</button>
        </p>
        <p v-if="note" class="warn">{{ note }}</p>

        <section v-if="archived" class="sheet">
          <h2>历史版本</h2>
          <p>该版本已于 {{ when(archived.changed_at) }} 生效，现已被替代。服务端只提供当前生效版本的完整内容。</p>
          <dl v-if="kind === 'terms'" class="wb-dl"><dt>定义</dt><dd>{{ archived.definition || "—" }}</dd><dt>别名</dt><dd>{{ archived.aliases?.join("、") || "—" }}</dd></dl>
          <button v-if="latest(versions)?.display_status === 'EFFECTIVE'" class="text-link wb-gap" type="button" @click="openVersion(latest(versions)!)">查看当前生效版本</button>
        </section>

        <section v-else-if="spec.group === 'terms'" class="sheet">
          <dl class="wb-dl">
            <dt>业务域</dt><dd>{{ f.domain }}</dd>
            <dt>相关对象</dt><dd>{{ f.subject_redacted ? "不可见" : show(f.subject) }}</dd>
            <dt>名称来源</dt><dd><template v-if="f.name_source && f.subject">{{ refType(f.name_source.target || f.subject) }} · {{ f.name }} · {{ refVersion(f.name_source.target || f.subject) }}</template><template v-else>{{ f.name_source_redacted ? "不可见" : "—" }}</template></dd>
            <template v-if="f.source_description"><dt>来源说明</dt><dd>{{ f.source_description }}</dd></template>
            <dt>正式定义</dt><dd>{{ f.definition || "—" }}</dd>
            <dt>同义词与别名</dt><dd><span v-if="f.aliases?.length" class="chips"><span v-for="a in f.aliases" :key="a" class="chip">{{ a }}</span></span><template v-else>—</template></dd>
          </dl>
        </section>

        <template v-else-if="spec.group === 'metrics'">
          <section class="sheet">
            <h2>指标定义</h2>
            <dl class="wb-dl">
              <dt>业务域</dt><dd>{{ f.domain }}</dd>
              <dt>指标说明</dt><dd>{{ f.definition || view!.original?.definition || "—" }}</dd>
              <template v-if="!legacy"><dt>统计主体</dt><dd>{{ show(f.subject) }}</dd><dt>指标值来源</dt><dd>{{ modeLabels[src.mode] }}</dd></template>
              <dt>数值</dt><dd>{{ f.unit || "—" }}<template v-if="!legacy"> · {{ typeLabels[f.output] }}<template v-if="f.scale !== undefined"> · {{ f.scale }} 位小数</template></template></dd>
            </dl>
          </section>
          <section v-if="legacy" class="sheet">
            <h2>原有定义</h2>
            <dl class="wb-dl"><dt>计算口径</dt><dd>{{ view!.original.formula || "—" }}</dd><dt>统计范围</dt><dd>{{ view!.original.population || "—" }}</dd><dt>时间口径</dt><dd>{{ view!.original.time_basis || "—" }}</dd><dt>维度</dt><dd>{{ view!.original.dimensions?.join("、") || "—" }}</dd><dt>条件</dt><dd>{{ view!.original.conditions || "—" }}</dd></dl>
          </section>
          <section v-else-if="src.mode === 'FACTS'" class="sheet">
            <h2>计算与分析</h2>
            <dl class="wb-dl">
              <dt>计算定义</dt><dd><span class="wb-code">{{ formulaText(src.expression, nameOf) }}</span></dd>
              <template v-if="filtered.length"><dt>计算项筛选</dt><dd><div v-for="t in filtered" :key="t.id">{{ t.op }}({{ shown(t.field) }})：{{ filterText(t.where, nameOf) }}</div></dd></template>
              <dt>整体计算条件</dt><dd>{{ filterText(src.where, nameOf) }}</dd>
              <dt>可分析维度</dt><dd>{{ (src.dimensions || []).map(shown).join("、") || "—" }}</dd>
              <dt>统计日期</dt><dd>{{ src.date_field ? shown(src.date_field) : datePolicy(f.date_policy) }}</dd>
              <dt>数据映射</dt><dd>{{ (src.mappings || []).map((m: Json) => `${m.mapping_id} · v${m.revision}`).join("、") || "—" }}</dd>
            </dl>
          </section>
          <section v-else class="sheet">
            <h2>结果来源</h2>
            <dl class="wb-dl">
              <dt>数据映射</dt><dd>{{ src.mapping ? `${src.mapping.mapping_id} · v${src.mapping.revision}` : "—" }}</dd>
              <dt>数据表或视图</dt><dd>{{ src.resource ? `${src.resource.resource_id} · v${src.resource.resource_revision}` : "—" }}</dd>
              <dt>度量字段</dt><dd>{{ src.measure }}</dd><dt>结果批次</dt><dd>{{ src.batch }}</dd>
              <dt>结果粒度</dt><dd>{{ src.grain?.join("、") || "—" }}</dd><dt>可分析维度</dt><dd>{{ src.dimensions?.join("、") || "—" }}</dd>
              <dt>统计日期</dt><dd>{{ src.date_column ? `${src.date_column}（${src.time_role}）` : datePolicy(f.date_policy) }}</dd>
              <dt>合并策略</dt><dd>{{ mergeLabels[src.merge] }}<template v-if="src.numerator"> · {{ src.numerator }} / {{ src.denominator }}</template></dd>
            </dl>
          </section>
        </template>

        <template v-else-if="spec.group === 'rules'">
          <section class="sheet">
            <h2>规则定义</h2>
            <dl class="wb-dl">
              <dt>业务域</dt><dd>{{ f.domain }}</dd><dt>判断对象</dt><dd>{{ show(f.subject) }}</dd>
              <dt>约束强度</dt><dd>{{ constraintLabels[f.constraint] || "—" }}</dd>
              <dt>规则说明</dt><dd>{{ f.definition || view!.original?.definition || "—" }}</dd><dt>来源依据</dt><dd>{{ f.source_note || "—" }}</dd>
            </dl>
          </section>
          <section v-if="view!.summary" class="sheet">
            <h2>判断逻辑</h2>
            <dl class="wb-dl">
              <dt>适用范围</dt><dd>{{ view!.summary.applicability }}</dd>
              <template v-for="g in view!.summary.groups" :key="g.id"><dt>{{ g.id }} {{ g.name === g.id ? "" : g.name }}</dt><dd><span class="wb-code">{{ g.decision }}</span><small v-if="g.applicability !== '沿用整条'">　适用：{{ g.applicability }}</small></dd></template>
              <dt>判定</dt><dd>{{ combinationText(f.combination) }}</dd>
            </dl>
          </section>
          <p v-else class="warn">该规则为历史定义，没有可展示的编辑结构。</p>
          <section v-if="f.inputs?.length" class="sheet">
            <h2>规则输入与取数范围</h2>
            <dl class="wb-dl">
              <template v-for="i in f.inputs" :key="i.name"><dt>{{ i.purpose || i.name }}</dt><dd>{{ i.name }} · {{ typeLabels[i.datatype] }}{{ i.unit ? " · " + i.unit : "" }}</dd></template>
              <template v-for="(b, n) in bindings" :key="n"><dt><button class="text-link" type="button" @click="follow(b.ref)">{{ show(b.ref) }}</button></dt>
                <dd><div v-for="(v, k) in b.map" :key="k">{{ slotName(b.ref, String(k)) }} ← {{ inputName(v) }}</div></dd></template>
            </dl>
          </section>
        </template>

        <template v-else-if="knowledge">
          <section class="sheet">
            <dl class="wb-dl">
              <dt>业务域</dt><dd>{{ knowledge.domain }}</dd><dt>定义</dt><dd>{{ knowledge.definition || "—" }}</dd>
              <template v-if="knowledge.summary && knowledge.summary !== knowledge.definition"><dt>摘要</dt><dd>{{ knowledge.summary }}</dd></template>
              <template v-if="knowledge.aliases.length"><dt>别名</dt><dd>{{ knowledge.aliases.join("、") }}</dd></template>
            </dl>
          </section>
          <section v-for="[title, ...keys] in sectionGroups[knowledge.kind]" :key="title" class="sheet">
            <h2>{{ title }}</h2>
            <dl class="wb-dl">
              <template v-for="key in keys" :key="key"><dt>{{ sectionLabels[key] }}</dt>
                <dd><p v-for="(p, i) in knowledge.sections[key]" :key="i" class="pre"><template v-for="(s, j) in p" :key="j"><template v-if="s.ref_id"><button v-if="linkable(refOf(s.ref_id)?.target)" class="wb-ref" type="button" @click="follow(refOf(s.ref_id)!.target)">@{{ show(refOf(s.ref_id)!.target) }}</button><span v-else class="wb-ref">@{{ refOf(s.ref_id)?.target ? show(refOf(s.ref_id)!.target) : "受限引用" }}</span></template><template v-else>{{ s.text || (p.length === 1 ? "—" : "") }}</template></template></p></dd>
              </template>
            </dl>
          </section>
          <section v-if="knowledge.references.length" class="sheet">
            <h2>引用说明</h2>
            <dl class="wb-dl">
              <template v-for="r in knowledge.references" :key="r.ref_id"><dt>{{ sectionLabels[r.position] || r.position }}</dt>
                <dd v-if="r.redacted">受限引用</dd>
                <dd v-else>{{ refType(r.target) }} · {{ show(r.target) }} · {{ necessityLabels[r.necessity] }} · {{ r.purpose }}<template v-if="r.condition">（{{ r.condition }}）</template></dd>
              </template>
            </dl>
          </section>
        </template>
      </template>
    </div>
    <div v-if="history" class="overlay" @click.self="history = false">
      <div class="dialog wb-dialog" role="dialog" aria-label="版本历史">
        <button class="close" type="button" aria-label="关闭" @click="history = false">×</button>
        <h2>版本历史</h2>
        <div class="wb-options">
          <button v-for="v in [...versions].reverse()" :key="v.base.lifecycle_revision" class="picker-row" :class="{ on: v.base.lifecycle_revision === (view || archived)?.base.lifecycle_revision }" type="button" @click="openVersion(v)">
            <strong>v{{ v.base.revision }} · {{ v.name || "名称不可见" }}</strong><small>{{ lifecycleLabel(v.display_status) }} · {{ when(v.changed_at) }}</small>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

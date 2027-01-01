<script setup lang="ts">
import { computed, provide, reactive, ref, watch } from "vue";
import SubjectPicker from "./SubjectPicker.vue";
import TestEditor from "./TestEditor.vue";
import { allPages, explain, fieldsOf, isDenied, metricView, remember } from "../../workbench";
import {
  combinationText, constraintLabels, emptyClause, metricSlots, nextGroupId, refKey, renameInput, ruleTests, ruleTypes, sameRef, specs, typeLabels,
  type Json, type Ref, type RuleContext, type RuleForm, type RuleInput, type Slot,
} from "../../workbenchDraft";

const props = defineProps<{ form: RuleForm; domains: string[]; locked: boolean }>();
const f = computed(() => props.form);
const deps = reactive<Record<string, Json[]>>({ applies: [], decision: [] });
const slots = reactive<Record<string, Slot[]>>({});
const note = ref("");

const findDep = (ref: Ref) => [...deps.decision, ...deps.applies].find((d) => refKey(d.reference) === refKey(ref));

async function load(ref: Ref) {
  const key = refKey(ref);
  const dep = findDep(ref);
  if (!dep || slots[key]) return;
  slots[key] = metricSlots(dep);
  try {
    const view = await metricView(ref, f.value.domain);
    if (view) slots[key] = metricSlots(dep, view);
  } catch {
    note.value = "部分指标的维度无法读取，已保存的绑定会保留。";
  }
}
provide<RuleContext>("rule", { get form() { return props.form; }, deps, slots, load });

watch(() => f.value.domain, async (domain) => {
  deps.applies = [];
  deps.decision = [];
  note.value = "";
  if (!domain) return;
  try {
    const [applies, decision] = await Promise.all(["applies", "decision"].map((position) => allPages("/rules/dependencies", { domain, position, kind: "METRIC" })));
    if (domain !== f.value.domain) return;
    deps.applies = applies.items;
    deps.decision = decision.items;
    for (const d of [...applies.items, ...decision.items]) remember(d.reference, d.name);
    for (const t of ruleTests(f.value)) for (const side of [t.left, t.right]) if (side.reference) load(side.reference);
  } catch (e) {
    note.value = isDenied(e) ? "当前账户没有引用业务指标的权限。" : explain(e);
  }
}, { immediate: true });

watch(() => refKey(f.value.subject), async () => {
  const subject = f.value.subject;
  const sides = ruleTests(f.value).flatMap((t) => [t.left, t.right]).filter((s) => s.source === "FIELD" && !s.datatype);
  if (!subject || !sides.length) return;
  try {
    const items = await fieldsOf(specs.rules, subject, "condition");
    for (const s of sides) s.datatype = items.find((i) => i.field && sameRef(i.field, s.path?.field))?.datatype || "";
  } catch {
    // Saved comparison values keep their own type.
  }
}, { immediate: true });

function setSubject(subject: Ref | undefined) {
  if (sameRef(subject, f.value.subject)) return;
  f.value.subject = subject;
  f.value.applies = emptyClause();
  f.value.groups = [{ id: "C1", name: "", test: emptyClause(), extra: {} }];
  f.value.keptCombination = undefined;
  f.value.inputs = [];
}
function setDomain(domain: string) {
  f.value.domain = domain;
  setSubject(undefined);
}
function addInput() {
  let n = f.value.inputs.length + 1;
  while (f.value.inputs.some((i) => i.name === "input" + n)) n++;
  f.value.inputs.push({ name: "input" + n, datatype: "string", purpose: "" });
}
function rename(input: RuleInput, value: string) {
  const next = value.trim();
  if (next && !f.value.inputs.some((i) => i !== input && i.name === next)) renameInput(f.value, input.name, next);
  input.name = next;
}
function setType(input: RuleInput, type: string) {
  input.datatype = type;
  if (type === "decimal") input.scale ??= 2;
  else delete input.scale;
}
function dropInput(index: number) {
  renameInput(f.value, f.value.inputs[index].name, "");
  f.value.inputs.splice(index, 1);
}
function dropGroup(index: number) {
  f.value.groups.splice(index, 1);
  f.value.keptCombination = undefined;
}
function addGroup() {
  f.value.groups.push({ id: nextGroupId(f.value.groups), name: "", test: emptyClause(), extra: {} });
  f.value.keptCombination = undefined;
  if (f.value.combination === "NOT") f.value.combination = "AND";
}
const numeric = (i: RuleInput) => i.datatype === "integer" || i.datatype === "decimal";
const preview = computed(() => {
  const ids = f.value.groups.map((g) => g.id);
  if (f.value.keptCombination) return combinationText(f.value.keptCombination);
  if (!ids.length) return "—";
  if (f.value.combination === "NOT") return ids.length === 1 ? `NOT (${ids[0]})` : ids.join(" AND ");
  return ids.join(` ${f.value.combination} `);
});
</script>

<template>
  <section class="sheet">
    <h2>规则定义</h2>
    <div class="pair">
      <label class="field">资产名称 <em>*</em><input v-model="f.name" maxlength="160" placeholder="请输入规则名称" /></label>
      <label class="field">业务域 <em>*</em>
        <select :value="f.domain" :disabled="locked" @change="setDomain(($event.target as HTMLSelectElement).value)">
          <option value="">请选择业务域</option><option v-for="d in domains" :key="d" :value="d">{{ d }}</option>
        </select>
      </label>
      <SubjectPicker :spec="specs.rules" :domain="f.domain" label="判断对象" :model-value="f.subject" @update:model-value="setSubject" />
      <label class="field">约束强度 <em>*</em>
        <select v-model="f.constraint"><option value="">请选择</option><option v-for="(label, k) in constraintLabels" :key="k" :value="k">{{ label }}</option></select>
      </label>
    </div>
    <label class="field">规则说明（选填）<textarea v-model="f.definition" class="wb-short" maxlength="2000" placeholder="说明这条规则判断什么" /></label>
    <label class="field">来源依据（选填）<input v-model="f.source_note" maxlength="2000" placeholder="制度、条款或业务约定" /></label>
  </section>

  <p v-if="!f.subject" class="notice">请先选择判断对象，再配置适用范围和判断条件。</p>
  <template v-else>
    <p v-if="note" class="notice">{{ note }}</p>
    <section class="sheet">
      <h2>适用范围 <small>选填，不满足时规则不适用</small></h2>
      <TestEditor :clause="f.applies" position="applies" />
    </section>
    <section class="sheet">
      <h2>判断条件</h2>
      <div v-for="(g, i) in f.groups" :key="g.id" class="wb-group">
        <div class="wb-row">
          <b>{{ g.id }}</b>
          <input v-model="g.name" class="wb-input wb-grow" maxlength="160" :aria-label="g.id + ' 条件名称'" placeholder="条件名称（选填）" />
          <button class="text-link wb-danger" type="button" @click="dropGroup(i)">删除条件</button>
        </div>
        <TestEditor :clause="g.test" position="decision" />
      </div>
      <button v-if="f.groups.length < 16" class="wb-btn" type="button" @click="addGroup">＋ 添加条件</button>
      <div v-if="f.groups.length" class="wb-row wb-gap">
        <span class="wb-label">条件组合</span>
        <select v-if="!f.keptCombination" v-model="f.combination" class="wb-input" aria-label="条件组合">
          <option value="AND">全部满足（AND）</option>
          <option value="OR">任一满足（OR）</option>
          <option value="NOT" :disabled="f.groups.length > 1">取反（NOT）</option>
        </select>
        <button v-else class="text-link" type="button" @click="f.keptCombination = undefined">改为简单组合</button>
        <span class="wb-code">{{ preview }}</span>
      </div>
    </section>
    <section class="sheet">
      <h2>规则输入 <small>调用规则时提供的参数，例如统计期间和工厂</small></h2>
      <div v-for="(input, i) in f.inputs" :key="i" class="wb-row wb-inputs">
        <input v-model="input.purpose" class="wb-input wb-grow" maxlength="160" aria-label="输入名称" placeholder="输入名称" />
        <input class="wb-input" maxlength="64" aria-label="输入标识" :value="input.name" @change="rename(input, ($event.target as HTMLInputElement).value)" />
        <select class="wb-input" aria-label="输入类型" :value="input.datatype" @change="setType(input, ($event.target as HTMLSelectElement).value)">
          <option v-for="t in ruleTypes" :key="t" :value="t">{{ typeLabels[t] }}</option>
        </select>
        <input v-if="numeric(input)" v-model.trim="input.unit" class="wb-input wb-num" maxlength="160" aria-label="单位" placeholder="单位" />
        <input v-if="input.datatype === 'decimal'" v-model.number="input.scale" class="wb-input wb-tiny" type="number" min="0" max="12" aria-label="小数位数" />
        <button class="text-link wb-danger" type="button" @click="dropInput(i)">移除</button>
      </div>
      <button v-if="f.inputs.length < 16" class="text-link" type="button" @click="addInput">＋ 添加输入</button>
    </section>
  </template>
</template>

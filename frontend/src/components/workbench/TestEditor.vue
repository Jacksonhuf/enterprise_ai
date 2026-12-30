<script setup lang="ts">
import { computed, inject, watch } from "vue";
import ClauseBox from "./ClauseBox.vue";
import FieldPicker from "./FieldPicker.vue";
import { refLabel } from "../../workbench";
import { compareOps, emptyTest, fitsSlot, inputForSlot, metricSlots, opLabels, operand, refKey, ruleTypes, specs, typeLabels, type Clause, type Operand, type RuleContext, type Slot, type Test } from "../../workbenchDraft";

const props = defineProps<{ clause: Clause<Test>; position: "applies" | "decision" }>();
const ctx = inject<RuleContext>("rule")!;
const deps = computed(() => ctx.deps[props.position] || []);

function signature(side: Operand): [string, string, number | null] | null {
  if (side.source === "METRIC") {
    const dep = deps.value.find((d) => refKey(d.reference) === refKey(side.reference));
    return dep?.signature ? [dep.signature[0], dep.signature[1] || "", dep.signature[2] ?? null] : null;
  }
  if (side.source === "INPUT") {
    const input = ctx.form.inputs.find((i) => i.name === side.name);
    return input ? [input.datatype, input.unit || "", input.datatype === "decimal" ? Number(input.scale ?? 0) : null] : null;
  }
  return side.datatype ? [side.datatype, "", side.datatype === "decimal" ? side.scale ?? 2 : null] : null;
}

function align(test: Test) {
  const sig = signature(test.left);
  if (!sig || test.right.source !== "VALUE") return;
  if (["string", "boolean"].includes(sig[0]) && !["EQ", "NE"].includes(test.op)) test.op = "EQ";
  if (test.right.datatype && test.right.datatype !== sig[0]) test.right.value = "";
  [test.right.datatype, test.right.unit, test.right.scale] = sig;
}
watch(() => props.clause.items.map((t) => JSON.stringify(signature(t.left))), () => props.clause.items.forEach(align), { immediate: true });

function setSource(test: Test, side: "left" | "right", source: Operand["source"]) {
  test[side] = operand(source);
  align(test);
}
function setMetric(test: Test, side: Operand, key: string) {
  const dep = deps.value.find((d) => refKey(d.reference) === key);
  side.reference = dep?.reference;
  side.bindings = {};
  side.extra = {};
  if (dep) {
    for (const slot of metricSlots(dep)) {
      if (ruleTypes.includes(slot.datatype)) side.bindings[slot.key] = inputForSlot(ctx.form.inputs, slot);
    }
    ctx.load(dep.reference);
  }
  align(test);
}
function bind(side: Operand, slot: Slot, value: string) {
  if (value === "+") side.bindings[slot.key] = inputForSlot(ctx.form.inputs, slot);
  else if (value) side.bindings[slot.key] = value;
  else delete side.bindings[slot.key];
}
const opsFor = (test: Test) => (["string", "boolean"].includes(signature(test.left)?.[0] || "") ? ["EQ", "NE"] : compareOps);
const sides = ["left", "right"] as const;
</script>

<template>
  <ClauseBox :clause="clause" :create="emptyTest" :disabled="!ctx.form.subject">
    <template #default="{ item: test }">
      <div class="wb-row">
        <template v-for="side in sides" :key="side">
          <select v-if="side === 'right'" v-model="test.op" class="wb-input" aria-label="比较符">
            <option v-for="op in opsFor(test)" :key="op" :value="op">{{ opLabels[op] }}</option>
          </select>
          <select class="wb-input" :aria-label="side === 'left' ? '左侧来源' : '右侧来源'" :value="test[side].source" @change="setSource(test, side, ($event.target as HTMLSelectElement).value as Operand['source'])">
            <option v-if="side === 'right'" value="VALUE">固定值</option>
            <option value="METRIC">业务指标</option>
            <option value="INPUT">规则输入</option>
            <option value="FIELD">对象属性</option>
          </select>
          <select v-if="test[side].source === 'METRIC'" class="wb-input wb-wide" aria-label="业务指标" :value="refKey(test[side].reference)" @change="setMetric(test, test[side], ($event.target as HTMLSelectElement).value)">
            <option value="">{{ deps.length ? "请选择已生效指标" : "暂无可引用的指标" }}</option>
            <option v-if="test[side].reference && !deps.some((d) => refKey(d.reference) === refKey(test[side].reference))" :value="refKey(test[side].reference)">{{ refLabel(test[side].reference!) }}</option>
            <option v-for="d in deps" :key="refKey(d.reference)" :value="refKey(d.reference)">{{ d.name }} · v{{ d.reference.revision }}</option>
          </select>
          <select v-else-if="test[side].source === 'INPUT'" v-model="test[side].name" class="wb-input" aria-label="规则输入">
            <option value="">{{ ctx.form.inputs.length ? "请选择输入" : "请先添加规则输入" }}</option>
            <option v-for="i in ctx.form.inputs" :key="i.name" :value="i.name">{{ i.purpose || i.name }}</option>
          </select>
          <FieldPicker v-else-if="test[side].source === 'FIELD'" :spec="specs.rules" :subject="ctx.form.subject" position="condition" :types="ruleTypes" :model-value="test[side].path"
            @pick="(p, t) => { test[side].path = p; test[side].datatype = t; }" />
          <template v-else>
            <select v-if="test[side].datatype === 'boolean'" v-model="test[side].value" class="wb-input" aria-label="比较值"><option value="">请选择</option><option value="true">是</option><option value="false">否</option></select>
            <input v-else v-model="test[side].value" class="wb-input wb-num" aria-label="比较值" :type="test[side].datatype === 'date' ? 'date' : 'text'" maxlength="160" placeholder="比较值" />
            <span v-if="test[side].unit">{{ test[side].unit }}</span>
            <label v-if="test.left.source === 'FIELD' && test[side].datatype === 'decimal'" class="wb-inline">小数位<input v-model.number="test[side].scale" class="wb-input wb-tiny" type="number" min="0" max="12" /></label>
          </template>
        </template>
      </div>
      <p v-if="test.left.source === 'FIELD' || test.right.source === 'FIELD'" class="wb-note">使用对象属性的规则需要执行端提供明细数据绑定，否则只能保存为待生效。</p>
      <template v-for="side in sides" :key="'b' + side">
        <div v-if="test[side].reference && ctx.slots[refKey(test[side].reference)]?.length" class="wb-bind">
          <div class="wb-label">取数范围 · {{ refLabel(test[side].reference!) }}</div>
          <div v-for="slot in ctx.slots[refKey(test[side].reference)]" :key="slot.key" class="wb-row">
            <span class="wb-slot">{{ slot.label }} <small>{{ slot.key }} · {{ typeLabels[slot.datatype] || slot.datatype }}{{ slot.required ? " · 必填" : " · 维度" }}</small></span>
            <span>绑定到</span>
            <select class="wb-input wb-wide" :aria-label="'绑定 ' + slot.label" :value="test[side].bindings[slot.key] || ''" @change="bind(test[side], slot, ($event.target as HTMLSelectElement).value)">
              <option value="">{{ slot.required ? "请选择输入" : "不限定" }}</option>
              <option v-for="i in ctx.form.inputs.filter((x) => fitsSlot(x, slot))" :key="i.name" :value="i.name">{{ i.purpose ? `${i.purpose}（${i.name}）` : i.name }}</option>
              <option v-if="ruleTypes.includes(slot.datatype)" value="+">＋ 新建同名输入</option>
            </select>
          </div>
        </div>
      </template>
    </template>
  </ClauseBox>
</template>

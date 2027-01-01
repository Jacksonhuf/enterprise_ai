import assert from "node:assert/strict";
import test from "node:test";
import {
  allowedSources, baseFromQuery, baseQuery, emptyKnowledge, emptyRule, emptyTest, fixedDecimal, inputForSlot, insertRef, issueLine, knowledgeSave,
  metricSlots, publishBody, queryBody, readFormula, readKnowledge, readMetric, readRule, removeRef, renameInput, ruleTests, specs, termCheck,
  termSave, writeFormula, writeMetric, writeRule, type Json, type Ref, type RuleInput,
} from "./workbenchDraft.ts";

const digest = "a".repeat(64);
const base = { asset_id: "b".repeat(32), revision: 2, digest, lifecycle_revision: 3 };
const b1 = (name: string, kind = "DATATYPE_PROPERTY"): Ref => ({ source: "B1", domain: "supply", model: "m", version: "1.0", digest, iri: "urn:x:" + name, kind });
const field = (name: string) => ({ field: b1(name) });
const metric: Ref = { source: "B2", kind: "METRIC", object_id: "m1", revision: 1, digest };

test("lifecycle bodies keep draft and formal selectors apart", () => {
  assert.deepEqual(publishBody(specs.rules, "d1", 2), { draft_id: "d1", expected_draft_revision: 2 });
  assert.equal(publishBody(specs.experiences, "d1", 2).kind, "B31_EXPERIENCE");
  assert.deepEqual(queryBody(specs.terms, "supply", " "), { domain: "supply" });
  assert.deepEqual(baseFromQuery(base.asset_id, baseQuery(base)), base);
  assert.equal(baseFromQuery(base.asset_id, { v: "x" }), null);
  const form = { domain: "supply", name: "订单", subject: b1("Order", "CLASS"), name_source: { kind: "OBJECT" }, definition: " 定义 ", aliases: [] };
  assert.equal(termCheck(form, { draftId: "d1", revision: 4, base }).base, undefined);
  assert.deepEqual(termSave(form, { base }).base, base);
  assert.equal(termSave(form, { draftId: "d1", revision: 4 }).expected_draft_revision, 4);
});

test("metric formulas and filters survive a round trip", () => {
  const sum = (id: string) => ({ op: "SUM", id, field: field(id), keys: [] });
  const expression = { op: "DIV", left: { op: "SUB", left: sum("a"), right: { op: "SUB", left: sum("b"), right: sum("c") } }, right: { op: "NUMBER", value: "100" } };
  assert.deepEqual(writeFormula(readFormula(expression)), expression);
  assert.throws(() => writeFormula(readFormula(expression).slice(0, 3)));
  const form = {
    kind: "B2_METRIC", execution_version: 3, name: "金额", domain: "supply", definition: "", subject: b1("Order", "CLASS"), output: "decimal", unit: "元", scale: 2, date_policy: "NONE",
    source: { mode: "FACTS", expression, dimensions: [field("plant")], mappings: [], missing: "UNKNOWN",
      where: { op: "OR", args: [{ op: "EQ", field: field("n"), value: 3 }, { op: "EQ", field: field("plant"), value: { parameter: "plant", datatype: "string" } }] } },
  };
  assert.deepEqual(writeMetric(readMetric(form)), form);
  const nested: Json = { op: "AND", args: [{ op: "NOT", args: [{ op: "IS_NULL", field: field("n") }] }, { op: "IS_NULL", field: field("n") }] };
  assert.deepEqual(writeMetric(readMetric({ ...form, source: { ...form.source, where: nested } })).source.where, nested);
});

test("rules bind metric parameters and dimensions to inputs", () => {
  const dep = { inputs: [{ name: "start", datatype: "date" }] };
  const slots = metricSlots(dep, { binding: { filters: ["d0"], labels: { d0: "工厂" } }, form: { source: { dimensions: [field("plant")] } }, fields: [{ path: "source.dimensions.0", datatype: "string" }] });
  assert.deepEqual(slots.map((s) => [s.key, s.label, s.required]), [["start", "开始日期", true], ["d0", "工厂", false]]);
  const form = emptyRule();
  Object.assign(form, { name: "达标", domain: "supply", subject: b1("Order", "CLASS"), constraint: "HARD" });
  const t = emptyTest();
  t.left.reference = metric;
  for (const s of slots) t.left.bindings[s.key] = inputForSlot(form.inputs, s);
  Object.assign(t.right, { datatype: "decimal", unit: "元", scale: 2, value: "1000" });
  form.groups[0].test.items.push(t);
  renameInput(form, "plant", "site");
  form.inputs[1].name = "site";
  const out = writeRule(form);
  assert.deepEqual(out.groups[0].test.left.bindings, { start: "start", d0: "site" });
  assert.equal(out.groups[0].test.right.value, "1000.00");
  assert.deepEqual(out.combination, { op: "GROUP", id: "C1" });
  assert.deepEqual(writeRule(readRule(out)), out);
  renameInput(form, "site", "");
  assert.deepEqual(ruleTests(form)[0].left.bindings, { start: "start" });
  const inputs: RuleInput[] = [{ name: "start", datatype: "string" }];
  assert.equal(inputForSlot(inputs, slots[0]), "start_2");
  assert.throws(() => fixedDecimal("1.234", 2));
});

test("knowledge references stay inline and removals are declared", () => {
  const form = emptyKnowledge("B31_EXPERIENCE");
  Object.assign(form, { name: "经验", domain: "supply", definition: "定义" });
  form.sections.insights[0][0].text = "关注@变化";
  const id = insertRef(form, "insights", 0, 0, 3, metric, 1);
  const saved = knowledgeSave(form, {});
  assert.deepEqual(saved.content.sections.insights[0].segments, [{ text: "关注" }, { ref_id: id }, { text: "变化" }]);
  assert.equal(saved.content.sections.background, undefined);
  const again = readKnowledge(saved);
  removeRef(again, id);
  const next = insertRef(again, "insights", 0, 0, 0, metric);
  assert.notEqual(next, id);
  assert.deepEqual(knowledgeSave(again, { draftId: "d1", revision: 1 }).removed_ref_ids, [id]);
  assert.deepEqual(allowedSources("sources"), ["B3"]);
  assert.equal(issueLine({ path: "groups.0.test", code: "REQUIRED" }), "判断条件 1 · 判断表达式：发布前请补齐");
});

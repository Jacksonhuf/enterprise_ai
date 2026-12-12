import { test } from "node:test";
import assert from "node:assert/strict";
import { businessEvidence } from "./businessEvidence";

test("historical rule identifier resolves to calculation content without exposing JSON", () => {
  const view = businessEvidence({calculation_basis: {rules_applied: [{id: "rule.fg.so1002_replenishment", inputs: {target_quantity: 350}, result: true}], steps: [{adapter: "rule"}], result_digest: "sha256:abc"}}, {});
  assert.match(view.ruleResult, /先从目标订单数量中扣除可用成品/);
  assert.doesNotMatch(view.ruleResult, /so1002_replenishment/);
  assert.doesNotMatch(view.conclusion, /sha256|adapter|\{|\}/);
  assert.match(view.conclusion, /350/);
});
test("supported result table renders quantities as business sentences", () => {
  const view = businessEvidence({calculation_basis: {rules_applied: [{result: {detail: {columns: [{name:"物料"},{name:"需求量"},{name:"当前可用"},{name:"原始缺口"}], rows: [["芯片",336.6,60,276.6]]}}}]}}, {});
  assert.match(view.conclusion, /芯片：需要 336.6，当前可用 60，原始缺口 276.6/);
});
test("scalar rule outcome keeps the same business detail used by the answer", () => {
  const view = businessEvidence({calculation_basis: {rules_applied: [{id:"rule.fg.so1002_replenishment", result:true, detail:{columns:[{name:"物料"},{name:"需求量"},{name:"当前可用"},{name:"原始缺口"}], rows:[["芯片",336.6,60,276.6]]}}]}}, {});
  assert.match(view.conclusion, /芯片：需要 336.6，当前可用 60，原始缺口 276.6/);
  assert.doesNotMatch(view.conclusion, /无法|true/);
});

test("validation adapter result table is read without displaying its raw object", () => {
  const view = businessEvidence({calculation_basis: {result: {columns: [{name:"物料"},{name:"需求量"},{name:"当前可用"},{name:"原始缺口"}], rows: [["芯片",336.6,60,276.6]]}}}, {});
  assert.match(view.conclusion, /芯片：需要 336.6，当前可用 60，原始缺口 276.6/);
});

test("legacy rule graph does not add a conflicting decision to the rule explanation", () => {
  const view = businessEvidence({calculation_basis: {rules_applied: [{id: "rule.fg.so1002_replenishment"}]}}, {
    graph: {nodes: [{id: "rule:rule.fg.so1002_replenishment", type: "业务规则", properties: {"规则内容": "出现缺口时提示人工复核。"}}]},
  });
  assert.match(view.ruleResult, /物料清单/);
  assert.doesNotMatch(view.ruleResult, /人工复核/);
  assert.equal(view.rules.length, 1);
});

test("missing rule content or calculation facts never becomes an invented conclusion", () => {
  const view = businessEvidence({calculation_basis: {steps: [{ok:true}], result_digest:"abc"}}, {graph:{nodes:[{type:"业务规则",content:"unknown_rule"}]}});
  assert.match(view.ruleResult, /未提供规则正文/);
  assert.match(view.conclusion, /无法.*复核/);
  assert.doesNotMatch(view.conclusion, /unknown_rule|abc|ok/);
});

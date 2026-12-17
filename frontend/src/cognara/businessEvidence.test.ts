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

test("source distinguishes no live lookup from an empty query and explains quantities", () => {
  const view = businessEvidence({calculation_basis: {rules_applied: [{
    id: "rule.fg.so1002_replenishment", result: true, detail: {
      columns: [{name:"物料"},{name:"需求量"},{name:"当前可用"},{name:"原始缺口"}],
      rows: [["芯片",336.6,60,276.6],["外壳",330,260,70]],
      snapshot_date: "2026-04-02",
      calculation_inputs: {target_quantity:350, finished_available:20, production_quantity:330,
        material_factors:{芯片:"1.02",外壳:"1"}},
    },
  }]}}, {});
  assert.match(view.dataSource ?? "", /没有查询实时库存.*合成验证数据.*2026-04-02/);
  assert.match(view.dataSource ?? "", /芯片可用 60 件/);
  assert.match(view.conclusion, /350 件 − 可用成品 20 件 = 待生产 330 件/);
  assert.match(view.conclusion, /330 × 1\.02 = 336\.6；缺口：336\.6 − 60 = 276\.6/);
  assert.match(view.conclusion, /330 × 1 = 330；缺口：330 − 260 = 70/);
  assert.match(view.conclusion, /未按整件采购取整/);
});

test("governed C2 evidence is not described as synthetic and keeps same-turn source", () => {
  const view = businessEvidence({source_references:[{source:"GOVERNED_C2",package:"订单、物料清单及可用库存",as_of:"2026-04-02"}],calculation_basis:{rules_applied:[{
    id:"rule.fg.so1002_replenishment",inputs:{order_id:"SO1002"},result:true,detail:{
      columns:[{name:"物料"},{name:"需求量"},{name:"当前可用"},{name:"原始缺口"}],
      rows:[["芯片","336.6","60","276.6"]],snapshot_date:"2026-04-02",
      c2_query_count:11,finished_item_id:"FG_A100",calculation_inputs:{target_quantity:350,finished_available:"20.0000",
        production_quantity:"330.0000",material_factors:{芯片:"1.02"}},
    },
  }] }},{});
  assert.match(view.dataSource ?? "",/受权数据源/);
  assert.match(view.businessMaterials ?? "",/订单 SO1002.*成品物料编号为 FG_A100.*物料清单和可用库存/);
  assert.doesNotMatch(view.dataSource ?? "",/合成验证数据/);
  assert.match(view.conclusion,/330\.0000 × 1\.02 = 336\.6/);
  assert.doesNotMatch(view.conclusion,/合成验证数据/);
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

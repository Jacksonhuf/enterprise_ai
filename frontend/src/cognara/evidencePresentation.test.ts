import assert from "node:assert/strict";
import test from "node:test";
import { evidencePresentation } from "./evidencePresentation";

test("evidence presentation renders the frozen D/E evidence fields", () => {
  const view = evidencePresentation({
    execution_id: "execution-1",
    status: "PARTIAL",
    actual_dependencies: [
      { type: "ASSET", id: "chip-gap-metric", version: "v1" },
    ],
    source_references: [
      { source: "ontoexec", package: "D/E execution evidence", as_of: "2026-04-02T00:00:00+00:00" },
    ],
    calculation_basis: {
      steps: ["load", "calculate"],
      rules_applied: ["chip-gap@v1"],
      result_digest: "sha256:abc",
      limitations: ["证据来自 D/E 平台库"],
    },
    redactions: ["内部成本已隐藏"],
  });

  assert.equal(view.executionId, "execution-1");
  assert.deepEqual(
    { status: view.status, tone: view.statusTone },
    { status: "部分完成", tone: "warning" },
  );
  assert.deepEqual(view.dependencies, [
    { type: "ASSET", id: "chip-gap-metric", version: "v1" },
  ]);
  assert.deepEqual(view.sources, [
    { label: "来源", value: "ontoexec" },
    { label: "来源包", value: "D/E execution evidence" },
    { label: "业务时点", value: "2026-04-02T00:00:00+00:00" },
  ]);
  assert.equal(
    view.calculationFields.find((row) => row.label === "计算步骤")?.value,
    "load；calculate",
  );
  assert.deepEqual(view.limitations, ["证据来自 D/E 平台库"]);
  assert.deepEqual(view.redactions, ["内部成本已隐藏"]);
});

test("evidence presentation keeps mock formula and all source fields visible", () => {
  const view = evidencePresentation({
    execution_id: "execution-2",
    status: "SUCCESS",
    actual_dependencies: [],
    source_references: [
      {
        source: "Onto-SupplyChain synthetic seed",
        commit: "9599214",
        order: "SO1002",
        as_of: "2026-04-02",
      },
    ],
    calculation_basis: {
      formula: "缺口=max(需求-可用,0)",
      limitations: ["不构成交期承诺"],
    },
    redactions: [],
  });

  assert.equal(view.formula, "缺口=max(需求-可用,0)");
  assert.deepEqual(
    view.sources.map((row) => row.label),
    ["来源", "版本标识", "业务对象", "业务时点"],
  );
  assert.deepEqual(view.redactions, []);
});

test("evidence presentation degrades malformed fields without inventing values", () => {
  const view = evidencePresentation({
    execution_id: "",
    status: "UNKNOWN",
    actual_dependencies: [null, "invalid"],
    source_references: [{}],
    calculation_basis: { formula: null, limitations: "invalid" },
    redactions: [""],
  });

  assert.equal(view.executionId, "未提供");
  assert.equal(view.status, "状态未知");
  assert.deepEqual(view.dependencies, []);
  assert.deepEqual(view.sources, []);
  assert.equal(view.formula, "未提供");
  assert.deepEqual(view.limitations, []);
  assert.deepEqual(view.redactions, []);
});

test("evidence presentation includes business basis limits before calculation notes", () => {
  const view = evidencePresentation({
    execution_id: "execution-3",
    status: "SUCCESS",
    actual_dependencies: [],
    source_references: [],
    calculation_basis: {
      limitations: ["此处仅展示本次处理记录，不代表已完成独立审计。"],
    },
    redactions: [],
    business_evidence: {
      contract: "de.business-evidence/1.0",
      execution_id: "execution-3",
      status: "SUCCESS",
      basis: {
        limits: [
          "未纳入替代料、后续到货和采购取整",
          "原始缺口不等于下单数量，也不构成交期承诺",
          "此处仅展示本次处理记录，不代表已完成独立审计。",
        ],
      },
    },
  });

  assert.deepEqual(view.limitations, [
    "未纳入替代料、后续到货和采购取整",
    "原始缺口不等于下单数量，也不构成交期承诺",
    "此处仅展示本次处理记录，不代表已完成独立审计。",
  ]);
});

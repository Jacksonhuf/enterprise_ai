import { test } from "node:test";
import assert from "node:assert/strict";
import { evidenceGraphPresentation } from "./evidenceGraphPresentation";

test("evidence graph presentation keeps nodes, relations, versions and evidence references", () => {
  const view = evidenceGraphPresentation({
    contract_revision: "de.evidence-graph.v1",
    execution_id: "exe-1",
    read_only: true,
    evidence_refs: [
      {
        evidence_id: "evd-1",
        task_id: "task-1",
        asset: "asset-1",
        version: "1.1.0",
        as_of: "2026-04-02T08:00:00+08:00",
        capability: "RELATIONAL_SEMANTIC_QUERY",
      },
    ],
    graph: {
      graph_id: "graph-1",
      nodes: [
        {
          id: "asset:1",
          type: "业务对象",
          content: "客户订单 · 版本 1.1.0",
          properties: { category: "订单" },
        },
        { id: "result:1", type: "查询结果", content: "返回 4 行" },
      ],
      edges: [
        {
          source_id: "asset:1",
          target_id: "result:1",
          type: "查询结果",
        },
      ],
    },
  });

  assert.equal(view.executionId, "exe-1");
  assert.equal(view.readOnly, true);
  assert.deepEqual(view.edges[0], {
    source_id: "asset:1",
    target_id: "result:1",
    type: "查询结果",
    source: "客户订单 · 版本 1.1.0",
    target: "返回 4 行",
  });
  assert.equal(view.nodes[0].properties[0].label, "category");
  assert.equal(view.evidenceRefs[0].version, "1.1.0");
  assert.equal(view.evidenceRefs[0].capability, "RELATIONAL_SEMANTIC_QUERY");
});

test("evidence graph presentation degrades malformed graph without inventing data", () => {
  const view = evidenceGraphPresentation({
    execution_id: "exe-2",
    evidence_refs: [{ task_id: "missing-id" }, null],
    graph: {
      nodes: [
        { id: "bad-node" },
        { id: "ok", type: "业务对象", content: "有效对象" },
      ],
      edges: [{ source_id: "missing", type: "关系" }],
    },
  });

  assert.equal(view.nodes.length, 1);
  assert.equal(view.edges.length, 0);
  assert.equal(view.evidenceRefs.length, 0);
  assert.equal(view.readOnly, false);
});

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  evidenceGraphPresentation,
  evidenceNodeLabel,
} from "./evidenceGraphPresentation";

test("evidence graph presentation keeps nodes, edges and refs", () => {
  const view = evidenceGraphPresentation({
    contract_revision: "de.evidence-graph.v1",
    execution_id: "exe_1",
    read_only: true,
    evidence_refs: [
      {
        evidence_id: "evd_1",
        task_id: "tsk_1",
        asset: "asset:1",
        version: "1.1.0",
        as_of: "2026-04-02T08:00:00+08:00",
      },
    ],
    graph: {
      nodes: [
        { id: "asset:1", type: "业务对象", content: "成品 A100" },
        { id: "result:evd_1", type: "查询结果", content: "返回 1 行" },
      ],
      edges: [
        { source_id: "asset:1", target_id: "result:evd_1", type: "查询结果" },
      ],
      refs: [{ evidence_id: "evd_1" }],
    },
  });
  assert.ok(view);
  assert.equal(view.contract, "de.evidence-graph.v1");
  assert.equal(view.nodeCount, 2);
  assert.equal(view.edgeCount, 1);
  assert.equal(view.refs[0].evidence_id, "evd_1");
  assert.equal(view.readOnly, true);
  assert.equal(evidenceNodeLabel(view.nodes[0]), "业务对象 · 成品 A100");
});

test("evidence graph presentation rejects empty graph", () => {
  assert.equal(evidenceGraphPresentation({ execution_id: "exe_1" }), null);
});

test("evidence graph presentation filters malformed nodes and edges", () => {
  const view = evidenceGraphPresentation({
    graph: {
      nodes: [{ id: "asset:1", type: "业务对象", content: "A" }, {}],
      edges: [
        { source_id: "asset:1", target_id: "result:1", type: "关系" },
        { source_id: "asset:1" },
      ],
    },
  });
  assert.ok(view);
  assert.equal(view.nodes.length, 1);
  assert.equal(view.edges.length, 1);
});

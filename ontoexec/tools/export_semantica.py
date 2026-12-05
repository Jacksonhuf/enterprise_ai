"""把一份证据导出成 Semantica Explorer 可打开的图谱 JSON。

用法：
    python tools/export_semantica.py --evidence evd_xxx --out data/graphs/evd_xxx.json
    python -m semantica.explorer --graph data/graphs/evd_xxx.json --port 8765

只读：不改证据，不改执行链路。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app import graph_export, store


def main() -> int:
    parser = argparse.ArgumentParser(description="Export D/E evidence as a Semantica graph")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--evidence", help="evidence id (evd_...)")
    group.add_argument("--plan-step-key", help="F/G plan_step_key：导出这一步/计划的全部证据")
    parser.add_argument("--out", default=None, help="output JSON path")
    args = parser.parse_args()

    if args.plan_step_key:
        ids = [item["evidence_id"] for item in store.list_evidence_by_plan_step(args.plan_step_key, 200)]
        stem = args.plan_step_key
    else:
        ev = store.get_evidence(args.evidence)
        if ev is None:
            print(f"evidence not found: {args.evidence}")
            return 2
        ids = store.evidence_ids_for_task(ev.get("task_id") or "") or [args.evidence]
        stem = args.evidence
    if not ids:
        print("no evidence found for the given key")
        return 2
    graph = graph_export.export(ids)

    out = Path(args.out or f"data/graphs/{stem}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"out": str(out), "stats": graph.get("stats")}, ensure_ascii=False))
    print(f"next: python -m semantica.explorer --graph {out} --port 8765")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

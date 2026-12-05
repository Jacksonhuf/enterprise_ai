"""启动 Semantica Explorer，并修复“文件加载不重建邻接表”的问题。

背景：Semantica 以 --graph 文件加载时，`ContextGraph.load_from_file` 没有重建
`_adjacency`，导致 Explorer 的“因果链”页签为空（PROV 谱系页走图遍历，正常）。
这里在**本进程内**给加载方法打补丁，不改上游代码。

用法：
    python tools/serve_semantica.py --graph data/graphs/evd_xxx.json --port 8765
    python tools/serve_semantica.py --graph ... --check   # 只校验邻接是否修好
"""
from __future__ import annotations

import argparse
import sys


def patch_adjacency() -> None:
    from semantica.context.context_graph import ContextGraph

    original = ContextGraph.load_from_file
    if getattr(original, "_de_adjacency_fix", False):
        return

    def load_from_file(self, path, format="json"):
        original(self, path, format)
        with self._lock:
            self._adjacency.clear()
            for edge in self.edges:
                if edge.source_id and edge.target_id:
                    self._adjacency[edge.source_id].append(edge)
        return None

    load_from_file._de_adjacency_fix = True  # type: ignore[attr-defined]
    ContextGraph.load_from_file = load_from_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Semantica Explorer with adjacency fix")
    parser.add_argument("--graph", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--check", action="store_true", help="只加载并检查邻居，不启动服务")
    args = parser.parse_args()

    patch_adjacency()

    if args.check:
        from semantica.context.context_graph import ContextGraph

        g = ContextGraph(advanced_analytics=False)
        g.load_from_file(args.graph)
        decisions = [nid for nid, n in g.nodes.items() if n.node_type == "decision"]
        out = {d: len(g.get_neighbors(d, hops=1)) for d in decisions}
        print({"nodes": len(g.nodes), "edges": len(g.edges), "decision_neighbors": out})
        return 0 if out and all(v > 0 for v in out.values()) else 1

    sys.argv = ["semantica-explorer", "--graph", args.graph, "--port", str(args.port),
                "--host", args.host, "--no-browser"]
    from semantica.explorer import main as explorer_main

    explorer_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

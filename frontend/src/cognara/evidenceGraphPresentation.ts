export interface EvidenceGraphNode {
  id: string;
  type: string;
  content: string;
  properties?: Record<string, unknown>;
}

export interface EvidenceGraphEdge {
  source_id: string;
  target_id: string;
  type: string;
  weight?: number;
}

export interface EvidenceGraphRef {
  evidence_id: string;
  task_id?: string;
  asset?: string;
  version?: string;
  as_of?: string;
  capability?: string;
}

export interface EvidenceGraphShape {
  contract_revision: string;
  execution_id: string;
  read_only: boolean;
  evidence_refs: EvidenceGraphRef[];
  graph: {
    nodes: EvidenceGraphNode[];
    edges: EvidenceGraphEdge[];
    refs?: EvidenceGraphRef[];
    stats?: { nodes?: number; edges?: number; evidences?: number };
  };
}

export interface EvidenceGraphView {
  contract: string;
  nodes: EvidenceGraphNode[];
  edges: EvidenceGraphEdge[];
  refs: EvidenceGraphRef[];
  nodeCount: number;
  edgeCount: number;
  readOnly: boolean;
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function text(value: unknown, fallback = "未提供"): string {
  if (value == null || value === "") return fallback;
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean")
    return String(value);
  return fallback;
}

export function evidenceGraphPresentation(
  value: unknown,
): EvidenceGraphView | null {
  const outer = record(value);
  const graph = record(outer.graph);
  if (!Object.keys(graph).length) return null;
  const nodes = list(graph.nodes)
    .map((item) => record(item))
    .filter((item) => text(item.id, "") !== "")
    .map((item) => ({
      id: text(item.id),
      type: text(item.type, "业务对象"),
      content: text(item.content, "已授权内容"),
      properties: record(item.properties),
    }));
  const edges = list(graph.edges)
    .map((item) => record(item))
    .filter(
      (item) => text(item.source_id, "") !== "" && text(item.target_id, "") !== "",
    )
    .map((item) => ({
      source_id: text(item.source_id),
      target_id: text(item.target_id),
      type: text(item.type, "关系"),
      weight: typeof item.weight === "number" ? item.weight : undefined,
    }));
  const refs = list(outer.evidence_refs).length
    ? list(outer.evidence_refs)
    : list(graph.refs);
  return {
    contract: text(outer.contract_revision, "未标版本"),
    nodes,
    edges,
    refs: refs.map((item) => record(item)).map((item) => ({
      evidence_id: text(item.evidence_id),
      task_id: item.task_id == null ? undefined : text(item.task_id),
      asset: item.asset == null ? undefined : text(item.asset),
      version: item.version == null ? undefined : text(item.version),
      as_of: item.as_of == null ? undefined : text(item.as_of),
      capability: item.capability == null ? undefined : text(item.capability),
    })),
    nodeCount: nodes.length,
    edgeCount: edges.length,
    readOnly: outer.read_only !== false,
  };
}

export function evidenceNodeLabel(node: EvidenceGraphNode): string {
  return `${node.type} · ${node.content}`;
}

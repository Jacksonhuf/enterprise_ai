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
  task_id?: string | null;
  asset?: string | null;
  version?: string | null;
  as_of?: string | null;
  capability?: string | null;
}

export interface EvidenceGraphResponseShape {
  contract_revision: "de.evidence-graph.v1";
  execution_id: string;
  evidence_refs: EvidenceGraphRef[];
  graph: {
    graph_id?: string;
    nodes: EvidenceGraphNode[];
    edges: EvidenceGraphEdge[];
    refs?: Record<string, unknown>[];
    stats?: Record<string, unknown>;
  };
  read_only: true;
}

const MAX_NODES = 40;
const MAX_EDGES = 80;

function text(value: unknown, fallback = "未提供"): string {
  if (value == null || value === "") return fallback;
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    const serialized = JSON.stringify(value);
    return serialized.length > 800 ? serialized.slice(0, 800) + "…" : serialized;
  } catch {
    return "无法展示";
  }
}

function properties(value: unknown): { label: string; value: string }[] {
  if (!value || typeof value !== "object" || Array.isArray(value)) return [];
  return Object.entries(value)
    .slice(0, 12)
    .map(([label, field]) => ({ label, value: text(field) }));
}

function node(value: unknown): EvidenceGraphNode | null {
  if (!value || typeof value !== "object") return null;
  const item = value as Partial<EvidenceGraphNode>;
  if (!item.id || !item.type || !item.content) return null;
  return {
    id: text(item.id),
    type: text(item.type),
    content: text(item.content),
    ...(item.properties && typeof item.properties === "object"
      ? { properties: item.properties }
      : {}),
  };
}

function edge(value: unknown): EvidenceGraphEdge | null {
  if (!value || typeof value !== "object") return null;
  const item = value as Partial<EvidenceGraphEdge>;
  if (!item.source_id || !item.target_id || !item.type) return null;
  return {
    source_id: text(item.source_id),
    target_id: text(item.target_id),
    type: text(item.type),
    ...(typeof item.weight === "number" ? { weight: item.weight } : {}),
  };
}

function reference(value: unknown): EvidenceGraphRef | null {
  if (!value || typeof value !== "object") return null;
  const item = value as Partial<EvidenceGraphRef>;
  if (!item.evidence_id) return null;
  return {
    evidence_id: text(item.evidence_id),
    task_id: item.task_id == null ? null : text(item.task_id),
    asset: item.asset == null ? null : text(item.asset),
    version: item.version == null ? null : text(item.version),
    as_of: item.as_of == null ? null : text(item.as_of),
    capability: item.capability == null ? null : text(item.capability),
  };
}

export function evidenceGraphPresentation(value: unknown) {
  const response =
    value && typeof value === "object"
      ? (value as Partial<EvidenceGraphResponseShape>)
      : {};
  const graph: Partial<EvidenceGraphResponseShape["graph"]> =
    response.graph && typeof response.graph === "object"
      ? response.graph
      : {};
  const rawNodes: unknown[] = Array.isArray(graph.nodes) ? graph.nodes : [];
  const nodes = rawNodes
    .map(node)
    .filter((item): item is EvidenceGraphNode => item !== null);
  const rawEdges: unknown[] = Array.isArray(graph.edges) ? graph.edges : [];
  const edges = rawEdges
    .map(edge)
    .filter((item): item is EvidenceGraphEdge => item !== null);
  const nodeMap = new Map(nodes.map((item) => [item.id, item]));
  const evidenceRefs = (Array.isArray(response.evidence_refs)
    ? response.evidence_refs
    : []
  )
    .map(reference)
    .filter((item): item is EvidenceGraphRef => item !== null);

  return {
    contractRevision: text(response.contract_revision),
    executionId: text(response.execution_id),
    graphId: text(graph.graph_id, ""),
    readOnly: response.read_only === true,
    nodes: nodes.slice(0, MAX_NODES).map((item) => ({
      id: item.id,
      type: item.type,
      content: item.content,
      properties: properties(item.properties),
    })),
    edges: edges.slice(0, MAX_EDGES).map((item) => ({
      ...item,
      source: nodeMap.get(item.source_id)?.content || item.source_id,
      target: nodeMap.get(item.target_id)?.content || item.target_id,
    })),
    evidenceRefs,
    totalNodes: nodes.length,
    totalEdges: edges.length,
    truncated: nodes.length > MAX_NODES || edges.length > MAX_EDGES,
  };
}

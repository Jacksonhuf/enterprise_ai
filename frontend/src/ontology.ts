export interface OntologyEntity {
  iri: string;
  kinds: string[];
  labels: [string, string?, string?][];
  comments: [string, string?, string?][];
  domains: string[];
  ranges: string[];
  superclasses: string[];
  restrictions: string[][];
  external_placeholder: boolean;
  annotation?: { name?: string; description?: string } | null;
}

export interface GraphNode {
  iri: string;
  name: string;
  external?: boolean;
}

export interface GraphEdge {
  source: string;
  predicate: string;
  target: string;
  kind?: string;
}

export interface InspectorItem {
  key: string;
  name: string;
  iri: string;
  description: string;
  owner?: string;
  range?: string;
  target?: string;
  source?: string;
}

export function localName(iri: string) {
  const cut = Math.max(iri.lastIndexOf("#"), iri.lastIndexOf("/"), iri.lastIndexOf(":"));
  return cut >= 0 && cut < iri.length - 1 ? iri.slice(cut + 1) : iri;
}

export function entityName(entity: OntologyEntity) {
  return entity.annotation?.name || entity.labels[0]?.[0] || localName(entity.iri);
}

export function entityDescription(entity: OntologyEntity) {
  return entity.annotation?.description || entity.comments[0]?.[0] || "";
}

export function isClass(entity: OntologyEntity) {
  return entity.kinds.includes("CLASS") || (!entity.kinds.includes("OBJECT_PROPERTY") && !entity.kinds.includes("DATATYPE_PROPERTY") && !entity.kinds.includes("ANNOTATION_PROPERTY"));
}

export function objectAttributes(objectIri: string, entities: OntologyEntity[]): InspectorItem[] {
  return entities
    .filter((entity) => entity.domains.includes(objectIri) && (entity.kinds.includes("DATATYPE_PROPERTY") || entity.kinds.includes("ANNOTATION_PROPERTY")))
    .map((entity) => ({
      key: "attr:" + entity.iri,
      name: entityName(entity),
      iri: entity.iri,
      description: entityDescription(entity),
      owner: objectIri,
      range: entity.ranges[0] || "",
    }));
}

export function objectRelations(objectIri: string, entities: OntologyEntity[], edges: GraphEdge[]): InspectorItem[] {
  const fromEdges = edges
    .filter((edge) => edge.source === objectIri || edge.target === objectIri)
    .map((edge) => {
      const predicate = entities.find((entity) => entity.iri === edge.predicate);
      return {
        key: "rel:" + edge.source + ":" + edge.predicate + ":" + edge.target,
        name: predicate ? entityName(predicate) : localName(edge.predicate),
        iri: edge.predicate,
        description: edge.kind === "PROJECTION" ? "对象属性投影" : "声明关系",
        owner: edge.source,
        range: predicate?.ranges[0] || "",
        target: edge.target,
        source: edge.source,
      };
    });
  if (fromEdges.length) return fromEdges;
  const fromProperties = entities
    .filter((entity) => entity.kinds.includes("OBJECT_PROPERTY") && entity.domains.includes(objectIri))
    .map((entity) => ({
      key: "rel:" + objectIri + ":" + entity.iri + ":" + (entity.ranges[0] || ""),
      name: entityName(entity),
      iri: entity.iri,
      description: entityDescription(entity) || "对象属性",
      owner: objectIri,
      range: entity.ranges[0] || "",
      target: entity.ranges[0] || "",
      source: objectIri,
    }));
  if (fromProperties.length) return fromProperties;
  const selected = entities.find((entity) => entity.iri === objectIri);
  return (selected?.superclasses || []).map((target) => ({
    key: "rel:" + objectIri + ":rdfs:subClassOf:" + target,
    name: "rdfs:subClassOf",
    iri: "rdfs:subClassOf",
    description: "父类声明",
    owner: objectIri,
    range: target,
    target,
    source: objectIri,
  }));
}

export function visibleSlice<T>(items: T[], expanded: boolean, limit = 4) {
  return expanded ? items : items.slice(0, limit);
}

export function toggleExpanded(current: string, next: string) {
  return current === next ? "" : next;
}

export function graphLayout(nodes: GraphNode[], selectedIri = "") {
  if (!nodes.length) return [];
  const selected = nodes.find((node) => node.iri === selectedIri) || nodes[0];
  const others = nodes.filter((node) => node.iri !== selected.iri);
  const placed = [{ ...selected, x: 320, y: 210 }];
  others.forEach((node, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / Math.max(others.length, 1);
    placed.push({
      ...node,
      x: 320 + Math.cos(angle) * 180,
      y: 210 + Math.sin(angle) * 130,
    });
  });
  return placed;
}

export function nearbyEdges(objectIri: string, edges: GraphEdge[]) {
  return edges.filter((edge) => edge.source === objectIri || edge.target === objectIri);
}

export function pageEdges(edges: GraphEdge[], page: number, size = 4) {
  const start = Math.max(0, page) * size;
  return edges.slice(start, start + size);
}

export function graphPageCount(total: number, size = 4) {
  return Math.max(1, Math.ceil(total / size));
}

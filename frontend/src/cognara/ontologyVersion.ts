export const ontologyRoot = "/assets/ontology-models";

export function ontologyVersionPath(domain: string, model: string, version: string) {
  return ontologyRoot + "/" + encodeURIComponent(domain) + "/" + encodeURIComponent(model) +
    "/versions/" + encodeURIComponent(version);
}

export type OntologyEntity = {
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
};

export function entityName(entity: OntologyEntity) {
  return entity.annotation?.name || entity.labels[0]?.[0] || entity.iri;
}

export function ontologyFocus(entity: OntologyEntity) {
  const direct = [
    ...entity.superclasses.map(target => ({ predicate: "rdfs:subClassOf", target })),
    ...entity.domains.map(target => ({ predicate: "rdfs:domain", target })),
    ...entity.ranges.map(target => ({ predicate: "rdfs:range", target })),
  ];
  if (entity.kinds.includes("OBJECT_PROPERTY") && entity.domains.length === 1 && entity.ranges.length === 1)
    return { direct, projection: { from: entity.domains[0], predicate: entity.iri, to: entity.ranges[0] } };
  return { direct, projection: null };
}

export type OntologyVersionKey = { domain: string; model: string; version: string };

export function parseOntologyVersion(value: string): OntologyVersionKey | null {
  const parts = value.trim().split("/");
  if (parts.length !== 3 || parts.some(part => !/^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/.test(part) || part.includes("..")))
    return null;
  const [domain, model, version] = parts;
  return { domain, model, version };
}

import assert from "node:assert/strict";
import { test } from "node:test";
import { ontologyFocus, ontologyVersionPath, parseOntologyVersion, type OntologyEntity } from "./ontologyVersion";

test("ontology links preserve the exact version and encode path segments", () => {
  assert.equal(ontologyVersionPath("sales", "orders+retail", "1.0"),
    "/assets/ontology-models/sales/orders%2Bretail/versions/1.0");
});

test("topology distinguishes declared structure from single-endpoint projections", () => {
  const property: OntologyEntity = {
    iri: "urn:orders:supplier", kinds: ["OBJECT_PROPERTY"], labels: [], comments: [],
    domains: ["urn:orders:Order"], ranges: ["urn:orders:Supplier"], superclasses: [],
    restrictions: [], external_placeholder: false,
  };
  assert.deepEqual(ontologyFocus(property), {
    direct: [
      { predicate: "rdfs:domain", target: "urn:orders:Order" },
      { predicate: "rdfs:range", target: "urn:orders:Supplier" },
    ],
    projection: { from: "urn:orders:Order", predicate: property.iri, to: "urn:orders:Supplier" },
  });
  assert.equal(ontologyFocus({ ...property, domains: ["urn:orders:Order", "urn:orders:Invoice"] }).projection, null);
});

test("version selectors require an exact domain, model and version", () => {
  assert.deepEqual(parseOntologyVersion("supply/orders+retail/v1.2"), {
    domain: "supply", model: "orders+retail", version: "v1.2",
  });
  for (const invalid of ["sales/orders", "sales/orders/*", "sales/orders/a..b", "sales/%2F/v1"])
    assert.equal(parseOntologyVersion(invalid), null);
});

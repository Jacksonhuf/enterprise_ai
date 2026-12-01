import assert from "node:assert/strict";
import { test } from "node:test";
import { ontologyFocus, ontologyVersionPath, type OntologyEntity } from "./ontologyVersion";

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

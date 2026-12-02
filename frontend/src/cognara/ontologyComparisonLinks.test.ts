import assert from "node:assert/strict";
import { test } from "node:test";
import { comparisonFilterQuery, comparisonReturnLocation, parseComparisonFilters } from "./ontologyComparisonLinks";

test("shareable filter parameters retain the submitted action, category and IRI query", () => {
  const filters = { action: "REMOVED", change_type: "ENTITY", query: "urn:订单:SKU+A" } as const;
  assert.deepEqual(parseComparisonFilters(comparisonFilterQuery(filters)), filters);
  assert.deepEqual(comparisonFilterQuery(parseComparisonFilters({})), {});
});

test("unknown, repeated and oversized filter values are ignored", () => {
  assert.deepEqual(parseComparisonFilters({ action: ["ADDED", "REMOVED"], changeType: "CLASS", q: "a".repeat(161) }),
    { action: "", change_type: "", query: "" });
});

test("object links return to the exact comparison with applied filters", () => {
  const current = { domain: "supply", model: "inventory", version: "2" };
  const params = { iri: "urn:item", fromBaseline: "1", fromCompare: "2", action: "ADDED", q: "item" };
  assert.deepEqual(comparisonReturnLocation(current, params), {
    path: "/assets/ontology-models/supply/inventory/versions/1",
    query: { compare: "2", action: "ADDED", q: "item" },
  });
  assert.equal(comparisonReturnLocation({ ...current, version: "3" }, params), null);
  assert.equal(comparisonReturnLocation(current, { ...params, fromBaseline: "//external.test" }), null);
  assert.equal(comparisonReturnLocation(current, { ...params, fromBaseline: ["1", "2"] }), null);
});

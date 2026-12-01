import assert from "node:assert/strict";
import { test } from "node:test";
import { comparisonFilterQuery, parseComparisonFilters } from "./ontologyComparisonLinks";

test("shareable filter parameters retain the submitted action, category and IRI query", () => {
  const filters = { action: "REMOVED", change_type: "ENTITY", query: "urn:订单:SKU+A" } as const;
  assert.deepEqual(parseComparisonFilters(comparisonFilterQuery(filters)), filters);
  assert.deepEqual(comparisonFilterQuery(parseComparisonFilters({})), {});
});

test("unknown, repeated and oversized filter values are ignored", () => {
  assert.deepEqual(parseComparisonFilters({ action: ["ADDED", "REMOVED"], changeType: "CLASS", q: "a".repeat(161) }),
    { action: "", change_type: "", query: "" });
});

import { test } from "node:test";
import assert from "node:assert/strict";
import { RequestGeneration } from "./requestGeneration";

test("request generation accepts only the latest request", () => {
  const generation = new RequestGeneration();
  const first = generation.begin();
  assert.equal(generation.isCurrent(first), true);

  const second = generation.begin();
  assert.equal(generation.isCurrent(first), false);
  assert.equal(generation.isCurrent(second), true);
});

test("invalidation rejects an in-flight request and allows a newer request", () => {
  const generation = new RequestGeneration();
  const stale = generation.begin();
  generation.invalidate();
  assert.equal(generation.isCurrent(stale), false);

  const fresh = generation.begin();
  assert.equal(generation.isCurrent(fresh), true);
});

test("disposal permanently rejects current and future requests", () => {
  const generation = new RequestGeneration();
  const current = generation.begin();
  generation.dispose();

  assert.equal(generation.isCurrent(current), false);
  assert.equal(generation.begin(), null);
});

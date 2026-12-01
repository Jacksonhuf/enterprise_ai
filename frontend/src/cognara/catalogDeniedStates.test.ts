import assert from "node:assert/strict";
import test from "node:test";
import { APIError } from "./api";
import { PagedCollection } from "./pagedCollection";

/** Catalog denied (403) must clear cards and surface an error, never empty-state copy. */
test("catalog denied clears items and keeps a retryable error message", async () => {
  const state = new PagedCollection<{ id: string }>(async () => {
    throw new APIError(403, "AUTHORIZATION_DENIED", "目录访问授权已拒绝");
  }, (item) => item.id);
  await state.reset("");
  assert.equal(state.error, "目录访问授权已拒绝");
  assert.deepEqual(state.items, []);
  assert.equal(state.nextCursor, null);
  assert.equal(state.loading, false);
  // References empty state is gated on !collection.error; denied must not look empty.
  assert.equal(Boolean(state.error) && state.items.length === 0, true);
});

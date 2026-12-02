import assert from "node:assert/strict";
import { test } from "node:test";
import { collectComparisonExport } from "./ontologyComparisonExport";

const metadata = { baseline_digest: "before", target_digest: "after", matched_count: 3 };

test("export reads every matching page from offset zero", async () => {
  const offsets: number[] = [];
  const result = await collectComparisonExport(async offset => {
    offsets.push(offset);
    return offset === 0
      ? { ...metadata, items: ["a", "b"], next_offset: 2 }
      : { ...metadata, items: ["c"], next_offset: null };
  });
  assert.deepEqual(offsets, [0, 2]);
  assert.deepEqual(result.items, ["a", "b", "c"]);
});

test("export rejects missing rows, changed metadata and invalid cursors", async () => {
  for (const page of [
    { ...metadata, items: ["a"], next_offset: null },
    { ...metadata, items: ["a"], next_offset: 2 },
    { ...metadata, matched_count: 5001, items: ["a"], next_offset: 1 },
  ]) {
    await assert.rejects(collectComparisonExport(async () => page));
  }
  await assert.rejects(collectComparisonExport(async offset => offset === 0
    ? { ...metadata, items: ["a"], next_offset: 1 }
    : { ...metadata, target_digest: "changed", items: ["b", "c"], next_offset: null }));
});

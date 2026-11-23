import { test } from "node:test";
import assert from "node:assert/strict";
import { assetCatalogMeta, assetTagLabel } from "./assetCatalogLabel";

test("assetCatalogMeta joins summary, source and revision", () => {
  assert.equal(
    assetCatalogMeta({
      summary: "供应链本体",
      data_source: "ABC_A4",
      lifecycle_revision: 3,
    }),
    "供应链本体 · ABC_A4 · 修订 3",
  );
  assert.equal(assetCatalogMeta({ summary: "仅摘要" }), "仅摘要");
});

test("assetTagLabel prefers catalog name and appends source", () => {
  assert.equal(
    assetTagLabel("a1", [{ asset_id: "a1", name: "本体", data_source: "ABC_A4", lifecycle_revision: 2 }]),
    "本体 · ABC_A4 · r2",
  );
  assert.equal(
    assetTagLabel("chip-gap-metric", [], { "chip-gap-metric": "物料原始缺口" }),
    "物料原始缺口",
  );
});

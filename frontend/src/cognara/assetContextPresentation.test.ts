import assert from "node:assert/strict";
import {
  assetContextRows,
  isAssetContextAbort,
} from "./assetContextPresentation.ts";

assert.equal(isAssetContextAbort(undefined), false);
assert.equal(isAssetContextAbort(new Error("boom")), false);
assert.equal(isAssetContextAbort(Object.assign(new Error("aborted"), { name: "AbortError" })), true);

assert.deepEqual(assetContextRows(null), []);
assert.deepEqual(assetContextRows(undefined), []);

assert.deepEqual(assetContextRows({}), [
  { key: "execution_readiness", label: "执行就绪", value: "未评估" },
]);

assert.deepEqual(
  assetContextRows({
    data_source: "ABC_A4",
    execution_readiness: "READY",
    execution_status: "COMPATIBLE",
    resolved_version: "v1",
    mapping_version: "Offline orders",
    package_digest:
      "ac677fe61ef74864b7aac954773d5a28fbe00ac09c13f6b35b038213fe7005ff",
    activation_revision: 1,
    exact_reference: {
      package_version: "v1",
      activation_revision: "9007199254740993",
      package_digest:
        "ac677fe61ef74864b7aac954773d5a28fbe00ac09c13f6b35b038213fe7005ff",
    },
    evidence_id: "ev-1",
  }),
  [
    { key: "execution_readiness", label: "执行就绪", value: "READY" },
    { key: "execution_status", label: "A4 执行上下文", value: "COMPATIBLE" },
    { key: "resolved_version", label: "解析版本", value: "v1" },
    { key: "mapping_version", label: "专业模型标签", value: "Offline orders" },
    {
      key: "package_digest",
      label: "包摘要",
      value: "ac677fe61ef7…",
    },
    { key: "activation_revision", label: "激活修订", value: "1" },
    {
      key: "exact_reference",
      label: "精确引用",
      value: "v1 · rev 9007199254740993 · ac677fe61ef7…",
    },
    { key: "evidence_id", label: "兼容证据", value: "ev-1" },
    { key: "data_source", label: "上下文来源", value: "ABC_A4" },
  ],
);

assert.deepEqual(
  assetContextRows({
    execution_readiness: "NOT_READY",
    items: [
      {
        execution_status: "NOT_READY",
        resolved_version: "v1",
        activation_revision: "9007199254740993",
      },
    ],
  }),
  [
    { key: "execution_readiness", label: "执行就绪", value: "NOT_READY" },
    { key: "execution_status", label: "A4 执行上下文", value: "NOT_READY" },
    { key: "resolved_version", label: "解析版本", value: "v1" },
    {
      key: "activation_revision",
      label: "激活修订",
      value: "9007199254740993",
    },
  ],
);

console.log("assetContextPresentation.test.ts: ok");

import assert from "node:assert/strict";
import test from "node:test";
import {
  catalogSourceLabel,
  runtimeEnvironmentNotice,
  runtimeEnvironmentTone,
} from "./runtimeStatusPresentation";

test("validation status never presents non-production data as current production", () => {
  assert.equal(runtimeEnvironmentTone("validation"), "validation");
  assert.equal(
    runtimeEnvironmentNotice(" validation "),
    "验证环境 · 非生产数据 · 数据时点以执行证据为准",
  );
  assert.doesNotMatch(runtimeEnvironmentNotice("validation"), /2026-04-02/);
});

test("only an explicit production mode uses production wording", () => {
  assert.equal(runtimeEnvironmentTone("PRODUCTION"), "production");
  assert.match(runtimeEnvironmentNotice("production"), /^生产环境/);
});

test("missing or unknown modes fail closed to an undeclared environment", () => {
  for (const mode of [undefined, null, "", " ", "staging", 1, {}]) {
    assert.equal(runtimeEnvironmentTone(mode), "unknown");
    assert.equal(
      runtimeEnvironmentNotice(mode),
      "运行环境未声明 · 请勿视为生产数据",
    );
  }
});

test("catalog source labels distinguish known authorities without inventing one", () => {
  assert.equal(catalogSourceLabel("fg_validation"), "验证目录");
  assert.equal(catalogSourceLabel("DE_BRIDGE"), "D/E 桥接目录");
  assert.equal(catalogSourceLabel("ABC_A4"), "A/B/C A4 目录");
  assert.equal(catalogSourceLabel("CONFIGURATION_INVALID"), "目录配置无效");
  assert.equal(catalogSourceLabel("unknown"), "目录来源未声明");
  assert.equal(catalogSourceLabel(undefined), "目录来源未声明");
});

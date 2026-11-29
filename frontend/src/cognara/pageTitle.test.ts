import { test } from "node:test";
import assert from "node:assert/strict";
import { pageDocumentTitle } from "./pageTitle";

test("page document titles distinguish routes and settings sections", () => {
  assert.equal(pageDocumentTitle("/apps"), "应用 · Cognara");
  assert.equal(pageDocumentTitle("/build/apps/channel-replenishment"), "应用详情 · Cognara");
  assert.equal(pageDocumentTitle("/build/apps/channel-replenishment/edit"), "应用配置 · Cognara");
  assert.equal(pageDocumentTitle("/settings/models"), "模型配置 · Cognara");
  assert.equal(pageDocumentTitle("/settings/unknown"), "设置 · Cognara");
  assert.equal(pageDocumentTitle("/apps/a/chat/s"), "应用会话 · Cognara");
});

test("unknown routes retain the platform title", () => {
  assert.equal(pageDocumentTitle("/unknown"), "Cognara · 企业认知平台");
});

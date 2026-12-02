import assert from "node:assert/strict";
import test from "node:test";
import { APIError } from "./api";
import {
  classifyPickerFailure,
  filterPickerRows,
  pickerEmptyPresentation,
} from "./editorPicker";

test("filterPickerRows matches name or description case-insensitively", () => {
  const rows = [
    { id: "a", name: "渠道库存管理制度", description: "库存口径" },
    { id: "b", name: "物料原始缺口", description: "需求减去可用量" },
  ];
  assert.deepEqual(
    filterPickerRows(rows, "不存在的资产").map((row) => row.id),
    [],
  );
  assert.deepEqual(
    filterPickerRows(rows, "缺口").map((row) => row.id),
    ["b"],
  );
  assert.deepEqual(
    filterPickerRows(rows, "  ").map((row) => row.id),
    ["a", "b"],
  );
});

test("classifyPickerFailure separates denied from retryable catalog errors", () => {
  assert.deepEqual(
    classifyPickerFailure(
      new APIError(403, "AUTHORIZATION_DENIED", "目录访问授权已拒绝"),
    ),
    {
      denied: true,
      retryable: false,
      message: "目录访问授权已拒绝",
    },
  );
  assert.deepEqual(
    classifyPickerFailure(
      new APIError(503, "CAPABILITY_UNAVAILABLE", "选择器暂不可用"),
    ),
    {
      denied: false,
      retryable: true,
      message: "选择器暂不可用",
    },
  );
  assert.equal(classifyPickerFailure(new Error("network down")).retryable, true);
});

test("pickerEmptyPresentation never treats denied as a plain empty catalog", () => {
  assert.deepEqual(
    pickerEmptyPresentation({
      loading: false,
      denied: true,
      error: "目录访问授权已拒绝",
      query: "",
      rowCount: 0,
    }),
    {
      kind: "denied",
      title: "无权发现可选项",
      description: "目录访问授权已拒绝",
      action: null,
    },
  );
  assert.equal(
    pickerEmptyPresentation({
      loading: false,
      denied: false,
      error: "选择器暂不可用",
      query: "",
      rowCount: 0,
    })?.action,
    "retry",
  );
  assert.equal(
    pickerEmptyPresentation({
      loading: false,
      denied: false,
      error: "",
      query: "不存在的资产",
      rowCount: 0,
    })?.action,
    "clear-filter",
  );
  assert.equal(
    pickerEmptyPresentation({
      loading: false,
      denied: false,
      error: "",
      query: "",
      rowCount: 0,
    })?.title,
    "暂无可选内容",
  );
  assert.equal(
    pickerEmptyPresentation({
      loading: true,
      denied: false,
      error: "",
      query: "",
      rowCount: 0,
    }),
    null,
  );
});

import assert from "node:assert/strict";
import test from "node:test";
import { serviceResultNotice } from "./serviceResultNotice";
import type { ServiceResult } from "./types";

const result = (status: ServiceResult["status"], partial_reason?: string) =>
  ({
    service_execution_id: "svc-1",
    status,
    result: null,
    step_executions: [],
    partial_reason,
  }) as ServiceResult;

test("business result notices distinguish EMPTY, PARTIAL and FAILED from SUCCESS", () => {
  assert.equal(serviceResultNotice(result("SUCCESS")), null);
  assert.deepEqual(serviceResultNotice(result("EMPTY")), {
    tone: "info",
    message: "本次查询未返回满足条件的数据。EMPTY 表示无数据，不等同于数值 0。",
  });
  assert.deepEqual(serviceResultNotice(result("PARTIAL", "第二步超时")), {
    tone: "warning",
    message: "本次结果不完整：第二步超时",
  });
  assert.deepEqual(serviceResultNotice(result("PARTIAL")), {
    tone: "warning",
    message: "本次结果不完整：提供方未返回完整结果",
  });
  assert.deepEqual(serviceResultNotice(result("FAILED")), {
    tone: "error",
    message: "业务执行失败，当前消息不包含可用结果。",
  });
});

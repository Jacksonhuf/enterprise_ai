import { test } from "node:test";
import assert from "node:assert/strict";
import {
  STOP_RECEIVING_ANNOUNCEMENT,
  STOP_RECEIVING_NOTICE,
} from "./chatStop";

test("stop receiving copy distinguishes local receipt from remote cancellation", () => {
  assert.match(STOP_RECEIVING_NOTICE, /远端执行状态未知/);
  assert.match(STOP_RECEIVING_NOTICE, /不要立即重复/);
  assert.match(STOP_RECEIVING_ANNOUNCEMENT, /不代表远端已经取消/);
  assert.doesNotMatch(STOP_RECEIVING_NOTICE, /请求失败/);
});

import { test } from "node:test";
import assert from "node:assert/strict";
import {
  STOP_RECEIVING_ANNOUNCEMENT,
  STOP_RECEIVING_NOTICE,
  remoteCancelNotice,
} from "./chatStop";

test("stop receiving copy distinguishes local receipt from remote cancellation", () => {
  assert.match(STOP_RECEIVING_NOTICE, /远端执行状态未知/);
  assert.match(STOP_RECEIVING_NOTICE, /不要立即重复/);
  assert.match(STOP_RECEIVING_ANNOUNCEMENT, /不代表远端已经取消/);
  assert.doesNotMatch(STOP_RECEIVING_NOTICE, /请求失败/);
});

test("remote cancellation status never turns accepted into a claim of termination", () => {
  assert.match(remoteCancelNotice("ACCEPTED", true), /受理不等于已经停止/);
  assert.match(remoteCancelNotice("CANCELED"), /执行已取消/);
  assert.match(remoteCancelNotice("ALREADY_TERMINAL"), /没有重新执行业务/);
  assert.match(remoteCancelNotice("NOT_SUPPORTED", true), /不能声称远端已经取消/);
  assert.match(remoteCancelNotice("UNREACHABLE"), /无法连接远端/);
  assert.equal(remoteCancelNotice("UNKNOWN"), STOP_RECEIVING_NOTICE);
  assert.match(remoteCancelNotice("UNKNOWN", true), /远端执行状态未知，可能仍在运行。/);
  assert.match(remoteCancelNotice("UNKNOWN", true), /后端保留了恢复凭据/);
});

import { test } from "node:test";
import assert from "node:assert/strict";
import {
  announceAssertive,
  announcePolite,
  clearAnnouncements,
  liveAnnouncements,
} from "./liveAnnouncements";

test("polite and assertive announcements update independent live regions", async () => {
  clearAnnouncements();
  announcePolite("正在加载");
  announceAssertive("请求失败");
  await Promise.resolve();
  assert.equal(liveAnnouncements.polite, "正在加载");
  assert.equal(liveAnnouncements.assertive, "请求失败");
});

test("newer announcements replace queued older messages", async () => {
  clearAnnouncements();
  announcePolite("旧状态");
  announcePolite("新状态");
  await Promise.resolve();
  assert.equal(liveAnnouncements.polite, "新状态");
});

test("clearing announcements invalidates queued messages", async () => {
  clearAnnouncements();
  announceAssertive("不应播报");
  clearAnnouncements();
  await Promise.resolve();
  assert.equal(liveAnnouncements.assertive, "");
  assert.equal(liveAnnouncements.polite, "");
});

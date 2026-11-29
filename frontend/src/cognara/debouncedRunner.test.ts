import { test } from "node:test";
import assert from "node:assert/strict";
import { DebouncedRunner } from "./debouncedRunner";

const wait = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

test("debounced runner coalesces rapid schedules", async () => {
  let calls = 0;
  const runner = new DebouncedRunner(8, () => { calls++; });
  runner.schedule();
  runner.schedule();
  runner.schedule();
  await wait(24);
  assert.equal(calls, 1);
});

test("debounced runner cancel prevents the pending action", async () => {
  let calls = 0;
  const runner = new DebouncedRunner(8, () => { calls++; });
  runner.schedule();
  runner.cancel();
  await wait(20);
  assert.equal(calls, 0);
});

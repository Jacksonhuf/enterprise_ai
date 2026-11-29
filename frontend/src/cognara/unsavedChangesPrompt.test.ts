import { test } from "node:test";
import assert from "node:assert/strict";
import { UnsavedChangesPrompt } from "./unsavedChangesPrompt";

test("unsaved prompt resolves only one navigation decision", async () => {
  const prompt = new UnsavedChangesPrompt();
  const pending = prompt.ask("leave");
  assert.equal(prompt.visible, true);
  assert.equal(prompt.pending, true);
  assert.equal(await prompt.ask("reload"), false);
  assert.equal(prompt.settle(true), true);
  assert.equal(await pending, true);
  assert.equal(prompt.visible, false);
  assert.equal(prompt.pending, false);
});

test("unsaved prompt can be dismissed as a cancelled action", async () => {
  const prompt = new UnsavedChangesPrompt();
  const pending = prompt.ask("reload");
  assert.equal(prompt.settle(false), true);
  assert.equal(await pending, false);
  assert.equal(prompt.settle(true), false);
});

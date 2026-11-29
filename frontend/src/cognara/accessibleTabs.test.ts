import { test } from "node:test";
import assert from "node:assert/strict";
import { nextTabIndex, panelTabIndex } from "./accessibleTabs";

test("accessible tabs wrap horizontally and vertically", () => {
  const none = () => false;
  assert.equal(nextTabIndex(2, 3, "ArrowRight", none), 0);
  assert.equal(nextTabIndex(0, 3, "ArrowLeft", none), 2);
  assert.equal(nextTabIndex(1, 3, "ArrowDown", none), 2);
  assert.equal(nextTabIndex(1, 3, "ArrowUp", none), 0);
});

test("accessible tabs skip disabled items and support Home/End", () => {
  const disabled = (index: number) => index === 1;
  assert.equal(nextTabIndex(0, 4, "ArrowRight", disabled), 2);
  assert.equal(nextTabIndex(3, 4, "ArrowLeft", disabled), 2);
  assert.equal(nextTabIndex(2, 4, "Home", disabled), 0);
  assert.equal(nextTabIndex(0, 4, "End", disabled), 3);
  assert.equal(nextTabIndex(0, 2, "ArrowRight", () => true), null);
});

test("lazy single panels bind to the selected tab instead of the first tab", () => {
  assert.equal(panelTabIndex(0, 1, 2, 1), 1);
  assert.equal(panelTabIndex(0, 2, 2, 1), 0);
  assert.equal(panelTabIndex(1, 2, 2, 1), 1);
  assert.equal(panelTabIndex(2, 2, 2, 1), -1);
  assert.equal(panelTabIndex(0, 0, 2, 1), -1);
});

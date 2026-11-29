import { test } from "node:test";
import assert from "node:assert/strict";
import { applicationListView } from "./applicationListView";

test("application list views accept only all and recent", () => {
  assert.equal(applicationListView("recent"), "recent");
  assert.equal(applicationListView("all"), "all");
  assert.equal(applicationListView(["recent"]), "all");
  assert.equal(applicationListView("unknown"), "all");
  assert.equal(applicationListView(null), "all");
});

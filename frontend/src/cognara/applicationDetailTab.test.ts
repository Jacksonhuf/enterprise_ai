import { test } from "node:test";
import assert from "node:assert/strict";
import { applicationDetailTab } from "./applicationDetailTab";

test("application detail tabs accept only overview and releases", () => {
  assert.equal(applicationDetailTab("releases"), "releases");
  assert.equal(applicationDetailTab("overview"), "overview");
  assert.equal(applicationDetailTab(["releases"]), "overview");
  assert.equal(applicationDetailTab("unknown"), "overview");
  assert.equal(applicationDetailTab(null), "overview");
});

import { test } from "node:test";
import assert from "node:assert/strict";
import { routeViewKey } from "./routeViewKey";

test("route view keys ignore tab-only query changes", () => {
  assert.equal(
    routeViewKey("/governance/operations", { tab: "status" }),
    routeViewKey("/governance/operations", { tab: "usage" }),
  );
});

test("application list view changes do not remount the page", () => {
  assert.equal(
    routeViewKey("/apps", { view: "all" }),
    routeViewKey("/apps", { view: "recent" }),
  );
  assert.notEqual(
    routeViewKey("/other", { view: "all" }),
    routeViewKey("/other", { view: "recent" }),
  );
});

test("route view keys preserve page identity query and sort unknown params", () => {
  assert.equal(
    routeViewKey("/governance/audit", {
      request_id: "req_1",
      tab: "ignored",
      filter: ["b", "a"],
    }),
    "/governance/audit?filter=b&filter=a&request_id=req_1",
  );
  assert.notEqual(
    routeViewKey("/governance/audit", { request_id: "req_1" }),
    routeViewKey("/governance/audit", { request_id: "req_2" }),
  );
});

test("route view keys keep distinct paths distinct", () => {
  assert.notEqual(
    routeViewKey("/governance/access", {}),
    routeViewKey("/governance/audit", {}),
  );
});

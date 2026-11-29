#!/usr/bin/env node
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));
const source = readFileSync(join(root, "r18-figma-route-map.json"), "utf8");
const routerSource = readFileSync(join(root, "src/cognara/router.ts"), "utf8");
const map = JSON.parse(source);
const roles = new Set(["user", "engineer", "admin"]);

assert.equal(map.schema, "COGNARA_R18_FIGMA_ROUTE_MAP_V1");
assert.equal(map.design.file_key, "ozzfbjVDKYn7Tsdw9mtbqX");
assert.equal(map.design.mode, "MANUAL_READ_ONLY_BASELINE");
assert.equal(map.design.api_sync, false);
assert.equal(map.coverage.automated_spot_slugs, 41);
assert.equal(map.coverage.design_signoff, "OPEN");
assert.equal(map.frames.length, map.coverage.bound_figma_nodes);

const nodeIds = new Set();
for (const frame of map.frames) {
  assert.match(frame.node_id, /^\d+-\d+$/);
  assert.equal(nodeIds.has(frame.node_id), false, `duplicate node ${frame.node_id}`);
  nodeIds.add(frame.node_id);
  assert.ok(frame.name.trim());
  assert.ok(frame.route.trim());
  assert.ok(frame.surface.trim());
  assert.ok(frame.roles.length > 0);
  assert.ok(frame.roles.every(role => roles.has(role)));
  assert.ok(frame.viewports.length > 0);
  assert.ok(frame.viewports.every(size =>
    Number.isInteger(size.width) &&
    Number.isInteger(size.height) &&
    size.width >= 320 &&
    size.height >= 480
  ));
  assert.ok(frame.states.length > 0);
  assert.ok(frame.code.length > 0);
  for (const file of frame.code) {
    assert.equal(existsSync(join(root, file)), true, `missing mapped code ${file}`);
  }
}

for (const required of ["4-2", "34-3404", "35-3354"]) {
  assert.equal(nodeIds.has(required), true, `required Figma node ${required} is not mapped`);
}

for (const pending of map.unmapped_routes) {
  assert.ok(pending.route.trim());
  assert.match(pending.reason, /node-id|待确认/);
  if (!pending.route.includes("*")) {
    assert.equal(
      routerSource.includes(`path: "${pending.route}"`),
      true,
      `mapped route is not declared by router.ts: ${pending.route}`,
    );
  }
}

const visibleFrameText = JSON.stringify(
  map.frames.map(({ node_id, name, route, surface, states }) => ({
    node_id,
    name,
    route,
    surface,
    states,
  })),
);
assert.doesNotMatch(visibleFrameText, /\b(?:R\d{2}|FGX-\d+|schema\d+)\b/i);

console.log(
  `OK: R18 Figma route map (${map.frames.length} bound nodes, ` +
  `${map.unmapped_routes.length} explicit unbound routes, ` +
  `${map.coverage.automated_spot_slugs} spot slugs)`,
);

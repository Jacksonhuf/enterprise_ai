#!/usr/bin/env node
import assert from "node:assert/strict";
import { existsSync, readFileSync, statSync } from "node:fs";
import { basename, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));
const source = readFileSync(join(root, "r18-figma-route-map.json"), "utf8");
const routerSource = readFileSync(join(root, "src/cognara/router.ts"), "utf8");
const declaredRoutes = new Set([
  ...[...routerSource.matchAll(/\bpath:\s*"([^"]+)"/g)].map(match => match[1]),
  ...[...routerSource.matchAll(/^\s*"(\/[^"]+)",?\s*$/gm)].map(match => match[1]),
]);
const spotManifest = JSON.parse(
  readFileSync(join(root, "r18-baselines", "manifest.json"), "utf8"),
);
const map = JSON.parse(source);
const roles = new Set(["user", "engineer", "admin"]);
const evidenceLevels = new Set([
  "LOCAL_STATIC",
  "LOCAL_UNIT",
  "LOCAL_CHROMIUM_FIXTURE",
  "REAL_COMPONENT",
  "PRODUCTION_UAT",
]);
const framesByNode = new Map();
const repositoryRoot = resolve(root, "..");

assert.equal(map.schema, "COGNARA_R18_FIGMA_ROUTE_MAP_V1");
assert.equal(map.design.file_key, "ozzfbjVDKYn7Tsdw9mtbqX");
assert.equal(map.design.mode, "MANUAL_READ_ONLY_BASELINE");
assert.equal(map.design.api_sync, false);
assert.equal(
  map.coverage.automated_spot_slugs,
  spotManifest.spots.length,
  "Figma route-map spot count must match the R18 manifest",
);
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
  assert.equal(new Set(frame.states).size, frame.states.length);
  framesByNode.set(frame.node_id, frame);
  assert.ok(frame.code.length > 0);
  for (const file of frame.code) {
    assert.equal(existsSync(join(root, file)), true, `missing mapped code ${file}`);
  }
}

assert.ok(Array.isArray(map.evidence) && map.evidence.length > 0);
for (const evidence of map.evidence) {
  const frame = framesByNode.get(evidence.frame_node_id);
  assert.ok(frame, `evidence references unknown frame ${evidence.frame_node_id}`);
  assert.ok(evidence.states.length > 0);
  assert.equal(new Set(evidence.states).size, evidence.states.length);
  for (const state of evidence.states) {
    assert.equal(
      frame.states.includes(state),
      true,
      `evidence state ${state} is not declared by frame ${frame.node_id}`,
    );
  }
  assert.equal(
    evidenceLevels.has(evidence.level),
    true,
    `unknown evidence level ${evidence.level}`,
  );
  const reportPath = resolve(root, evidence.report);
  const reportRelative = relative(repositoryRoot, reportPath).replaceAll("\\", "/");
  assert.equal(reportRelative.startsWith("../"), false, "evidence report escapes repository");
  assert.equal(existsSync(reportPath) && statSync(reportPath).isFile(), true,
    `missing evidence report ${evidence.report}`);
  const report = readFileSync(reportPath, "utf8");
  assert.ok(evidence.artifacts.length > 0, `evidence for ${frame.node_id} requires artifacts`);
  for (const artifact of evidence.artifacts) {
    const artifactPath = resolve(root, artifact);
    const artifactRelative = relative(repositoryRoot, artifactPath).replaceAll("\\", "/");
    assert.equal(artifactRelative.startsWith("../"), false, "evidence artifact escapes repository");
    assert.equal(existsSync(artifactPath) && statSync(artifactPath).isFile(), true,
      `missing evidence artifact ${artifact}`);
    assert.equal(report.includes(basename(artifactPath)), true,
      `evidence report does not reference ${basename(artifactPath)}`);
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
      declaredRoutes.has(pending.route),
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
  `${map.evidence.length} evidence sets, ` +
  `${map.unmapped_routes.length} explicit unbound routes, ` +
  `${map.coverage.automated_spot_slugs} spot slugs)`,
);

import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const sourceRoot = fileURLToPath(new URL("./src", import.meta.url));
const entry = join(sourceRoot, "main.ts");
const extensions = ["", ".ts", ".vue", ".js", ".mjs", ".svg", ".css"];

function resolveLocal(specifier, importer) {
  let base;
  if (specifier.startsWith("@/")) base = join(sourceRoot, specifier.slice(2));
  else if (specifier.startsWith("."))
    base = resolve(dirname(importer), specifier);
  else return null;

  for (const suffix of extensions) {
    const candidate = base + suffix;
    if (existsSync(candidate) && statSync(candidate).isFile()) return candidate;
  }
  for (const indexName of ["index.ts", "index.vue", "index.js", "index.mjs"]) {
    const candidate = join(base, indexName);
    if (existsSync(candidate) && statSync(candidate).isFile()) return candidate;
  }
  return false;
}

function localSpecifiers(source) {
  const found = new Set();
  const patterns = [
    /\bfrom\s+["']([^"']+)["']/g,
    /\bimport\s+["']([^"']+)["']/g,
    /\bimport\s*\(\s*["']([^"']+)["']\s*\)/g,
  ];
  for (const pattern of patterns) {
    for (const match of source.matchAll(pattern)) found.add(match[1]);
  }
  return found;
}

export function collectLocalImportClosure() {
  const seen = new Set();
  const missing = [];
  const queue = [entry];

  while (queue.length) {
    const file = queue.shift();
    if (seen.has(file)) continue;
    seen.add(file);
    if (!/\.(ts|vue)$/.test(file)) continue;

    const source = readFileSync(file, "utf8");
    for (const specifier of localSpecifiers(source)) {
      const target = resolveLocal(specifier, file);
      if (target === false) {
        missing.push({
          importer: relative(sourceRoot, file).replaceAll("\\", "/"),
          specifier,
        });
      } else if (target) {
        queue.push(target);
      }
    }
  }

  return {
    sourceRoot,
    files: [...seen].sort(),
    missing,
  };
}

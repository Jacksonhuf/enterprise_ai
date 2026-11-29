#!/usr/bin/env node
import { collectLocalImportClosure } from "./scripts-local-import-closure.mjs";

const { files, missing } = collectLocalImportClosure();

if (missing.length) {
  for (const item of missing) {
    console.error(`${item.importer}: unresolved local import ${item.specifier}`);
  }
  process.exit(1);
}

console.log(`OK: frontend entry import closure (${files.length} files)`);

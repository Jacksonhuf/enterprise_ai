export interface TtlGroups {
  objects: string[];
  dataProps: string[];
  relations: string[];
  constraints: string[];
}

export interface TtlFileCheck {
  name: string;
  ok: boolean;
  triples: number;
  issue: string;
  line?: number;
  snippet?: string;
  source?: string;
  groups?: TtlGroups;
}

const LIMITS = { files: 16, each: 512 * 1024, total: 2 * 1024 * 1024 };

function stripTurtleComment(line: string) {
  let inIri = false;
  let quote = "";
  for (let index = 0; index < line.length; index += 1) {
    const ch = line[index];
    if (quote) {
      if (ch === "\\" && index + 1 < line.length) {
        index += 1;
        continue;
      }
      if (ch === quote) quote = "";
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      continue;
    }
    if (ch === "<") inIri = true;
    if (ch === ">") inIri = false;
    if (ch === "#" && !inIri) return line.slice(0, index);
  }
  return line;
}

export function checkTtlBytes(name: string, bytes: Uint8Array): TtlFileCheck {
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    return checkTtlText(name, text, bytes.byteLength);
  } catch {
    return { name, ok: false, triples: 0, issue: "文件不是有效的 UTF-8 编码。" };
  }
}

function withoutLiteralsAndIris(line: string) {
  let out = "";
  let inIri = false;
  let quote = "";
  for (let index = 0; index < line.length; index += 1) {
    const ch = line[index];
    if (quote) {
      if (ch === "\\" && index + 1 < line.length) {
        index += 1;
        continue;
      }
      if (ch === quote) quote = "";
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      continue;
    }
    if (ch === "<") {
      inIri = true;
      continue;
    }
    if (ch === ">") {
      inIri = false;
      continue;
    }
    if (!inIri) out += ch;
  }
  return out;
}

function localToken(token: string) {
  const cut = Math.max(token.lastIndexOf("#"), token.lastIndexOf("/"), token.lastIndexOf(":"));
  return cut >= 0 ? token.slice(cut + 1) : token;
}

function classifyToken(token: string) {
  const name = localToken(token.replace(/^<|>$/g, ""));
  if (name === "Class" || token.includes("owl:Class") || token.includes("rdfs:Class")) return "objects";
  if (name === "DatatypeProperty" || token.includes("owl:DatatypeProperty")) return "dataProps";
  if (name === "ObjectProperty" || token.includes("owl:ObjectProperty")) return "relations";
  if (name === "Restriction" || name === "NodeShape" || name === "PropertyShape" || token.includes("owl:Restriction") || token.includes("sh:NodeShape") || token.includes("sh:PropertyShape")) {
    return "constraints";
  }
  return "";
}

export function classifyTtl(text: string): TtlGroups {
  const groups: TtlGroups = { objects: [], dataProps: [], relations: [], constraints: [] };
  const statements = turtleStatements(text);
  for (const statement of statements) {
    if (/^@prefix\b/i.test(statement.text) || /^PREFIX\b/.test(statement.text) || /^@base\b/i.test(statement.text) || /^BASE\b/.test(statement.text)) continue;
    const typed = statement.text.match(/^(\S+)\s+(?:a|rdf:type)\s+([^;,.]+)/);
    if (!typed) continue;
    const bucket = classifyToken(typed[2].trim());
    if (!bucket) continue;
    const label = typed[1];
    if (!groups[bucket].includes(label)) groups[bucket].push(label);
  }
  return groups;
}

function turtleStatements(text: string) {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
  const statements: { text: string; line: number; snippet: string }[] = [];
  let buffer = "";
  let start = 1;
  let snippet = "";
  let inIri = false;
  let quote = "";
  for (let index = 0; index < lines.length; index += 1) {
    const raw = stripTurtleComment(lines[index]);
    if (!buffer.trim() && raw.trim()) {
      start = index + 1;
      snippet = lines[index].trim();
    }
    for (let cursor = 0; cursor < raw.length; cursor += 1) {
      const ch = raw[cursor];
      if (quote) {
        buffer += ch;
        if (ch === "\\" && cursor + 1 < raw.length) {
          buffer += raw[cursor + 1];
          cursor += 1;
          continue;
        }
        if (ch === quote) quote = "";
        continue;
      }
      if (ch === '"' || ch === "'") {
        quote = ch;
        buffer += ch;
        continue;
      }
      if (ch === "<") inIri = true;
      if (ch === ">") inIri = false;
      buffer += ch;
      const next = raw[cursor + 1] || "";
      if (!inIri && ch === "." && (!next || /\s/.test(next))) {
        const value = buffer.trim();
        if (value) statements.push({ text: value, line: start, snippet });
        buffer = "";
        snippet = "";
      }
    }
    if (buffer && !buffer.endsWith(" ")) buffer += " ";
  }
  if (buffer.trim()) statements.push({ text: buffer.trim(), line: start, snippet: snippet || buffer.trim() });
  return statements;
}

export function checkTtlText(name: string, text: string, bytes: number): TtlFileCheck {
  if (!name.toLowerCase().endsWith(".ttl")) return { name, ok: false, triples: 0, issue: "只接受 .ttl 文件。" };
  if (bytes > LIMITS.each) return { name, ok: false, triples: 0, issue: "单个文件不能超过 512 KiB。" };
  if (!text.trim()) return { name, ok: false, triples: 0, issue: "空文件或没有三元组时请补充内容。", source: text };
  const prefixes = new Set<string>();
  let triples = 0;
  for (const statement of turtleStatements(text)) {
    const line = statement.text;
    const prefix = line.match(/^@prefix\s+([A-Za-z][\w-]*):\s+<[^>]+>\s*\.\s*$/i) || line.match(/^PREFIX\s+([A-Za-z][\w-]*):\s+<[^>]+>\s*\.?\s*$/i);
    if (prefix) {
      prefixes.add(prefix[1]);
      continue;
    }
    if (/^@base\s+<[^>]+>\s*\.\s*$/i.test(line) || /^BASE\s+<[^>]+>\s*\.?\s*$/i.test(line)) continue;
    const used = [...withoutLiteralsAndIris(line).matchAll(/\b([A-Za-z][\w-]*):/g)].map((item) => item[1]).filter((item) => item !== "http" && item !== "https");
    const missing = used.find((item) => !prefixes.has(item) && item !== "a");
    if (missing) return { name, ok: false, triples, issue: "使用了未声明前缀 " + missing + "。", line: statement.line, snippet: statement.snippet, source: text };
    if (!line.endsWith(".")) {
      return { name, ok: false, triples, issue: "这一段 Turtle 语句不完整。", line: statement.line, snippet: statement.snippet, source: text };
    }
    triples += 1;
  }
  if (!triples) return { name, ok: false, triples: 0, issue: "空文件或没有三元组时请补充内容。", source: text };
  return { name, ok: true, triples, issue: "", source: text, groups: classifyTtl(text) };
}

export function checkTtlBatch(files: { name: string; size: number }[]) {
  if (files.length > LIMITS.files) return "最多选择 16 个 TTL 文件。";
  if (files.reduce((sum, file) => sum + file.size, 0) > LIMITS.total) return "模型包合计不能超过 2 MiB。";
  const names = new Set<string>();
  for (const file of files) {
    if (names.has(file.name)) return "模型包中不能有重名文件。";
    names.add(file.name);
  }
  return "";
}

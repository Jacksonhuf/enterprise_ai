import type { replenishmentAnswer } from "./replenishmentAnswer";

type ClipboardMessage = {
  content: string;
  result?: {
    result?: {
      columns?: { name: string }[];
      rows?: unknown[][];
    } | null;
  } | null;
};

function clipboardCell(value: unknown): string {
  return String(value ?? "")
    .replace(/\r?\n/g, " ")
    .replace(/\t/g, " ");
}

export function messageClipboardText(message: ClipboardMessage, structured?: ReturnType<typeof replenishmentAnswer>): string {
  const table = message.result?.result;
  const columns = table?.columns ?? [];
  const rows = table?.rows ?? [];
  // The model's answer is always the primary content.
  const parts: string[] = [message.content.trim()];
  if (columns.length && rows.length) {
    parts.push("", "结果表");
    parts.push(columns.map((column) => clipboardCell(column.name)).join("\t"));
    rows.forEach(row => parts.push(row.map(clipboardCell).join("\t")));
  }
  if (structured) parts.push("", "口径与限制", structured.limitation);
  if (structured?.contextNote) parts.push("", "上下文范围", structured.contextNote);
  return parts.join("\n");
}

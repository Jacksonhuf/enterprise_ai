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

export function messageClipboardText(message: ClipboardMessage): string {
  const table = message.result?.result;
  const columns = table?.columns ?? [];
  const rows = table?.rows ?? [];
  if (!columns.length || !rows.length) return message.content;

  return [
    message.content.trim(),
    "",
    "结果表",
    columns.map((column) => clipboardCell(column.name)).join("\t"),
    ...rows.map((row) => row.map(clipboardCell).join("\t")),
  ].join("\n");
}

import type { Message } from "./types";

export function evidenceExecutionIDs(
  message: Pick<Message, "execution_id" | "execution_ids">,
): string[] {
  const candidates = [
    ...(Array.isArray(message.execution_ids) ? message.execution_ids : []),
    message.execution_id || "",
  ];
  const seen = new Set<string>();
  return candidates.filter((value) => {
    if (typeof value !== "string") return false;
    const id = value.trim();
    if (!id || seen.has(id)) return false;
    seen.add(id);
    return true;
  });
}

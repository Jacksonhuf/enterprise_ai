export type RovingFocusKey = "ArrowDown" | "ArrowUp" | "Home" | "End";

export function nextRovingIndex(
  current: number,
  length: number,
  key: RovingFocusKey,
): number | null {
  if (length <= 0) return null;
  if (key === "Home") return 0;
  if (key === "End") return length - 1;
  if (current < 0 || current >= length) {
    return key === "ArrowUp" ? length - 1 : 0;
  }
  return key === "ArrowDown"
    ? (current + 1) % length
    : (current - 1 + length) % length;
}

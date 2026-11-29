export function wrappedFocusIndex(
  active: number,
  count: number,
  shift: boolean,
): number {
  if (count <= 0) return -1;
  if (shift) return active <= 0 ? count - 1 : active - 1;
  return active < 0 || active >= count - 1 ? 0 : active + 1;
}

export function nextTabIndex(
  current: number,
  count: number,
  key: string,
  disabled: (index: number) => boolean,
): number | null {
  if (count <= 0) return null;
  const start = current >= 0 && current < count ? current : 0;
  const direction =
    key === "ArrowRight" || key === "ArrowDown"
      ? 1
      : key === "ArrowLeft" || key === "ArrowUp"
        ? -1
        : 0;
  const fixed = key === "Home" ? 0 : key === "End" ? count - 1 : null;
  if (fixed !== null) return disabled(fixed) ? null : fixed;
  if (direction === 0) return null;

  for (let offset = 1; offset <= count; offset++) {
    const index = (start + direction * offset + count) % count;
    if (!disabled(index)) return index;
  }
  return null;
}

export function panelTabIndex(
  panelIndex: number,
  panelCount: number,
  tabCount: number,
  activeTabIndex: number,
) {
  if (panelIndex < 0 || panelCount <= 0 || tabCount <= 0) return -1;
  if (panelCount === 1) {
    return Math.min(Math.max(activeTabIndex, 0), tabCount - 1);
  }
  return panelIndex < tabCount ? panelIndex : -1;
}

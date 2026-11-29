export function normalizeFormLabel(value: string | null | undefined) {
  return (value ?? "").replace(/\*/g, "").replace(/\s+/g, " ").trim();
}

export function labelNativeFormControls(root: ParentNode | null) {
  if (!root) return;
  for (const item of root.querySelectorAll<HTMLElement>(".t-form__item")) {
    const label = normalizeFormLabel(
      item.querySelector<HTMLElement>(".t-form__label, label")?.textContent,
    );
    const controls = [
      ...item.querySelectorAll<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>(
        "input:not([type=hidden]), textarea, select",
      ),
    ];
    if (!label || controls.length !== 1) continue;
    const control = controls[0];
    if (!control.hasAttribute("aria-label") && !control.hasAttribute("aria-labelledby")) {
      control.setAttribute("aria-label", label);
    }
  }
}

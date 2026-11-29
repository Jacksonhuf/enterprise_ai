export type UnsavedPromptReason = "leave" | "reload";

export class UnsavedChangesPrompt {
  visible = false;
  reason: UnsavedPromptReason = "leave";
  private resolver: ((allowed: boolean) => void) | null = null;

  get pending() {
    return this.resolver !== null;
  }

  ask(reason: UnsavedPromptReason): Promise<boolean> {
    if (this.resolver) return Promise.resolve(false);
    this.reason = reason;
    this.visible = true;
    return new Promise(resolve => {
      this.resolver = resolve;
    });
  }

  settle(allowed: boolean) {
    const resolve = this.resolver;
    if (!resolve) return false;
    this.resolver = null;
    this.visible = false;
    resolve(allowed);
    return true;
  }
}

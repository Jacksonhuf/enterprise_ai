export class DebouncedRunner {
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private delayMs: number,
    private run: () => void | Promise<void>,
  ) {}

  schedule(): void {
    this.cancel();
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.run();
    }, this.delayMs);
  }

  cancel(): void {
    if (this.timer === null) return;
    clearTimeout(this.timer);
    this.timer = null;
  }
}

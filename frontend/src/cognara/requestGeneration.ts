export class RequestGeneration {
  private generation = 0;
  private disposed = false;

  begin(): number | null {
    if (this.disposed) return null;
    return ++this.generation;
  }

  isCurrent(token: number | null): boolean {
    return !this.disposed && token !== null && token === this.generation;
  }

  invalidate(): void {
    this.generation++;
  }

  dispose(): void {
    this.disposed = true;
    this.generation++;
  }
}

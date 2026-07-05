// Fixture code TypeScript — imports + fonction + classe (test extracteur code).
import { readFileSync } from "fs";

export function loadConfig(path: string): string {
  return readFileSync(path, "utf-8");
}

export class Counter {
  private total = 0;

  increment(by: number): number {
    this.total += by;
    return this.total;
  }
}

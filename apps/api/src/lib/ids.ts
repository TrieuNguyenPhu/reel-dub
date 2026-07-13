import { ulid } from "ulid";

/** Generates a ULID job ID (lexicographically sortable by creation time). */
export function createJobId(now: Date = new Date()): string {
  return ulid(now.getTime());
}

export function utcNowIso(now: Date = new Date()): string {
  return now.toISOString();
}

/** Calendar month key used for quota accounting, e.g. 2026-07. */
export function currentQuotaPeriod(now: Date = new Date()): string {
  const year = now.getUTCFullYear();
  const month = String(now.getUTCMonth() + 1).padStart(2, "0");
  return `${year}-${month}`;
}

export function addSecondsIso(seconds: number, now: Date = new Date()): string {
  return new Date(now.getTime() + seconds * 1000).toISOString();
}

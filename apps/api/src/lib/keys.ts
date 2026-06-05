import { DomainError } from "./errors.js";

const UNSAFE_CHARS = /[^a-zA-Z0-9._-]+/g;

/**
 * Builds the internal source object key for a job.
 * Keys are never returned to API clients.
 */
export function buildInputObjectKey(
  userId: string,
  jobId: string,
  fileName: string,
): string {
  const safeName = sanitizeFileName(fileName);
  return `users/${userId}/jobs/${jobId}/input/${safeName}`;
}

export function buildOutputObjectKey(userId: string, jobId: string): string {
  return `users/${userId}/jobs/${jobId}/output/dubbed.mp4`;
}

export function sanitizeFileName(fileName: string): string {
  const base = fileName.trim().split(/[/\\]/).pop() ?? "";
  const cleaned = base.replace(UNSAFE_CHARS, "_").replace(/^\.+/, "");
  if (!cleaned || cleaned.length > 180) {
    throw new DomainError("VALIDATION_ERROR", "Invalid fileName");
  }
  return cleaned;
}

/** AWS Batch jobName allows [a-zA-Z0-9_-]{1,128}. */
export function batchJobNameFor(jobId: string, attempt: number): string {
  const suffix = attempt > 1 ? `-r${attempt}` : "";
  const raw = `rd-${jobId}${suffix}`;
  return raw.slice(0, 128);
}

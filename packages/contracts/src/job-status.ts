/**
 * Shared job lifecycle statuses for video localization jobs.
 * Used by API, workers, and the web client.
 */
export const JobStatus = {
  PENDING: "PENDING",
  QUEUED: "QUEUED",
  VALIDATING: "VALIDATING",
  PROCESSING: "PROCESSING",
  COMPLETED: "COMPLETED",
  /** Generic failure retained for backward-compatible clients. */
  FAILED: "FAILED",
  FAILED_VALIDATION: "FAILED_VALIDATION",
  FAILED_DOWNLOAD: "FAILED_DOWNLOAD",
  FAILED_TRANSCRIBE: "FAILED_TRANSCRIBE",
  FAILED_TRANSLATE: "FAILED_TRANSLATE",
  FAILED_TTS: "FAILED_TTS",
  FAILED_RENDER: "FAILED_RENDER",
  FAILED_UPLOAD: "FAILED_UPLOAD",
  FAILED_INTERNAL: "FAILED_INTERNAL",
  CANCELLED: "CANCELLED",
} as const;

export type JobStatus = (typeof JobStatus)[keyof typeof JobStatus];

export const FAILED_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  JobStatus.FAILED,
  JobStatus.FAILED_VALIDATION,
  JobStatus.FAILED_DOWNLOAD,
  JobStatus.FAILED_TRANSCRIBE,
  JobStatus.FAILED_TRANSLATE,
  JobStatus.FAILED_TTS,
  JobStatus.FAILED_RENDER,
  JobStatus.FAILED_UPLOAD,
  JobStatus.FAILED_INTERNAL,
]);

export const TERMINAL_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  JobStatus.COMPLETED,
  JobStatus.CANCELLED,
  ...FAILED_JOB_STATUSES,
]);

export function isFailedJobStatus(status: JobStatus): boolean {
  return FAILED_JOB_STATUSES.has(status);
}

export function isTerminalJobStatus(status: JobStatus): boolean {
  return TERMINAL_JOB_STATUSES.has(status);
}

export function isValidJobStatus(value: string): value is JobStatus {
  return Object.values(JobStatus).includes(value as JobStatus);
}

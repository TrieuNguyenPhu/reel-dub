import type { JobStatus, LanguageCode } from "@reel-dub/contracts";
import { JobStatus as JobStatusEnum } from "@reel-dub/contracts";

export function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  if (bytes < 1024 * 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

const LANGUAGE_LABELS: Record<LanguageCode, string> = {
  en: "English",
  es: "Spanish",
  fr: "French",
  de: "German",
  ja: "Japanese",
  ko: "Korean",
  zh: "Chinese",
  pt: "Portuguese",
  vi: "Vietnamese",
};

export function formatLanguage(code: LanguageCode): string {
  return LANGUAGE_LABELS[code];
}

const STATUS_LABELS: Record<JobStatus, string> = {
  [JobStatusEnum.PENDING]: "Pending",
  [JobStatusEnum.QUEUED]: "Queued",
  [JobStatusEnum.PROCESSING]: "Processing",
  [JobStatusEnum.COMPLETED]: "Completed",
  [JobStatusEnum.FAILED]: "Failed",
  [JobStatusEnum.CANCELLED]: "Cancelled",
};

export function formatJobStatus(status: JobStatus): string {
  return STATUS_LABELS[status];
}

export function formatDate(iso: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

export function formatPercent(value: number): string {
  return `${Math.round(value)}%`;
}

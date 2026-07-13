import type { JobStatus } from "./job-status.js";

/** Supported language codes for localization (ISO 639-1). */
export type LanguageCode = "en" | "es" | "fr" | "de" | "ja" | "ko" | "zh" | "pt" | "vi";

/** MVP Vietnamese TTS voice options. */
export type VoiceId = "female_standard" | "male_standard" | "female_warm";

/** Burned-in subtitle style presets. */
export type SubtitleStyle = "default" | "large" | "high_contrast";

export interface CreateJobRequest {
  /** Original display name of the uploaded video. */
  fileName: string;
  /** Declared MIME type; restricted server-side. */
  contentType: string;
  /** Declared Content-Length for the PUT; restricted server-side. */
  contentLength: number;
  /** Source language of the input audio/video. */
  sourceLanguage: LanguageCode;
  /** Target language for localization. */
  targetLanguage: LanguageCode;
  /** TTS voice identifier. */
  voice: VoiceId;
  /** Subtitle burn-in style. */
  subtitleStyle: SubtitleStyle;
}

export interface CreateJobResponse {
  jobId: string;
  status: JobStatus;
  createdAt: string;
  /** Time-limited S3 PUT URL. Never log this value. */
  uploadUrl: string;
  /** Headers the client must send on the PUT (signed). */
  uploadHeaders: {
    "Content-Type": string;
    "Content-Length": string;
  };
  /** ISO 8601 expiry of the upload URL. */
  uploadExpiresAt: string;
}

export interface CompleteUploadResponse {
  jobId: string;
  status: JobStatus;
  updatedAt: string;
}

export interface RetryJobResponse {
  jobId: string;
  status: JobStatus;
  updatedAt: string;
}

export interface DeleteJobResponse {
  jobId: string;
  status: JobStatus;
  updatedAt: string;
}

export interface DownloadJobResponse {
  /** Time-limited S3 GET URL. Never log this value. */
  downloadUrl: string;
  expiresAt: string;
}

export interface JobSummary {
  jobId: string;
  status: JobStatus;
  fileName: string;
  sourceLanguage: LanguageCode;
  targetLanguage: LanguageCode;
  voice: VoiceId;
  subtitleStyle: SubtitleStyle;
  createdAt: string;
  updatedAt: string;
  /** Optional processing stage label when available. */
  stage?: string;
  /** Optional 0–100 progress when available. */
  progress?: number;
  /** Present when status is a FAILED_* terminal state. */
  errorMessage?: string;
}

export interface GetJobResponse {
  job: JobSummary;
}

export interface ListJobsResponse {
  jobs: JobSummary[];
  nextCursor?: string;
}

export interface MeResponse {
  userId: string;
  email?: string;
}

export interface UsageResponse {
  period: string;
  used: number;
  limit: number;
  remaining: number;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
  };
}

export interface HealthResponse {
  status: "ok";
  service: string;
  timestamp: string;
}

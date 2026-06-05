import type { LanguageCode, SubtitleStyle, VoiceId } from "@reel-dub/contracts";
import type { JobStatus } from "@reel-dub/contracts";

export interface JobRecord {
  jobId: string;
  userId: string;
  status: JobStatus;
  fileName: string;
  contentType: string;
  contentLength: number;
  sourceLanguage: LanguageCode;
  targetLanguage: LanguageCode;
  voice: VoiceId;
  subtitleStyle: SubtitleStyle;
  inputObjectKey: string;
  outputObjectKey?: string;
  batchJobId?: string;
  batchJobName?: string;
  attempt: number;
  stage?: string;
  progress?: number;
  errorMessage?: string;
  createdAt: string;
  updatedAt: string;
  ttl?: number;
}

export interface UserRecord {
  userId: string;
  email?: string;
  /** Per calendar month usage counters, e.g. { "2026-07": 3 }. */
  usageByPeriod: Record<string, number>;
  createdAt: string;
  updatedAt: string;
}

export interface UsageSnapshot {
  period: string;
  used: number;
  limit: number;
  remaining: number;
}

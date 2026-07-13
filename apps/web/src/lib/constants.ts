import type { LanguageCode, SubtitleStyle, VoiceId } from "@reel-dub/contracts";

export const LANGUAGE_OPTIONS: ReadonlyArray<{ value: LanguageCode; label: string }> = [
  { value: "en", label: "English" },
  { value: "es", label: "Spanish" },
  { value: "fr", label: "French" },
  { value: "de", label: "German" },
  { value: "ja", label: "Japanese" },
  { value: "ko", label: "Korean" },
  { value: "zh", label: "Chinese" },
  { value: "pt", label: "Portuguese" },
  { value: "vi", label: "Vietnamese" },
] as const;

export const VOICE_OPTIONS: ReadonlyArray<{ value: VoiceId; label: string }> = [
  { value: "female_standard", label: "Female (standard)" },
  { value: "male_standard", label: "Male (standard)" },
  { value: "female_warm", label: "Female (warm)" },
] as const;

export const SUBTITLE_STYLE_OPTIONS: ReadonlyArray<{ value: SubtitleStyle; label: string }> = [
  { value: "default", label: "Default" },
  { value: "large", label: "Large" },
  { value: "high_contrast", label: "High contrast" },
] as const;

export const ALLOWED_VIDEO_TYPES = ["video/mp4", "video/quicktime", "video/webm"] as const;

export type AllowedVideoType = (typeof ALLOWED_VIDEO_TYPES)[number];

export const POLL_INTERVAL_MS = 3000;

export const ROUTES = {
  home: "/",
  signIn: "/sign-in/",
  signUp: "/sign-up/",
  dashboard: "/dashboard/",
  newJob: "/jobs/new/",
  jobDetails: "/jobs/details/",
  jobHistory: "/jobs/history/",
  usage: "/account/usage/",
} as const;

export function jobDetailsUrl(jobId: string): string {
  return `${ROUTES.jobDetails}?jobId=${encodeURIComponent(jobId)}`;
}

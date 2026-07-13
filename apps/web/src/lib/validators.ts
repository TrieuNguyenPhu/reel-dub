import { z } from "zod";
import type { LanguageCode, SubtitleStyle, VoiceId } from "@reel-dub/contracts";
import { ALLOWED_VIDEO_TYPES } from "./constants";
import { maxUploadBytes } from "./env";
import { formatBytes } from "./format";

const languageCodes = [
  "en",
  "es",
  "fr",
  "de",
  "ja",
  "ko",
  "zh",
  "pt",
  "vi",
] as const satisfies readonly LanguageCode[];

const voiceIds = ["female_standard", "male_standard", "female_warm"] as const satisfies readonly VoiceId[];

const subtitleStyles = ["default", "large", "high_contrast"] as const satisfies readonly SubtitleStyle[];

export const signInSchema = z.object({
  email: z.string().min(1, "Email is required").email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

export type SignInFormValues = z.infer<typeof signInSchema>;

export const signUpSchema = z
  .object({
    email: z.string().min(1, "Email is required").email("Enter a valid email address"),
    password: z.string().min(8, "Password must be at least 8 characters"),
    confirmPassword: z.string().min(1, "Confirm your password"),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match",
    path: ["confirmPassword"],
  });

export type SignUpFormValues = z.infer<typeof signUpSchema>;

export const confirmSignUpSchema = z.object({
  code: z.string().min(1, "Confirmation code is required"),
});

export type ConfirmSignUpFormValues = z.infer<typeof confirmSignUpSchema>;

export const createJobSchema = z
  .object({
    sourceLanguage: z.enum(languageCodes),
    targetLanguage: z.enum(languageCodes),
    voice: z.enum(voiceIds),
    subtitleStyle: z.enum(subtitleStyles),
  })
  .refine((data) => data.sourceLanguage !== data.targetLanguage, {
    message: "Source and target languages must differ",
    path: ["targetLanguage"],
  });

export type CreateJobFormValues = z.infer<typeof createJobSchema>;

export function validateVideoFile(file: File | null | undefined): string | null {
  if (!file) {
    return "Select a video file to upload";
  }

  if (!ALLOWED_VIDEO_TYPES.includes(file.type as (typeof ALLOWED_VIDEO_TYPES)[number])) {
    return "File must be MP4, MOV, or WebM";
  }

  if (file.size <= 0) {
    return "File is empty";
  }

  if (file.size > maxUploadBytes) {
    return `File must be smaller than ${formatBytes(maxUploadBytes)}`;
  }

  return null;
}

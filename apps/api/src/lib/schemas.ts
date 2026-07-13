import { z } from "zod";

export const languageCodeSchema = z.enum([
  "en",
  "es",
  "fr",
  "de",
  "ja",
  "ko",
  "zh",
  "pt",
  "vi",
]);

export const voiceIdSchema = z.enum([
  "female_standard",
  "male_standard",
  "female_warm",
]);

export const subtitleStyleSchema = z.enum([
  "default",
  "large",
  "high_contrast",
]);

export const createJobBodySchema = z.object({
  fileName: z.string().trim().min(1).max(255),
  contentType: z.string().trim().min(1).max(100),
  contentLength: z.number().int().positive(),
  sourceLanguage: languageCodeSchema,
  targetLanguage: languageCodeSchema,
  voice: voiceIdSchema,
  subtitleStyle: subtitleStyleSchema,
});

export const jobIdPathSchema = z.object({
  jobId: z
    .string()
    .trim()
    .min(10)
    .max(64)
    .regex(/^[0-9A-HJKMNP-TV-Z]{26}$/i, "jobId must be a ULID"),
});

export const listJobsQuerySchema = z.object({
  cursor: z.string().trim().min(1).max(2048).optional(),
  limit: z.coerce.number().int().positive().max(100).optional(),
});

export type CreateJobBody = z.infer<typeof createJobBodySchema>;

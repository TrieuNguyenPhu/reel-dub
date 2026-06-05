import { z } from "zod";

const commaSeparated = z
  .string()
  .min(1)
  .transform((value) =>
    value
      .split(",")
      .map((part) => part.trim())
      .filter((part) => part.length > 0),
  )
  .pipe(z.array(z.string().min(1)).min(1));

export const envSchema = z.object({
  MEDIA_BUCKET_NAME: z.string().min(1),
  USERS_TABLE_NAME: z.string().min(1),
  JOBS_TABLE_NAME: z.string().min(1),
  BATCH_JOB_QUEUE: z.string().min(1),
  BATCH_JOB_DEFINITION: z.string().min(1),
  INPUT_PREFIX: z.string().min(1).default("input/"),
  INTERMEDIATE_PREFIX: z.string().min(1).default("work/"),
  OUTPUT_PREFIX: z.string().min(1).default("output/"),
  COGNITO_USER_POOL_ID: z.string().min(1).optional(),
  COGNITO_CLIENT_ID: z.string().min(1).optional(),
  AWS_REGION: z.string().min(1).default("us-east-1"),
  MONTHLY_JOB_QUOTA: z.coerce.number().int().positive().default(20),
  MAX_UPLOAD_BYTES: z.coerce
    .number()
    .int()
    .positive()
    .default(500 * 1024 * 1024),
  UPLOAD_URL_EXPIRES_SECONDS: z.coerce.number().int().positive().default(900),
  DOWNLOAD_URL_EXPIRES_SECONDS: z.coerce.number().int().positive().default(900),
  ALLOWED_CONTENT_TYPES: commaSeparated.default(
    "video/mp4,video/quicktime,video/webm",
  ),
  LIST_JOBS_PAGE_SIZE: z.coerce.number().int().positive().max(100).default(20),
  AWS_CONNECT_TIMEOUT_MS: z.coerce.number().int().positive().default(3_000),
  AWS_REQUEST_TIMEOUT_MS: z.coerce.number().int().positive().default(10_000),
  AWS_MAX_ATTEMPTS: z.coerce.number().int().positive().max(5).default(3),
});

export type Env = z.infer<typeof envSchema>;

let cachedEnv: Env | undefined;

export function loadEnv(source: NodeJS.ProcessEnv = process.env): Env {
  if (cachedEnv) {
    return cachedEnv;
  }
  const parsed = envSchema.safeParse(source);
  if (!parsed.success) {
    const details = parsed.error.issues
      .map((issue) => `${issue.path.join(".")}: ${issue.message}`)
      .join("; ");
    throw new Error(`Invalid environment configuration: ${details}`);
  }
  cachedEnv = parsed.data;
  return cachedEnv;
}

/** Test helper to clear the cached env between cases. */
export function resetEnvCache(): void {
  cachedEnv = undefined;
}

import { z } from "zod";

const envSchema = z.object({
  NEXT_PUBLIC_API_BASE_URL: z.string().url(),
  NEXT_PUBLIC_COGNITO_USER_POOL_ID: z.string().min(1),
  NEXT_PUBLIC_COGNITO_CLIENT_ID: z.string().min(1),
  NEXT_PUBLIC_COGNITO_REGION: z.string().min(1),
  NEXT_PUBLIC_MAX_UPLOAD_BYTES: z.coerce.number().positive().optional(),
});

function readEnv() {
  return envSchema.parse({
    NEXT_PUBLIC_API_BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL,
    NEXT_PUBLIC_COGNITO_USER_POOL_ID: process.env.NEXT_PUBLIC_COGNITO_USER_POOL_ID,
    NEXT_PUBLIC_COGNITO_CLIENT_ID: process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID,
    NEXT_PUBLIC_COGNITO_REGION: process.env.NEXT_PUBLIC_COGNITO_REGION,
    NEXT_PUBLIC_MAX_UPLOAD_BYTES: process.env.NEXT_PUBLIC_MAX_UPLOAD_BYTES,
  });
}

export const env = readEnv();

export const maxUploadBytes = env.NEXT_PUBLIC_MAX_UPLOAD_BYTES ?? 500 * 1024 * 1024;

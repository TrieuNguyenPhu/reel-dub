import type { APIGatewayProxyEventV2, APIGatewayProxyHandlerV2 } from "aws-lambda";
import type { HealthResponse } from "@reel-dub/contracts";
import type { ZodError } from "zod";
import { createAwsClients } from "../clients/aws.js";
import { requireAuth } from "../lib/auth.js";
import { loadEnv, type Env } from "../lib/env.js";
import { DomainError } from "../lib/errors.js";
import { errorResponse, jsonResponse } from "../lib/http.js";
import {
  createJobBodySchema,
  jobIdPathSchema,
  listJobsQuerySchema,
} from "../lib/schemas.js";
import { DynamoJobsRepository } from "../repositories/jobs-repository.js";
import { DynamoUsersRepository } from "../repositories/users-repository.js";
import { AwsBatchDispatcher } from "../services/batch-dispatcher.js";
import { JobService } from "../services/job-service.js";
import { S3MediaStore } from "../services/media-store.js";

export interface AppDependencies {
  env: Env;
  jobs: JobService;
}

let cachedApp: AppDependencies | undefined;

export function createApp(env: Env = loadEnv()): AppDependencies {
  const clients = createAwsClients(env);
  const jobsRepo = new DynamoJobsRepository(clients.dynamo, env.JOBS_TABLE_NAME);
  const usersRepo = new DynamoUsersRepository(
    clients.dynamo,
    env.USERS_TABLE_NAME,
    env.JOBS_TABLE_NAME,
  );
  const media = new S3MediaStore(clients.s3, env.MEDIA_BUCKET_NAME);
  const batch = new AwsBatchDispatcher(
    clients.batch,
    env.BATCH_JOB_QUEUE,
    env.BATCH_JOB_DEFINITION,
  );

  return {
    env,
    jobs: new JobService({
      env,
      jobs: jobsRepo,
      users: usersRepo,
      media,
      batch,
    }),
  };
}

export function getApp(): AppDependencies {
  if (!cachedApp) {
    cachedApp = createApp();
  }
  return cachedApp;
}

/** Test helper to replace the singleton app. */
export function setAppForTests(app: AppDependencies | undefined): void {
  cachedApp = app;
}

export const handler: APIGatewayProxyHandlerV2 = async (event) => {
  try {
    return await route(event, getApp());
  } catch (error) {
    return errorResponse(error);
  }
};

export async function route(
  event: APIGatewayProxyEventV2,
  app: AppDependencies,
): Promise<ReturnType<typeof jsonResponse>> {
  const method = event.requestContext.http.method.toUpperCase();
  const path = normalizePath(event.rawPath || event.requestContext.http.path);

  if (method === "GET" && path === "/health") {
    const body: HealthResponse = {
      status: "ok",
      service: "reel-dub-api",
      timestamp: new Date().toISOString(),
    };
    return jsonResponse(200, body);
  }

  const auth = requireAuth(event);

  if (method === "POST" && path === "/jobs") {
    const body = parseJsonBody(event.body);
    const parsed = createJobBodySchema.safeParse(body);
    if (!parsed.success) {
      throw validationFromZod(parsed.error);
    }
    const result = await app.jobs.createJob(auth, parsed.data);
    return jsonResponse(201, result);
  }

  if (method === "GET" && path === "/jobs") {
    const parsed = listJobsQuerySchema.safeParse(event.queryStringParameters ?? {});
    if (!parsed.success) {
      throw validationFromZod(parsed.error);
    }
    const result = await app.jobs.listJobs(auth, parsed.data);
    return jsonResponse(200, result);
  }

  if (method === "GET" && path === "/me") {
    const result = await app.jobs.getMe(auth);
    return jsonResponse(200, result);
  }

  if (method === "GET" && path === "/me/usage") {
    const result = await app.jobs.getUsage(auth);
    return jsonResponse(200, result);
  }

  const jobMatch = path.match(/^\/jobs\/([^/]+)(?:\/(complete-upload|retry|download))?$/);
  if (jobMatch) {
    const pathParsed = jobIdPathSchema.safeParse({ jobId: decodeURIComponent(jobMatch[1] ?? "") });
    if (!pathParsed.success) {
      throw validationFromZod(pathParsed.error);
    }
    const { jobId } = pathParsed.data;
    const action = jobMatch[2];

    if (method === "GET" && !action) {
      const result = await app.jobs.getJob(auth, jobId);
      return jsonResponse(200, result);
    }

    if (method === "DELETE" && !action) {
      const result = await app.jobs.deleteJob(auth, jobId);
      return jsonResponse(200, result);
    }

    if (method === "POST" && action === "complete-upload") {
      const result = await app.jobs.completeUpload(auth, jobId);
      return jsonResponse(200, result);
    }

    if (method === "POST" && action === "retry") {
      const result = await app.jobs.retryJob(auth, jobId);
      return jsonResponse(200, result);
    }

    if (method === "GET" && action === "download") {
      const result = await app.jobs.getDownload(auth, jobId);
      return jsonResponse(200, result);
    }
  }

  throw new DomainError("NOT_FOUND", "Route not found");
}

function normalizePath(path: string): string {
  if (!path) {
    return "/";
  }
  const trimmed = path.replace(/\/+$/, "");
  return trimmed.length === 0 ? "/" : trimmed;
}

function parseJsonBody(raw: string | undefined): unknown {
  if (!raw) {
    return {};
  }
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    throw new DomainError("VALIDATION_ERROR", "Request body must be valid JSON");
  }
}

function validationFromZod(error: ZodError): DomainError {
  const issue = error.issues[0];
  const message = issue?.message ?? "Invalid request";
  return new DomainError("VALIDATION_ERROR", message);
}

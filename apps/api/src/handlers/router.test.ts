import { describe, expect, it, beforeEach } from "vitest";
import type { APIGatewayProxyEventV2 } from "aws-lambda";
import { JobStatus } from "@reel-dub/contracts";
import { resetEnvCache } from "../lib/env.js";
import { errorResponse } from "../lib/http.js";
import { route, setAppForTests, type AppDependencies } from "./router.js";
import { handler as healthHandler } from "./health.js";
import { describeJobProgress } from "../lib/job-helpers.js";

async function invoke(
  partial: {
    method: string;
    path: string;
    body?: unknown;
    userId?: string;
    query?: Record<string, string>;
  },
  app: AppDependencies,
) {
  try {
    return await route(event(partial), app);
  } catch (error) {
    return errorResponse(error);
  }
}

function event(partial: {
  method: string;
  path: string;
  body?: unknown;
  userId?: string;
  query?: Record<string, string>;
}): APIGatewayProxyEventV2 {
  return {
    version: "2.0",
    routeKey: `${partial.method} ${partial.path}`,
    rawPath: partial.path,
    rawQueryString: "",
    headers: {},
    queryStringParameters: partial.query,
    requestContext: {
      accountId: "1",
      apiId: "api",
      domainName: "example.com",
      domainPrefix: "example",
      http: {
        method: partial.method,
        path: partial.path,
        protocol: "HTTP/1.1",
        sourceIp: "127.0.0.1",
        userAgent: "vitest",
      },
      requestId: "req",
      routeKey: `${partial.method} ${partial.path}`,
      stage: "$default",
      time: "now",
      timeEpoch: Date.now(),
      authorizer: partial.userId
        ? {
            jwt: {
              claims: {
                sub: partial.userId,
                email: "user@example.com",
              },
            },
          }
        : undefined,
    },
    isBase64Encoded: false,
    body: partial.body === undefined ? undefined : JSON.stringify(partial.body),
  } as APIGatewayProxyEventV2;
}

describe("api router", () => {
  const jobs = {
    createJob: async () => ({
      jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
      status: JobStatus.PENDING,
      createdAt: "2026-07-14T00:00:00.000Z",
      uploadUrl: "https://upload",
      uploadHeaders: {
        "Content-Type": "video/mp4",
        "Content-Length": "10",
      },
      uploadExpiresAt: "2026-07-14T00:15:00.000Z",
    }),
    completeUpload: async () => ({
      jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
      status: JobStatus.QUEUED,
      updatedAt: "2026-07-14T00:01:00.000Z",
    }),
    listJobs: async () => ({ jobs: [] }),
    getJob: async () => ({
      job: {
        jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
        status: JobStatus.PENDING,
        fileName: "a.mp4",
        sourceLanguage: "en",
        targetLanguage: "vi",
        voice: "female_standard",
        subtitleStyle: "default",
        createdAt: "2026-07-14T00:00:00.000Z",
        updatedAt: "2026-07-14T00:00:00.000Z",
      },
    }),
    retryJob: async () => ({
      jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
      status: JobStatus.QUEUED,
      updatedAt: "2026-07-14T00:02:00.000Z",
    }),
    deleteJob: async () => ({
      jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
      status: JobStatus.CANCELLED,
      updatedAt: "2026-07-14T00:03:00.000Z",
    }),
    getDownload: async () => ({
      downloadUrl: "https://download",
      expiresAt: "2026-07-14T00:15:00.000Z",
    }),
    getMe: async () => ({ userId: "user-1", email: "user@example.com" }),
    getUsage: async () => ({
      period: "2026-07",
      used: 1,
      limit: 20,
      remaining: 19,
    }),
  };

  beforeEach(() => {
    resetEnvCache();
    setAppForTests({
      env: {} as AppDependencies["env"],
      jobs: jobs as unknown as AppDependencies["jobs"],
    });
  });

  it("serves health without auth", async () => {
    const result = await invoke({ method: "GET", path: "/health" }, {
      env: {} as AppDependencies["env"],
      jobs: jobs as unknown as AppDependencies["jobs"],
    });
    expect(result.statusCode).toBe(200);
  });

  it("requires JWT claims for protected routes", async () => {
    const result = await invoke({ method: "GET", path: "/me" }, {
      env: {} as AppDependencies["env"],
      jobs: jobs as unknown as AppDependencies["jobs"],
    });
    expect(result.statusCode).toBe(401);
  });

  it("routes job and me endpoints", async () => {
    const create = await invoke(
      {
        method: "POST",
        path: "/jobs",
        userId: "user-1",
        body: {
          fileName: "a.mp4",
          contentType: "video/mp4",
          contentLength: 10,
          sourceLanguage: "en",
          targetLanguage: "vi",
          voice: "female_standard",
          subtitleStyle: "default",
        },
      },
      {
        env: {} as AppDependencies["env"],
        jobs: jobs as unknown as AppDependencies["jobs"],
      },
    );
    expect(create.statusCode).toBe(201);

    const complete = await invoke(
      {
        method: "POST",
        path: "/jobs/01ARZ3NDEKTSV4RRFFQ69G5FAV/complete-upload",
        userId: "user-1",
      },
      {
        env: {} as AppDependencies["env"],
        jobs: jobs as unknown as AppDependencies["jobs"],
      },
    );
    expect(complete.statusCode).toBe(200);

    const usage = await invoke(
      { method: "GET", path: "/me/usage", userId: "user-1" },
      {
        env: {} as AppDependencies["env"],
        jobs: jobs as unknown as AppDependencies["jobs"],
      },
    );
    expect(usage.statusCode).toBe(200);
  });

  it("rejects invalid job ids", async () => {
    const result = await invoke(
      {
        method: "GET",
        path: "/jobs/not-a-ulid",
        userId: "user-1",
      },
      {
        env: {} as AppDependencies["env"],
        jobs: jobs as unknown as AppDependencies["jobs"],
      },
    );
    expect(result.statusCode).toBe(400);
  });
});

describe("api toolchain", () => {
  it("formats job progress helpers", () => {
    expect(describeJobProgress(JobStatus.PROCESSING)).toBe(
      "Job in progress: PROCESSING",
    );
    expect(describeJobProgress(JobStatus.COMPLETED)).toBe(
      "Job finished with status COMPLETED",
    );
  });

  it("returns a health payload from the placeholder handler", async () => {
    const result = await healthHandler({} as never, {} as never, () => undefined);
    expect(result).toBeDefined();
    if (!result || typeof result === "string") {
      throw new Error("expected API Gateway proxy result");
    }
    expect(result.statusCode).toBe(200);
  });
});

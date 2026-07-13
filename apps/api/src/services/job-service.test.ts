import { describe, expect, it, beforeEach } from "vitest";
import { JobStatus } from "@reel-dub/contracts";
import type { JobRecord, UserRecord, UsageSnapshot } from "../domain/types.js";
import { DomainError } from "../lib/errors.js";
import { resetEnvCache, loadEnv, type Env } from "../lib/env.js";
import type { JobsRepository, ListJobsPage } from "../repositories/jobs-repository.js";
import type { UsersRepository } from "../repositories/users-repository.js";
import type { BatchDispatcher, BatchSubmitResult } from "../services/batch-dispatcher.js";
import { JobService } from "../services/job-service.js";
import type { MediaStore, PresignedPut } from "../services/media-store.js";

function testEnv(overrides: Partial<Env> = {}): Env {
  resetEnvCache();
  return loadEnv({
    MEDIA_BUCKET_NAME: "media",
    USERS_TABLE_NAME: "users",
    JOBS_TABLE_NAME: "jobs",
    BATCH_JOB_QUEUE: "queue",
    BATCH_JOB_DEFINITION: "definition",
    MONTHLY_JOB_QUOTA: "2",
    MAX_UPLOAD_BYTES: String(10 * 1024 * 1024),
    ALLOWED_CONTENT_TYPES: "video/mp4,video/webm",
    UPLOAD_URL_EXPIRES_SECONDS: "900",
    DOWNLOAD_URL_EXPIRES_SECONDS: "900",
    AWS_REGION: "us-east-1",
    ...Object.fromEntries(
      Object.entries(overrides).map(([key, value]) => [key, String(value)]),
    ),
  });
}

class FakeJobsRepo implements JobsRepository {
  readonly jobs = new Map<string, JobRecord>();

  async putNewJob(job: JobRecord): Promise<void> {
    if (this.jobs.has(job.jobId)) {
      throw new DomainError("CONFLICT", "Job already exists");
    }
    this.jobs.set(job.jobId, structuredClone(job));
  }

  async getJob(jobId: string): Promise<JobRecord | null> {
    const job = this.jobs.get(jobId);
    return job ? structuredClone(job) : null;
  }

  async listJobsByUser(
    userId: string,
    options: { limit: number; cursor?: string },
  ): Promise<ListJobsPage> {
    const all = [...this.jobs.values()]
      .filter((job) => job.userId === userId)
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    return { jobs: all.slice(0, options.limit).map((job) => structuredClone(job)) };
  }

  async transitionStatus(input: {
    jobId: string;
    userId: string;
    fromStatuses: JobStatus[];
    toStatus: JobStatus;
    updatedAt: string;
    patch?: Partial<JobRecord>;
  }): Promise<JobRecord> {
    const job = this.jobs.get(input.jobId);
    if (!job || job.userId !== input.userId) {
      throw new DomainError("CONFLICT", "Job state changed");
    }
    if (!input.fromStatuses.includes(job.status)) {
      throw new DomainError("CONFLICT", "Job state changed");
    }
    const next: JobRecord = {
      ...job,
      ...input.patch,
      status: input.toStatus,
      updatedAt: input.updatedAt,
    };
    this.jobs.set(input.jobId, next);
    return structuredClone(next);
  }

  async deleteJob(jobId: string, userId: string): Promise<void> {
    const job = this.jobs.get(jobId);
    if (!job || job.userId !== userId) {
      throw new DomainError("NOT_FOUND", "Job not found");
    }
    this.jobs.delete(jobId);
  }
}

class FakeUsersRepo implements UsersRepository {
  readonly users = new Map<string, UserRecord>();
  quotaCalls = 0;

  async ensureUser(input: {
    userId: string;
    email?: string;
  }): Promise<UserRecord> {
    const existing = this.users.get(input.userId);
    if (existing) {
      return structuredClone(existing);
    }
    const record: UserRecord = {
      userId: input.userId,
      email: input.email,
      usageByPeriod: {},
      createdAt: "2026-07-01T00:00:00.000Z",
      updatedAt: "2026-07-01T00:00:00.000Z",
    };
    this.users.set(input.userId, record);
    return structuredClone(record);
  }

  async getUsage(userId: string, limit: number): Promise<UsageSnapshot> {
    const user = await this.ensureUser({ userId });
    const period = "2026-07";
    const used = user.usageByPeriod[period] ?? 0;
    return { period, used, limit, remaining: Math.max(0, limit - used) };
  }

  async createJobWithQuota(input: {
    job: JobRecord;
    monthlyLimit: number;
  }): Promise<UserRecord> {
    this.quotaCalls += 1;
    const user = await this.ensureUser({ userId: input.job.userId });
    const period = "2026-07";
    const used = user.usageByPeriod[period] ?? 0;
    if (used >= input.monthlyLimit) {
      throw new DomainError("QUOTA_EXCEEDED", "Monthly job quota exceeded");
    }
    user.usageByPeriod[period] = used + 1;
    this.users.set(user.userId, user);
    // Mimic transactional write into jobs table via service's jobs repo — service
    // already relied on users repo writing the job in production. Mirror that:
    // JobService does NOT also put the job; createJobWithQuota owns the write.
    return structuredClone(user);
  }
}

/**
 * Production createJobWithQuota also PutItems the job. Mirror that in the fake
 * by accepting a jobs backing store.
 */
class FakeUsersRepoWithJobs extends FakeUsersRepo {
  constructor(private readonly jobs: FakeJobsRepo) {
    super();
  }

  override async createJobWithQuota(input: {
    job: JobRecord;
    monthlyLimit: number;
  }): Promise<UserRecord> {
    const user = await super.createJobWithQuota(input);
    await this.jobs.putNewJob(input.job);
    return user;
  }
}

class FakeMedia implements MediaStore {
  objects = new Map<string, { contentType: string; contentLength: number }>();
  missing = new Set<string>();

  async createUploadUrl(input: {
    key: string;
    contentType: string;
    contentLength: number;
  }): Promise<PresignedPut> {
    return {
      url: `https://s3.example/${input.key}?X-Amz-Signature=test`,
      headers: {
        "Content-Type": input.contentType,
        "Content-Length": String(input.contentLength),
      },
    };
  }

  async createDownloadUrl(input: { key: string }): Promise<string> {
    return `https://s3.example/${input.key}?download=1`;
  }

  async objectExists(key: string): Promise<boolean> {
    return this.objects.has(key) && !this.missing.has(key);
  }

  async assertObjectMatches(input: {
    key: string;
    contentType: string;
    contentLength: number;
  }): Promise<void> {
    if (this.missing.has(input.key) || !this.objects.has(input.key)) {
      throw new DomainError("UPLOAD_MISSING", "Uploaded object was not found");
    }
    const object = this.objects.get(input.key)!;
    if (object.contentLength !== input.contentLength) {
      throw new DomainError("PRECONDITION_FAILED", "size mismatch");
    }
    if (object.contentType !== input.contentType) {
      throw new DomainError("PRECONDITION_FAILED", "type mismatch");
    }
  }
}

class FakeBatch implements BatchDispatcher {
  submissions: Array<{ jobId: string; attempt: number }> = [];

  async submitVideoJob(input: {
    jobId: string;
    userId: string;
    attempt: number;
    inputBucket: string;
    inputObjectKey: string;
    jobTable: string;
    sourceLanguage: string;
    targetLanguage: string;
    voice: string;
    subtitleStyle: string;
    rewriteEnabled?: boolean;
  }): Promise<BatchSubmitResult> {
    this.submissions.push({ jobId: input.jobId, attempt: input.attempt });
    return {
      batchJobId: `batch-${input.jobId}-${input.attempt}`,
      batchJobName: `rd-${input.jobId}`,
    };
  }
}

const auth = { userId: "user-1", email: "user@example.com" };

const createBody = {
  fileName: "clip.mp4",
  contentType: "video/mp4",
  contentLength: 1_024,
  sourceLanguage: "en" as const,
  targetLanguage: "vi" as const,
  voice: "female_standard" as const,
  subtitleStyle: "default" as const,
};

describe("JobService", () => {
  let jobs: FakeJobsRepo;
  let users: FakeUsersRepoWithJobs;
  let media: FakeMedia;
  let batch: FakeBatch;
  let service: JobService;

  beforeEach(() => {
    jobs = new FakeJobsRepo();
    users = new FakeUsersRepoWithJobs(jobs);
    media = new FakeMedia();
    batch = new FakeBatch();
    service = new JobService({
      env: testEnv(),
      jobs,
      users,
      media,
      batch,
      now: () => new Date("2026-07-14T00:00:00.000Z"),
      createId: () => "01ARZ3NDEKTSV4RRFFQ69G5FAV",
    });
  });

  it("creates a job with a presigned upload URL and consumes quota once", async () => {
    const result = await service.createJob(auth, createBody);

    expect(result.jobId).toBe("01ARZ3NDEKTSV4RRFFQ69G5FAV");
    expect(result.status).toBe(JobStatus.PENDING);
    expect(result.uploadUrl).toContain("https://s3.example/");
    expect(result.uploadHeaders["Content-Type"]).toBe("video/mp4");
    expect(users.quotaCalls).toBe(1);
    expect(jobs.jobs.size).toBe(1);
    const stored = jobs.jobs.get(result.jobId)!;
    expect(stored.inputObjectKey).toContain("users/user-1/jobs/");
    expect(result).not.toHaveProperty("inputObjectKey");
  });

  it("rejects disallowed content types and oversized uploads", async () => {
    await expect(
      service.createJob(auth, { ...createBody, contentType: "application/pdf" }),
    ).rejects.toMatchObject({ code: "VALIDATION_ERROR" });

    await expect(
      service.createJob(auth, {
        ...createBody,
        contentLength: 50 * 1024 * 1024,
      }),
    ).rejects.toMatchObject({ code: "VALIDATION_ERROR" });
  });

  it("enforces monthly quota", async () => {
    await service.createJob(auth, createBody);
    service = new JobService({
      env: testEnv(),
      jobs,
      users,
      media,
      batch,
      now: () => new Date("2026-07-14T00:00:00.000Z"),
      createId: () => "01ARZ3NDEKTSV4RRFFQ69G5FB0",
    });
    await service.createJob(auth, createBody);
    service = new JobService({
      env: testEnv(),
      jobs,
      users,
      media,
      batch,
      now: () => new Date("2026-07-14T00:00:00.000Z"),
      createId: () => "01ARZ3NDEKTSV4RRFFQ69G5FB1",
    });
    await expect(service.createJob(auth, createBody)).rejects.toMatchObject({
      code: "QUOTA_EXCEEDED",
    });
  });

  it("complete-upload verifies S3 then queues Batch idempotently", async () => {
    const created = await service.createJob(auth, createBody);
    const job = jobs.jobs.get(created.jobId)!;
    media.objects.set(job.inputObjectKey, {
      contentType: job.contentType,
      contentLength: job.contentLength,
    });

    const first = await service.completeUpload(auth, created.jobId);
    expect(first.status).toBe(JobStatus.QUEUED);
    expect(batch.submissions).toHaveLength(1);

    const second = await service.completeUpload(auth, created.jobId);
    expect(second.status).toBe(JobStatus.QUEUED);
    expect(batch.submissions).toHaveLength(1);
  });

  it("complete-upload fails when the object is missing", async () => {
    const created = await service.createJob(auth, createBody);
    await expect(service.completeUpload(auth, created.jobId)).rejects.toMatchObject({
      code: "UPLOAD_MISSING",
    });
    expect(batch.submissions).toHaveLength(0);
  });

  it("hides other users' jobs", async () => {
    const created = await service.createJob(auth, createBody);
    await expect(
      service.getJob({ userId: "other-user" }, created.jobId),
    ).rejects.toMatchObject({ code: "NOT_FOUND" });
  });

  it("retries failed jobs without consuming additional quota", async () => {
    const created = await service.createJob(auth, createBody);
    const job = jobs.jobs.get(created.jobId)!;
    media.objects.set(job.inputObjectKey, {
      contentType: job.contentType,
      contentLength: job.contentLength,
    });
    job.status = JobStatus.FAILED;
    job.errorMessage = "boom";
    jobs.jobs.set(job.jobId, job);

    const beforeQuota = users.quotaCalls;
    const retried = await service.retryJob(auth, created.jobId);
    expect(retried.status).toBe(JobStatus.QUEUED);
    expect(batch.submissions).toHaveLength(1);
    expect(users.quotaCalls).toBe(beforeQuota);
  });

  it("issues download URLs only for completed jobs", async () => {
    const created = await service.createJob(auth, createBody);
    await expect(service.getDownload(auth, created.jobId)).rejects.toMatchObject({
      code: "PRECONDITION_FAILED",
    });

    const job = jobs.jobs.get(created.jobId)!;
    job.status = JobStatus.COMPLETED;
    job.outputObjectKey = `users/${job.userId}/jobs/${job.jobId}/output/dubbed.mp4`;
    jobs.jobs.set(job.jobId, job);
    media.objects.set(job.outputObjectKey, {
      contentType: "video/mp4",
      contentLength: 10,
    });

    const download = await service.getDownload(auth, created.jobId);
    expect(download.downloadUrl).toContain("download=1");
    expect(download.expiresAt).toBe("2026-07-14T00:15:00.000Z");
    expect(download).not.toHaveProperty("outputObjectKey");
  });
});

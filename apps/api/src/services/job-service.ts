import {
  JobStatus,
  isFailedJobStatus,
  isTerminalJobStatus,
} from "@reel-dub/contracts";
import type {
  CompleteUploadResponse,
  CreateJobResponse,
  DeleteJobResponse,
  DownloadJobResponse,
  GetJobResponse,
  JobSummary,
  ListJobsResponse,
  MeResponse,
  RetryJobResponse,
  UsageResponse,
} from "@reel-dub/contracts";
import type { JobRecord } from "../domain/types.js";
import type { Env } from "../lib/env.js";
import { DomainError } from "../lib/errors.js";
import type { AuthContext } from "../lib/auth.js";
import { addSecondsIso, createJobId, utcNowIso } from "../lib/ids.js";
import { buildInputObjectKey, buildOutputObjectKey } from "../lib/keys.js";
import type { CreateJobBody } from "../lib/schemas.js";
import type { JobsRepository } from "../repositories/jobs-repository.js";
import type { UsersRepository } from "../repositories/users-repository.js";
import type { BatchDispatcher } from "./batch-dispatcher.js";
import type { MediaStore } from "./media-store.js";

export interface JobServiceDeps {
  env: Env;
  jobs: JobsRepository;
  users: UsersRepository;
  media: MediaStore;
  batch: BatchDispatcher;
  now?: () => Date;
  createId?: () => string;
}

export class JobService {
  private readonly now: () => Date;
  private readonly createId: () => string;

  constructor(private readonly deps: JobServiceDeps) {
    this.now = deps.now ?? (() => new Date());
    this.createId = deps.createId ?? (() => createJobId(this.now()));
  }

  async createJob(
    auth: AuthContext,
    body: CreateJobBody,
  ): Promise<CreateJobResponse> {
    this.assertUploadConstraints(body);

    const now = this.now();
    const jobId = this.createId();
    const createdAt = utcNowIso(now);
    const inputObjectKey = buildInputObjectKey(
      auth.userId,
      jobId,
      body.fileName,
    );

    const job: JobRecord = {
      jobId,
      userId: auth.userId,
      status: JobStatus.PENDING,
      fileName: body.fileName,
      contentType: body.contentType,
      contentLength: body.contentLength,
      sourceLanguage: body.sourceLanguage,
      targetLanguage: body.targetLanguage,
      voice: body.voice,
      subtitleStyle: body.subtitleStyle,
      inputObjectKey,
      attempt: 1,
      createdAt,
      updatedAt: createdAt,
    };

    await this.deps.users.createJobWithQuota({
      job,
      email: auth.email,
      monthlyLimit: this.deps.env.MONTHLY_JOB_QUOTA,
      now,
    });

    const upload = await this.deps.media.createUploadUrl({
      key: inputObjectKey,
      contentType: body.contentType,
      contentLength: body.contentLength,
      expiresInSeconds: this.deps.env.UPLOAD_URL_EXPIRES_SECONDS,
    });

    return {
      jobId,
      status: JobStatus.PENDING,
      createdAt,
      uploadUrl: upload.url,
      uploadHeaders: upload.headers,
      uploadExpiresAt: addSecondsIso(
        this.deps.env.UPLOAD_URL_EXPIRES_SECONDS,
        now,
      ),
    };
  }

  async completeUpload(
    auth: AuthContext,
    jobId: string,
  ): Promise<CompleteUploadResponse> {
    const job = await this.requireOwnedJob(jobId, auth.userId);

    if (
      job.status === JobStatus.QUEUED ||
      job.status === JobStatus.VALIDATING ||
      job.status === JobStatus.PROCESSING ||
      job.status === JobStatus.COMPLETED
    ) {
      return {
        jobId: job.jobId,
        status: job.status,
        updatedAt: job.updatedAt,
      };
    }

    if (job.status !== JobStatus.PENDING) {
      throw new DomainError(
        "CONFLICT",
        `Cannot complete upload for job in status ${job.status}`,
      );
    }

    await this.deps.media.assertObjectMatches({
      key: job.inputObjectKey,
      contentType: job.contentType,
      contentLength: job.contentLength,
    });

    const submission = await this.deps.batch.submitVideoJob({
      jobId: job.jobId,
      userId: job.userId,
      attempt: job.attempt,
      inputBucket: this.deps.env.MEDIA_BUCKET_NAME,
      inputObjectKey: job.inputObjectKey,
      jobTable: this.deps.env.JOBS_TABLE_NAME,
      sourceLanguage: job.sourceLanguage,
      targetLanguage: job.targetLanguage,
      voice: job.voice,
      subtitleStyle: job.subtitleStyle,
      rewriteEnabled: false,
    });

    const updatedAt = utcNowIso(this.now());

    try {
      const updated = await this.deps.jobs.transitionStatus({
        jobId: job.jobId,
        userId: auth.userId,
        fromStatuses: [JobStatus.PENDING],
        toStatus: JobStatus.QUEUED,
        updatedAt,
        patch: {
          batchJobId: submission.batchJobId,
          batchJobName: submission.batchJobName,
          errorMessage: "",
        },
      });

      return {
        jobId: updated.jobId,
        status: updated.status,
        updatedAt: updated.updatedAt,
      };
    } catch (error) {
      if (error instanceof DomainError && error.code === "CONFLICT") {
        const current = await this.requireOwnedJob(jobId, auth.userId);
        if (
          current.status === JobStatus.QUEUED ||
          current.status === JobStatus.VALIDATING ||
          current.status === JobStatus.PROCESSING ||
          current.status === JobStatus.COMPLETED
        ) {
          return {
            jobId: current.jobId,
            status: current.status,
            updatedAt: current.updatedAt,
          };
        }
      }
      throw error;
    }
  }

  async listJobs(
    auth: AuthContext,
    options: { cursor?: string; limit?: number },
  ): Promise<ListJobsResponse> {
    const page = await this.deps.jobs.listJobsByUser(auth.userId, {
      limit: options.limit ?? this.deps.env.LIST_JOBS_PAGE_SIZE,
      cursor: options.cursor,
    });

    return {
      jobs: page.jobs.map(toJobSummary),
      nextCursor: page.nextCursor,
    };
  }

  async getJob(auth: AuthContext, jobId: string): Promise<GetJobResponse> {
    const job = await this.requireOwnedJob(jobId, auth.userId);
    return { job: toJobSummary(job) };
  }

  async retryJob(auth: AuthContext, jobId: string): Promise<RetryJobResponse> {
    const job = await this.requireOwnedJob(jobId, auth.userId);

    if (!isFailedJobStatus(job.status)) {
      throw new DomainError(
        "CONFLICT",
        "Only failed jobs can be retried",
      );
    }

    await this.deps.media.assertObjectMatches({
      key: job.inputObjectKey,
      contentType: job.contentType,
      contentLength: job.contentLength,
    });

    const attempt = job.attempt + 1;
    const submission = await this.deps.batch.submitVideoJob({
      jobId: job.jobId,
      userId: job.userId,
      attempt,
      inputBucket: this.deps.env.MEDIA_BUCKET_NAME,
      inputObjectKey: job.inputObjectKey,
      jobTable: this.deps.env.JOBS_TABLE_NAME,
      sourceLanguage: job.sourceLanguage,
      targetLanguage: job.targetLanguage,
      voice: job.voice,
      subtitleStyle: job.subtitleStyle,
      rewriteEnabled: false,
    });

    const updatedAt = utcNowIso(this.now());
    const updated = await this.deps.jobs.transitionStatus({
      jobId: job.jobId,
      userId: auth.userId,
      fromStatuses: [job.status],
      toStatus: JobStatus.QUEUED,
      updatedAt,
      patch: {
        attempt,
        batchJobId: submission.batchJobId,
        batchJobName: submission.batchJobName,
        errorMessage: "",
        progress: 0,
        stage: "queued",
      },
    });

    return {
      jobId: updated.jobId,
      status: updated.status,
      updatedAt: updated.updatedAt,
    };
  }

  async deleteJob(
    auth: AuthContext,
    jobId: string,
  ): Promise<DeleteJobResponse> {
    const job = await this.requireOwnedJob(jobId, auth.userId);

    if (
      job.status === JobStatus.VALIDATING ||
      job.status === JobStatus.PROCESSING
    ) {
      throw new DomainError(
        "CONFLICT",
        "Cannot delete a job that is currently processing",
      );
    }

    if (job.status === JobStatus.CANCELLED) {
      return {
        jobId: job.jobId,
        status: job.status,
        updatedAt: job.updatedAt,
      };
    }

    if (isTerminalJobStatus(job.status) && job.status === JobStatus.COMPLETED) {
      // Soft-cancel completed jobs is not allowed; retain history.
      throw new DomainError("CONFLICT", "Completed jobs cannot be cancelled");
    }

    const updatedAt = utcNowIso(this.now());
    const updated = await this.deps.jobs.transitionStatus({
      jobId: job.jobId,
      userId: auth.userId,
      fromStatuses: [
        JobStatus.PENDING,
        JobStatus.QUEUED,
        JobStatus.FAILED,
        JobStatus.FAILED_VALIDATION,
        JobStatus.FAILED_DOWNLOAD,
        JobStatus.FAILED_TRANSCRIBE,
        JobStatus.FAILED_TRANSLATE,
        JobStatus.FAILED_TTS,
        JobStatus.FAILED_RENDER,
        JobStatus.FAILED_UPLOAD,
        JobStatus.FAILED_INTERNAL,
      ],
      toStatus: JobStatus.CANCELLED,
      updatedAt,
    });

    return {
      jobId: updated.jobId,
      status: updated.status,
      updatedAt: updated.updatedAt,
    };
  }

  async getDownload(
    auth: AuthContext,
    jobId: string,
  ): Promise<DownloadJobResponse> {
    const job = await this.requireOwnedJob(jobId, auth.userId);

    if (job.status !== JobStatus.COMPLETED) {
      throw new DomainError(
        "PRECONDITION_FAILED",
        "Download is available only after the job completes",
      );
    }

    const key = job.outputObjectKey ?? buildOutputObjectKey(job.userId, job.jobId);
    const exists = await this.deps.media.objectExists(key);
    if (!exists) {
      throw new DomainError("NOT_FOUND", "Output media is not available");
    }

    const expiresInSeconds = this.deps.env.DOWNLOAD_URL_EXPIRES_SECONDS;
    const now = this.now();
    const downloadUrl = await this.deps.media.createDownloadUrl({
      key,
      expiresInSeconds,
    });

    return {
      downloadUrl,
      expiresAt: addSecondsIso(expiresInSeconds, now),
    };
  }

  async getMe(auth: AuthContext): Promise<MeResponse> {
    const user = await this.deps.users.ensureUser({
      userId: auth.userId,
      email: auth.email,
      now: this.now(),
    });
    return {
      userId: user.userId,
      email: user.email ?? auth.email,
    };
  }

  async getUsage(auth: AuthContext): Promise<UsageResponse> {
    return this.deps.users.getUsage(
      auth.userId,
      this.deps.env.MONTHLY_JOB_QUOTA,
      this.now(),
    );
  }

  private assertUploadConstraints(body: CreateJobBody): void {
    const allowed = new Set(
      this.deps.env.ALLOWED_CONTENT_TYPES.map((value) => value.toLowerCase()),
    );
    if (!allowed.has(body.contentType.toLowerCase())) {
      throw new DomainError(
        "VALIDATION_ERROR",
        "contentType is not allowed",
      );
    }
    if (body.contentLength > this.deps.env.MAX_UPLOAD_BYTES) {
      throw new DomainError(
        "VALIDATION_ERROR",
        "contentLength exceeds the maximum upload size",
      );
    }
  }

  private async requireOwnedJob(
    jobId: string,
    userId: string,
  ): Promise<JobRecord> {
    const job = await this.deps.jobs.getJob(jobId);
    if (!job || job.userId !== userId) {
      // Hide existence of other users' jobs.
      throw new DomainError("NOT_FOUND", "Job not found");
    }
    return job;
  }
}

function toJobSummary(job: JobRecord): JobSummary {
  return {
    jobId: job.jobId,
    status: job.status,
    fileName: job.fileName,
    sourceLanguage: job.sourceLanguage,
    targetLanguage: job.targetLanguage,
    voice: job.voice,
    subtitleStyle: job.subtitleStyle,
    createdAt: job.createdAt,
    updatedAt: job.updatedAt,
    stage: job.stage,
    progress: job.progress,
    errorMessage: job.errorMessage || undefined,
  };
}

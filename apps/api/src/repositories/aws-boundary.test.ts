import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ConditionalCheckFailedException,
  TransactionCanceledException,
} from "@aws-sdk/client-dynamodb";
import { JobStatus } from "@reel-dub/contracts";
import type { JobRecord } from "../domain/types.js";
import { DomainError } from "../lib/errors.js";
import { DynamoJobsRepository } from "../repositories/jobs-repository.js";
import { DynamoUsersRepository } from "../repositories/users-repository.js";

function jobFixture(overrides: Partial<JobRecord> = {}): JobRecord {
  return {
    jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
    userId: "user-1",
    status: JobStatus.PENDING,
    fileName: "clip.mp4",
    contentType: "video/mp4",
    contentLength: 1024,
    sourceLanguage: "en",
    targetLanguage: "vi",
    voice: "female_standard",
    subtitleStyle: "default",
    inputObjectKey: "users/user-1/jobs/01ARZ3NDEKTSV4RRFFQ69G5FAV/input/clip.mp4",
    attempt: 1,
    createdAt: "2026-07-14T00:00:00.000Z",
    updatedAt: "2026-07-14T00:00:00.000Z",
    ...overrides,
  };
}

describe("DynamoJobsRepository (AWS boundary)", () => {
  const send = vi.fn();
  const dynamo = { send } as never;
  let repo: DynamoJobsRepository;

  beforeEach(() => {
    send.mockReset();
    repo = new DynamoJobsRepository(dynamo, "jobs-table");
  });

  it("puts a job with attribute_not_exists condition", async () => {
    send.mockResolvedValueOnce({});
    const job = jobFixture();
    await repo.putNewJob(job);
    expect(send).toHaveBeenCalledTimes(1);
    const command = send.mock.calls[0]?.[0] as {
      input: {
        TableName: string;
        ConditionExpression?: string;
        Item: JobRecord;
      };
    };
    expect(command.input.TableName).toBe("jobs-table");
    expect(command.input.ConditionExpression).toContain("attribute_not_exists(jobId)");
    expect(command.input.Item.jobId).toBe(job.jobId);
  });

  it("maps ConditionalCheckFailedException on put to CONFLICT", async () => {
    send.mockRejectedValueOnce(
      new ConditionalCheckFailedException({ message: "exists", $metadata: {} }),
    );
    await expect(repo.putNewJob(jobFixture())).rejects.toBeInstanceOf(DomainError);
  });

  it("queries the userId-createdAt GSI and encodes cursors", async () => {
    send.mockResolvedValueOnce({
      Items: [jobFixture()],
      LastEvaluatedKey: {
        jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
        userId: "user-1",
        createdAt: "2026-07-14T00:00:00.000Z",
      },
    });

    const page = await repo.listJobsByUser("user-1", { limit: 10 });
    expect(page.jobs).toHaveLength(1);
    expect(page.nextCursor).toBeTypeOf("string");

    const command = send.mock.calls[0]?.[0] as {
      input: { IndexName?: string; ScanIndexForward?: boolean };
    };
    expect(command.input.IndexName).toBe("userId-createdAt-index");
    expect(command.input.ScanIndexForward).toBe(false);
  });

  it("transitions status with ownership and from-status conditions", async () => {
    send.mockResolvedValueOnce({
      Attributes: jobFixture({ status: JobStatus.QUEUED }),
    });

    const updated = await repo.transitionStatus({
      jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
      userId: "user-1",
      fromStatuses: [JobStatus.PENDING],
      toStatus: JobStatus.QUEUED,
      updatedAt: "2026-07-14T00:01:00.000Z",
      patch: { batchJobId: "batch-1" },
    });

    expect(updated.status).toBe(JobStatus.QUEUED);
    const command = send.mock.calls[0]?.[0] as {
      input: {
        ConditionExpression?: string;
        UpdateExpression?: string;
      };
    };
    expect(command.input.ConditionExpression).toContain("#userId = :userId");
    expect(command.input.ConditionExpression).toContain("#status IN");
    expect(command.input.UpdateExpression).toContain("batchJobId");
  });
});

describe("DynamoUsersRepository (AWS boundary)", () => {
  const send = vi.fn();
  const dynamo = { send } as never;
  let repo: DynamoUsersRepository;

  beforeEach(() => {
    send.mockReset();
    repo = new DynamoUsersRepository(dynamo, "users-table", "jobs-table");
  });

  it("transacts quota ADD with job PutItem", async () => {
    // ensureUser get → miss → put
    send
      .mockResolvedValueOnce({ Item: undefined })
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({
        Item: {
          userId: "user-1",
          usageByPeriod: { "2026-07": 1 },
          createdAt: "2026-07-14T00:00:00.000Z",
          updatedAt: "2026-07-14T00:00:00.000Z",
        },
      });

    await repo.createJobWithQuota({
      job: jobFixture(),
      monthlyLimit: 20,
      now: new Date("2026-07-14T00:00:00.000Z"),
    });

    const tx = send.mock.calls.find((call) => {
      const command = call[0] as { input?: { TransactItems?: unknown[] } };
      return Array.isArray(command.input?.TransactItems);
    })?.[0] as {
      input: {
        TransactItems: Array<{
          Update?: {
            UpdateExpression?: string;
            ConditionExpression?: string;
          };
          Put?: {
            ConditionExpression?: string;
            Item: JobRecord;
          };
        }>;
      };
    };

    expect(tx.input.TransactItems).toHaveLength(2);
    expect(tx.input.TransactItems[0]?.Update?.UpdateExpression).toContain(
      "ADD usageByPeriod.#period :one",
    );
    expect(tx.input.TransactItems[0]?.Update?.ConditionExpression).toContain(
      "usageByPeriod.#period < :limit",
    );
    expect(tx.input.TransactItems[1]?.Put?.ConditionExpression).toContain(
      "attribute_not_exists(jobId)",
    );
  });

  it("maps quota conditional failures to QUOTA_EXCEEDED", async () => {
    send
      .mockResolvedValueOnce({
        Item: {
          userId: "user-1",
          usageByPeriod: { "2026-07": 20 },
          createdAt: "2026-07-14T00:00:00.000Z",
          updatedAt: "2026-07-14T00:00:00.000Z",
        },
      })
      .mockRejectedValueOnce(
        new TransactionCanceledException({
          message: "canceled",
          $metadata: {},
          CancellationReasons: [{ Code: "ConditionalCheckFailed" }, { Code: "None" }],
        }),
      );

    await expect(
      repo.createJobWithQuota({
        job: jobFixture(),
        monthlyLimit: 20,
        now: new Date("2026-07-14T00:00:00.000Z"),
      }),
    ).rejects.toMatchObject({ code: "QUOTA_EXCEEDED" });
  });
});

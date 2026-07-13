import {
  ConditionalCheckFailedException,
  TransactionCanceledException,
} from "@aws-sdk/client-dynamodb";
import {
  DeleteCommand,
  GetCommand,
  PutCommand,
  QueryCommand,
  UpdateCommand,
  type DynamoDBDocumentClient,
} from "@aws-sdk/lib-dynamodb";
import { JobStatus } from "@reel-dub/contracts";
import type { JobRecord } from "../domain/types.js";
import { DomainError } from "../lib/errors.js";

export interface ListJobsPage {
  jobs: JobRecord[];
  nextCursor?: string;
}

export interface JobsRepository {
  putNewJob(job: JobRecord): Promise<void>;
  getJob(jobId: string): Promise<JobRecord | null>;
  listJobsByUser(
    userId: string,
    options: { limit: number; cursor?: string },
  ): Promise<ListJobsPage>;
  transitionStatus(input: {
    jobId: string;
    userId: string;
    fromStatuses: JobStatus[];
    toStatus: JobStatus;
    updatedAt: string;
    patch?: Partial<
      Pick<
        JobRecord,
        | "batchJobId"
        | "batchJobName"
        | "attempt"
        | "outputObjectKey"
        | "errorMessage"
        | "stage"
        | "progress"
      >
    >;
  }): Promise<JobRecord>;
  deleteJob(jobId: string, userId: string): Promise<void>;
}

export class DynamoJobsRepository implements JobsRepository {
  constructor(
    private readonly dynamo: DynamoDBDocumentClient,
    private readonly tableName: string,
  ) {}

  async putNewJob(job: JobRecord): Promise<void> {
    try {
      await this.dynamo.send(
        new PutCommand({
          TableName: this.tableName,
          Item: job,
          ConditionExpression: "attribute_not_exists(jobId)",
        }),
      );
    } catch (error) {
      if (error instanceof ConditionalCheckFailedException) {
        throw new DomainError("CONFLICT", "Job already exists");
      }
      throw error;
    }
  }

  async getJob(jobId: string): Promise<JobRecord | null> {
    const result = await this.dynamo.send(
      new GetCommand({
        TableName: this.tableName,
        Key: { jobId },
        ConsistentRead: true,
      }),
    );
    if (!result.Item) {
      return null;
    }
    return result.Item as JobRecord;
  }

  async listJobsByUser(
    userId: string,
    options: { limit: number; cursor?: string },
  ): Promise<ListJobsPage> {
    const exclusiveStartKey = options.cursor
      ? decodeCursor(options.cursor)
      : undefined;

    const result = await this.dynamo.send(
      new QueryCommand({
        TableName: this.tableName,
        IndexName: "userId-createdAt-index",
        KeyConditionExpression: "userId = :userId",
        ExpressionAttributeValues: {
          ":userId": userId,
        },
        ScanIndexForward: false,
        Limit: options.limit,
        ExclusiveStartKey: exclusiveStartKey,
      }),
    );

    return {
      jobs: (result.Items ?? []) as JobRecord[],
      nextCursor: result.LastEvaluatedKey
        ? encodeCursor(result.LastEvaluatedKey)
        : undefined,
    };
  }

  async transitionStatus(input: {
    jobId: string;
    userId: string;
    fromStatuses: JobStatus[];
    toStatus: JobStatus;
    updatedAt: string;
    patch?: Partial<
      Pick<
        JobRecord,
        | "batchJobId"
        | "batchJobName"
        | "attempt"
        | "outputObjectKey"
        | "errorMessage"
        | "stage"
        | "progress"
      >
    >;
  }): Promise<JobRecord> {
    const names: Record<string, string> = {
      "#status": "status",
      "#userId": "userId",
    };
    const values: Record<string, unknown> = {
      ":toStatus": input.toStatus,
      ":updatedAt": input.updatedAt,
      ":userId": input.userId,
    };

    const setParts = ["#status = :toStatus", "updatedAt = :updatedAt"];
    const statusPlaceholders = input.fromStatuses.map((status, index) => {
      const key = `:from${index}`;
      values[key] = status;
      return key;
    });

    if (input.patch?.batchJobId !== undefined) {
      setParts.push("batchJobId = :batchJobId");
      values[":batchJobId"] = input.patch.batchJobId;
    }
    if (input.patch?.batchJobName !== undefined) {
      setParts.push("batchJobName = :batchJobName");
      values[":batchJobName"] = input.patch.batchJobName;
    }
    if (input.patch?.attempt !== undefined) {
      setParts.push("attempt = :attempt");
      values[":attempt"] = input.patch.attempt;
    }
    if (input.patch?.outputObjectKey !== undefined) {
      setParts.push("outputObjectKey = :outputObjectKey");
      values[":outputObjectKey"] = input.patch.outputObjectKey;
    }
    if (input.patch?.errorMessage !== undefined) {
      setParts.push("errorMessage = :errorMessage");
      values[":errorMessage"] = input.patch.errorMessage;
    }
    if (input.patch?.stage !== undefined) {
      setParts.push("stage = :stage");
      values[":stage"] = input.patch.stage;
    }
    if (input.patch?.progress !== undefined) {
      setParts.push("progress = :progress");
      values[":progress"] = input.patch.progress;
    }

    try {
      const result = await this.dynamo.send(
        new UpdateCommand({
          TableName: this.tableName,
          Key: { jobId: input.jobId },
          UpdateExpression: `SET ${setParts.join(", ")}`,
          ConditionExpression: `attribute_exists(jobId) AND #userId = :userId AND #status IN (${statusPlaceholders.join(", ")})`,
          ExpressionAttributeNames: names,
          ExpressionAttributeValues: values,
          ReturnValues: "ALL_NEW",
        }),
      );
      return result.Attributes as JobRecord;
    } catch (error) {
      if (error instanceof ConditionalCheckFailedException) {
        throw new DomainError(
          "CONFLICT",
          "Job state changed; refresh and try again",
        );
      }
      throw error;
    }
  }

  async deleteJob(jobId: string, userId: string): Promise<void> {
    try {
      await this.dynamo.send(
        new DeleteCommand({
          TableName: this.tableName,
          Key: { jobId },
          ConditionExpression: "attribute_exists(jobId) AND userId = :userId",
          ExpressionAttributeValues: {
            ":userId": userId,
          },
        }),
      );
    } catch (error) {
      if (error instanceof ConditionalCheckFailedException) {
        throw new DomainError("NOT_FOUND", "Job not found");
      }
      throw error;
    }
  }
}

export function isTransactionCanceled(error: unknown): boolean {
  return error instanceof TransactionCanceledException;
}

function encodeCursor(key: Record<string, unknown>): string {
  return Buffer.from(JSON.stringify(key), "utf8").toString("base64url");
}

function decodeCursor(cursor: string): Record<string, unknown> {
  try {
    const parsed: unknown = JSON.parse(
      Buffer.from(cursor, "base64url").toString("utf8"),
    );
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("invalid");
    }
    return parsed as Record<string, unknown>;
  } catch {
    throw new DomainError("VALIDATION_ERROR", "Invalid cursor");
  }
}

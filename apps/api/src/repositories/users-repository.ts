import {
  ConditionalCheckFailedException,
  TransactionCanceledException,
} from "@aws-sdk/client-dynamodb";
import {
  GetCommand,
  PutCommand,
  TransactWriteCommand,
  UpdateCommand,
  type DynamoDBDocumentClient,
} from "@aws-sdk/lib-dynamodb";
import type { JobRecord, UsageSnapshot, UserRecord } from "../domain/types.js";
import { DomainError } from "../lib/errors.js";
import { currentQuotaPeriod, utcNowIso } from "../lib/ids.js";

export interface UsersRepository {
  ensureUser(input: {
    userId: string;
    email?: string;
    now?: Date;
  }): Promise<UserRecord>;
  getUsage(userId: string, limit: number, now?: Date): Promise<UsageSnapshot>;
  /**
   * Atomically increments monthly quota and writes a new job.
   * Fails with QUOTA_EXCEEDED without creating the job.
   */
  createJobWithQuota(input: {
    job: JobRecord;
    email?: string;
    monthlyLimit: number;
    now?: Date;
  }): Promise<UserRecord>;
}

export class DynamoUsersRepository implements UsersRepository {
  constructor(
    private readonly dynamo: DynamoDBDocumentClient,
    private readonly usersTableName: string,
    private readonly jobsTableName: string,
  ) {}

  async ensureUser(input: {
    userId: string;
    email?: string;
    now?: Date;
  }): Promise<UserRecord> {
    const now = input.now ?? new Date();
    const existing = await this.getUser(input.userId);
    if (existing) {
      if (input.email && input.email !== existing.email) {
        return this.updateEmail(input.userId, input.email, now);
      }
      return existing;
    }

    const period = currentQuotaPeriod(now);
    const createdAt = utcNowIso(now);
    const record: UserRecord = {
      userId: input.userId,
      email: input.email,
      usageByPeriod: {},
      createdAt,
      updatedAt: createdAt,
    };

    try {
      await this.dynamo.send(
        new PutCommand({
          TableName: this.usersTableName,
          Item: {
            ...record,
            quotaPeriod: period,
          },
          ConditionExpression: "attribute_not_exists(userId)",
        }),
      );
      return record;
    } catch (error) {
      if (error instanceof ConditionalCheckFailedException) {
        const raced = await this.getUser(input.userId);
        if (raced) {
          return raced;
        }
      }
      throw error;
    }
  }

  async getUsage(
    userId: string,
    limit: number,
    now: Date = new Date(),
  ): Promise<UsageSnapshot> {
    const user = await this.ensureUser({ userId, now });
    const period = currentQuotaPeriod(now);
    const used = user.usageByPeriod[period] ?? 0;
    return {
      period,
      used,
      limit,
      remaining: Math.max(0, limit - used),
    };
  }

  async createJobWithQuota(input: {
    job: JobRecord;
    email?: string;
    monthlyLimit: number;
    now?: Date;
  }): Promise<UserRecord> {
    const now = input.now ?? new Date();
    const period = currentQuotaPeriod(now);
    const updatedAt = utcNowIso(now);

    await this.ensureUser({
      userId: input.job.userId,
      email: input.email,
      now,
    });

    try {
      await this.dynamo.send(
        new TransactWriteCommand({
          TransactItems: [
            {
              Update: {
                TableName: this.usersTableName,
                Key: { userId: input.job.userId },
                UpdateExpression:
                  "ADD usageByPeriod.#period :one SET quotaPeriod = :period, updatedAt = :updatedAt",
                ConditionExpression:
                  "attribute_not_exists(usageByPeriod.#period) OR usageByPeriod.#period < :limit",
                ExpressionAttributeNames: {
                  "#period": period,
                },
                ExpressionAttributeValues: {
                  ":one": 1,
                  ":period": period,
                  ":limit": input.monthlyLimit,
                  ":updatedAt": updatedAt,
                },
              },
            },
            {
              Put: {
                TableName: this.jobsTableName,
                Item: input.job,
                ConditionExpression: "attribute_not_exists(jobId)",
              },
            },
          ],
        }),
      );
    } catch (error) {
      if (error instanceof TransactionCanceledException) {
        const reasons = error.CancellationReasons ?? [];
        const quotaFailed = reasons[0]?.Code === "ConditionalCheckFailed";
        const jobFailed = reasons[1]?.Code === "ConditionalCheckFailed";
        if (quotaFailed) {
          throw new DomainError(
            "QUOTA_EXCEEDED",
            "Monthly job quota exceeded",
          );
        }
        if (jobFailed) {
          throw new DomainError("CONFLICT", "Job already exists");
        }
        throw new DomainError("CONFLICT", "Unable to create job", {
          cause: error,
        });
      }
      throw error;
    }

    const user = await this.getUser(input.job.userId);
    if (!user) {
      throw new DomainError("INTERNAL_ERROR", "User missing after quota write", {
        exposeMessage: false,
      });
    }
    return user;
  }

  private async getUser(userId: string): Promise<UserRecord | null> {
    const result = await this.dynamo.send(
      new GetCommand({
        TableName: this.usersTableName,
        Key: { userId },
        ConsistentRead: true,
      }),
    );
    if (!result.Item) {
      return null;
    }
    const item = result.Item as UserRecord & {
      quotaPeriod?: string;
      quotaUsed?: number;
    };
    return {
      userId: item.userId,
      email: item.email,
      usageByPeriod: item.usageByPeriod ?? {},
      createdAt: item.createdAt,
      updatedAt: item.updatedAt,
    };
  }

  private async updateEmail(
    userId: string,
    email: string,
    now: Date,
  ): Promise<UserRecord> {
    const result = await this.dynamo.send(
      new UpdateCommand({
        TableName: this.usersTableName,
        Key: { userId },
        UpdateExpression: "SET email = :email, updatedAt = :updatedAt",
        ExpressionAttributeValues: {
          ":email": email,
          ":updatedAt": utcNowIso(now),
        },
        ReturnValues: "ALL_NEW",
      }),
    );
    const item = result.Attributes as UserRecord;
    return {
      userId: item.userId,
      email: item.email,
      usageByPeriod: item.usageByPeriod ?? {},
      createdAt: item.createdAt,
      updatedAt: item.updatedAt,
    };
  }
}

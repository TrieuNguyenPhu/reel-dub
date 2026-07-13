import {
  SubmitJobCommand,
  type BatchClient,
  type SubmitJobCommandOutput,
} from "@aws-sdk/client-batch";
import { batchJobNameFor } from "../lib/keys.js";

export interface BatchSubmitInput {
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
}

export interface BatchSubmitResult {
  batchJobId: string;
  batchJobName: string;
}

export interface BatchDispatcher {
  submitVideoJob(input: BatchSubmitInput): Promise<BatchSubmitResult>;
}

export class AwsBatchDispatcher implements BatchDispatcher {
  constructor(
    private readonly batch: BatchClient,
    private readonly jobQueue: string,
    private readonly jobDefinition: string,
  ) {}

  async submitVideoJob(input: BatchSubmitInput): Promise<BatchSubmitResult> {
    const jobName = batchJobNameFor(input.jobId, input.attempt);

    const response: SubmitJobCommandOutput = await this.batch.send(
      new SubmitJobCommand({
        jobName,
        jobQueue: this.jobQueue,
        jobDefinition: this.jobDefinition,
        // Job name embeds the app job id; also tag for ops / idempotent tracing.
        tags: {
          reelDubJobId: input.jobId,
          reelDubUserId: input.userId,
          reelDubAttempt: String(input.attempt),
        },
        containerOverrides: {
          environment: [
            { name: "JOB_ID", value: input.jobId },
            { name: "USER_ID", value: input.userId },
            { name: "INPUT_BUCKET", value: input.inputBucket },
            { name: "INPUT_KEY", value: input.inputObjectKey },
            { name: "JOB_TABLE", value: input.jobTable },
            { name: "TARGET_LANGUAGE", value: input.targetLanguage },
            { name: "VOICE_ID", value: input.voice },
            { name: "SUBTITLE_STYLE", value: input.subtitleStyle },
            {
              name: "REWRITE_ENABLED",
              value: input.rewriteEnabled === true ? "true" : "false",
            },
            // Source language is also on the DynamoDB job record; included so
            // operators can inspect Batch overrides without reading the table.
            { name: "SOURCE_LANGUAGE", value: input.sourceLanguage },
            { name: "ATTEMPT", value: String(input.attempt) },
          ],
        },
      }),
    );

    if (!response.jobId) {
      throw new Error("Batch SubmitJob returned no jobId");
    }

    return {
      batchJobId: response.jobId,
      batchJobName: response.jobName ?? jobName,
    };
  }
}

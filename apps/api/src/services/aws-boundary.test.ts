import { beforeEach, describe, expect, it, vi } from "vitest";
import { HeadObjectCommand, PutObjectCommand } from "@aws-sdk/client-s3";
import { SubmitJobCommand } from "@aws-sdk/client-batch";
import { DomainError } from "../lib/errors.js";
import { AwsBatchDispatcher } from "../services/batch-dispatcher.js";
import { S3MediaStore } from "../services/media-store.js";

vi.mock("@aws-sdk/s3-request-presigner", () => ({
  getSignedUrl: vi.fn(async (_client: unknown, command: { input: { Key?: string } }) => {
    return `https://signed.example/${command.input.Key}?sig=1`;
  }),
}));

describe("S3MediaStore (AWS boundary)", () => {
  const send = vi.fn();
  const s3 = { send } as never;
  let store: S3MediaStore;

  beforeEach(() => {
    send.mockReset();
    store = new S3MediaStore(s3, "media-bucket");
  });

  it("presigns PUT with ContentType and ContentLength", async () => {
    const result = await store.createUploadUrl({
      key: "users/u1/jobs/j1/input/a.mp4",
      contentType: "video/mp4",
      contentLength: 2048,
      expiresInSeconds: 900,
    });

    expect(result.url).toContain("users/u1/jobs/j1/input/a.mp4");
    expect(result.headers["Content-Length"]).toBe("2048");
    expect(result.headers["Content-Type"]).toBe("video/mp4");
  });

  it("assertObjectMatches rejects missing objects", async () => {
    send.mockRejectedValueOnce(
      Object.assign(new Error("missing"), {
        name: "NotFound",
        $metadata: { httpStatusCode: 404 },
      }),
    );

    await expect(
      store.assertObjectMatches({
        key: "missing",
        contentType: "video/mp4",
        contentLength: 1,
      }),
    ).rejects.toBeInstanceOf(DomainError);
  });

  it("assertObjectMatches validates size and type", async () => {
    send.mockResolvedValueOnce({
      ContentLength: 10,
      ContentType: "video/mp4",
    });

    await store.assertObjectMatches({
      key: "ok",
      contentType: "video/mp4",
      contentLength: 10,
    });

    const command = send.mock.calls[0]?.[0];
    expect(command).toBeInstanceOf(HeadObjectCommand);
  });
});

describe("AwsBatchDispatcher (AWS boundary)", () => {
  it("submits with job-id tagged overrides", async () => {
    const send = vi.fn().mockResolvedValue({
      jobId: "aws-batch-123",
      jobName: "rd-01ARZ3NDEKTSV4RRFFQ69G5FAV",
    });
    const dispatcher = new AwsBatchDispatcher(
      { send } as never,
      "queue-arn",
      "definition-arn",
    );

    const result = await dispatcher.submitVideoJob({
      jobId: "01ARZ3NDEKTSV4RRFFQ69G5FAV",
      userId: "user-1",
      attempt: 1,
      inputBucket: "media-bucket",
      inputObjectKey: "users/user-1/jobs/01ARZ3NDEKTSV4RRFFQ69G5FAV/input/a.mp4",
      jobTable: "jobs",
      sourceLanguage: "en",
      targetLanguage: "vi",
      voice: "female_standard",
      subtitleStyle: "default",
    });

    expect(result.batchJobId).toBe("aws-batch-123");
    const command = send.mock.calls[0]?.[0];
    expect(command).toBeInstanceOf(SubmitJobCommand);
    const input = (command as SubmitJobCommand).input;
    expect(input.jobName).toBe("rd-01ARZ3NDEKTSV4RRFFQ69G5FAV");
    expect(input.tags?.reelDubJobId).toBe("01ARZ3NDEKTSV4RRFFQ69G5FAV");
    expect(input.containerOverrides?.environment).toEqual(
      expect.arrayContaining([
        { name: "JOB_ID", value: "01ARZ3NDEKTSV4RRFFQ69G5FAV" },
        { name: "USER_ID", value: "user-1" },
        { name: "INPUT_BUCKET", value: "media-bucket" },
        {
          name: "INPUT_KEY",
          value: "users/user-1/jobs/01ARZ3NDEKTSV4RRFFQ69G5FAV/input/a.mp4",
        },
        { name: "JOB_TABLE", value: "jobs" },
        { name: "TARGET_LANGUAGE", value: "vi" },
        { name: "VOICE_ID", value: "female_standard" },
        { name: "SUBTITLE_STYLE", value: "default" },
        { name: "REWRITE_ENABLED", value: "false" },
      ]),
    );
  });
});

describe("presign command construction", () => {
  it("PutObjectCommand carries restricted metadata fields", () => {
    const command = new PutObjectCommand({
      Bucket: "b",
      Key: "k",
      ContentType: "video/mp4",
      ContentLength: 100,
    });
    expect(command.input.ContentLength).toBe(100);
    expect(command.input.ContentType).toBe("video/mp4");
  });
});

import {
  HeadObjectCommand,
  NotFound,
  PutObjectCommand,
  GetObjectCommand,
  type S3Client,
} from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { DomainError } from "../lib/errors.js";

export interface PresignedPut {
  url: string;
  headers: {
    "Content-Type": string;
    "Content-Length": string;
  };
}

export interface MediaStore {
  createUploadUrl(input: {
    key: string;
    contentType: string;
    contentLength: number;
    expiresInSeconds: number;
  }): Promise<PresignedPut>;
  createDownloadUrl(input: {
    key: string;
    expiresInSeconds: number;
  }): Promise<string>;
  objectExists(key: string): Promise<boolean>;
  assertObjectMatches(input: {
    key: string;
    contentType: string;
    contentLength: number;
  }): Promise<void>;
}

export class S3MediaStore implements MediaStore {
  constructor(
    private readonly s3: S3Client,
    private readonly bucket: string,
  ) {}

  async createUploadUrl(input: {
    key: string;
    contentType: string;
    contentLength: number;
    expiresInSeconds: number;
  }): Promise<PresignedPut> {
    const command = new PutObjectCommand({
      Bucket: this.bucket,
      Key: input.key,
      ContentType: input.contentType,
      ContentLength: input.contentLength,
    });

    const url = await getSignedUrl(this.s3, command, {
      expiresIn: input.expiresInSeconds,
    });

    return {
      url,
      headers: {
        "Content-Type": input.contentType,
        "Content-Length": String(input.contentLength),
      },
    };
  }

  async createDownloadUrl(input: {
    key: string;
    expiresInSeconds: number;
  }): Promise<string> {
    const command = new GetObjectCommand({
      Bucket: this.bucket,
      Key: input.key,
    });
    return getSignedUrl(this.s3, command, {
      expiresIn: input.expiresInSeconds,
    });
  }

  async objectExists(key: string): Promise<boolean> {
    try {
      await this.s3.send(
        new HeadObjectCommand({
          Bucket: this.bucket,
          Key: key,
        }),
      );
      return true;
    } catch (error) {
      if (error instanceof NotFound || isNotFoundError(error)) {
        return false;
      }
      throw error;
    }
  }

  async assertObjectMatches(input: {
    key: string;
    contentType: string;
    contentLength: number;
  }): Promise<void> {
    try {
      const head = await this.s3.send(
        new HeadObjectCommand({
          Bucket: this.bucket,
          Key: input.key,
        }),
      );

      if (head.ContentLength !== undefined && head.ContentLength !== input.contentLength) {
        throw new DomainError(
          "PRECONDITION_FAILED",
          "Uploaded object size does not match the declared content length",
        );
      }

      if (
        head.ContentType &&
        normalizeContentType(head.ContentType) !==
          normalizeContentType(input.contentType)
      ) {
        throw new DomainError(
          "PRECONDITION_FAILED",
          "Uploaded object content type does not match the declared type",
        );
      }
    } catch (error) {
      if (error instanceof DomainError) {
        throw error;
      }
      if (error instanceof NotFound || isNotFoundError(error)) {
        throw new DomainError(
          "UPLOAD_MISSING",
          "Uploaded object was not found. Complete the PUT before calling complete-upload.",
        );
      }
      throw error;
    }
  }
}

function normalizeContentType(value: string): string {
  return value.split(";")[0]?.trim().toLowerCase() ?? "";
}

function isNotFoundError(error: unknown): boolean {
  if (!error || typeof error !== "object") {
    return false;
  }
  const maybe = error as { name?: string; $metadata?: { httpStatusCode?: number } };
  return (
    maybe.name === "NotFound" ||
    maybe.name === "NoSuchKey" ||
    maybe.$metadata?.httpStatusCode === 404
  );
}

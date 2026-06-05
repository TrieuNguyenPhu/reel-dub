import { BatchClient } from "@aws-sdk/client-batch";
import { DynamoDBClient } from "@aws-sdk/client-dynamodb";
import { DynamoDBDocumentClient } from "@aws-sdk/lib-dynamodb";
import { S3Client } from "@aws-sdk/client-s3";
import { NodeHttpHandler } from "@smithy/node-http-handler";
import type { Env } from "../lib/env.js";

export interface AwsClients {
  dynamo: DynamoDBDocumentClient;
  s3: S3Client;
  batch: BatchClient;
}

export function createAwsClients(env: Env): AwsClients {
  const requestHandler = new NodeHttpHandler({
    connectionTimeout: env.AWS_CONNECT_TIMEOUT_MS,
    requestTimeout: env.AWS_REQUEST_TIMEOUT_MS,
  });

  const dynamoBase = new DynamoDBClient({
    region: env.AWS_REGION,
    maxAttempts: env.AWS_MAX_ATTEMPTS,
    requestHandler,
  });

  const dynamo = DynamoDBDocumentClient.from(dynamoBase, {
    marshallOptions: {
      removeUndefinedValues: true,
    },
  });

  const s3 = new S3Client({
    region: env.AWS_REGION,
    maxAttempts: env.AWS_MAX_ATTEMPTS,
    requestHandler,
  });

  const batch = new BatchClient({
    region: env.AWS_REGION,
    maxAttempts: env.AWS_MAX_ATTEMPTS,
    requestHandler,
  });

  return { dynamo, s3, batch };
}

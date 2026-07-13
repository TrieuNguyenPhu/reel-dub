import type { APIGatewayProxyResultV2 } from "aws-lambda";
import type { ApiErrorBody } from "@reel-dub/contracts";
import { DomainError, isDomainError } from "./errors.js";

const JSON_HEADERS = {
  "content-type": "application/json",
} as const;

export function jsonResponse(
  statusCode: number,
  body: unknown,
): APIGatewayProxyResultV2 {
  return {
    statusCode,
    headers: JSON_HEADERS,
    body: JSON.stringify(body),
  };
}

export function emptyResponse(statusCode: number): APIGatewayProxyResultV2 {
  return {
    statusCode,
    headers: JSON_HEADERS,
    body: "",
  };
}

export function errorResponse(error: unknown): APIGatewayProxyResultV2 {
  if (isDomainError(error)) {
    const body: ApiErrorBody = {
      error: {
        code: error.code,
        message: error.exposeMessage ? error.message : "Request failed",
      },
    };
    return jsonResponse(error.httpStatus, body);
  }

  console.error("Unhandled error", {
    name: error instanceof Error ? error.name : "unknown",
    message: error instanceof Error ? error.message : "unknown",
  });

  const body: ApiErrorBody = {
    error: {
      code: "INTERNAL_ERROR",
      message: "An unexpected error occurred",
    },
  };
  return jsonResponse(500, body);
}

export function assertNever(value: never): never {
  throw new DomainError("INTERNAL_ERROR", `Unhandled value: ${String(value)}`, {
    exposeMessage: false,
  });
}

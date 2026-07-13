import type {
  APIGatewayProxyEventV2,
  APIGatewayProxyEventV2WithJWTAuthorizer,
} from "aws-lambda";
import { DomainError } from "./errors.js";

export interface AuthContext {
  userId: string;
  email?: string;
}

type AuthorizerEvent =
  | APIGatewayProxyEventV2
  | APIGatewayProxyEventV2WithJWTAuthorizer;

export function requireAuth(event: AuthorizerEvent): AuthContext {
  const authorizer = (
    event.requestContext as {
      authorizer?: {
        jwt?: { claims?: Record<string, unknown> };
      };
    }
  ).authorizer;

  const claims = authorizer?.jwt?.claims;
  if (!claims || typeof claims !== "object") {
    throw new DomainError("UNAUTHORIZED", "Missing authentication claims");
  }

  const sub = claims.sub;
  if (typeof sub !== "string" || sub.trim().length === 0) {
    throw new DomainError("UNAUTHORIZED", "Missing subject claim");
  }

  const emailClaim = claims.email;
  const email =
    typeof emailClaim === "string" && emailClaim.includes("@")
      ? emailClaim
      : undefined;

  return { userId: sub, email };
}

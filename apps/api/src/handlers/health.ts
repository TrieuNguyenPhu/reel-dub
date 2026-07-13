import type { APIGatewayProxyHandlerV2 } from "aws-lambda";
import type { HealthResponse } from "@reel-dub/contracts";

/**
 * Standalone health handler kept for package/toolchain smoke tests.
 * Production traffic uses the router in `index.ts` / `router.ts`.
 */
export const handler: APIGatewayProxyHandlerV2 = async () => {
  const body: HealthResponse = {
    status: "ok",
    service: "reel-dub-api",
    timestamp: new Date().toISOString(),
  };

  return {
    statusCode: 200,
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  };
};

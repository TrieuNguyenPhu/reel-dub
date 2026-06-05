export type DomainErrorCode =
  | "VALIDATION_ERROR"
  | "UNAUTHORIZED"
  | "FORBIDDEN"
  | "NOT_FOUND"
  | "CONFLICT"
  | "QUOTA_EXCEEDED"
  | "UPLOAD_MISSING"
  | "PRECONDITION_FAILED"
  | "INTERNAL_ERROR";

export class DomainError extends Error {
  readonly code: DomainErrorCode;
  readonly httpStatus: number;
  readonly exposeMessage: boolean;

  constructor(
    code: DomainErrorCode,
    message: string,
    options?: { httpStatus?: number; exposeMessage?: boolean; cause?: unknown },
  ) {
    super(message, options?.cause !== undefined ? { cause: options.cause } : undefined);
    this.name = "DomainError";
    this.code = code;
    this.httpStatus = options?.httpStatus ?? defaultStatus(code);
    this.exposeMessage = options?.exposeMessage ?? true;
  }
}

function defaultStatus(code: DomainErrorCode): number {
  switch (code) {
    case "VALIDATION_ERROR":
      return 400;
    case "UNAUTHORIZED":
      return 401;
    case "FORBIDDEN":
      return 403;
    case "NOT_FOUND":
      return 404;
    case "CONFLICT":
    case "PRECONDITION_FAILED":
      return 409;
    case "QUOTA_EXCEEDED":
      return 429;
    case "UPLOAD_MISSING":
      return 400;
    case "INTERNAL_ERROR":
      return 500;
    default: {
      const _exhaustive: never = code;
      return _exhaustive;
    }
  }
}

export function isDomainError(error: unknown): error is DomainError {
  return error instanceof DomainError;
}

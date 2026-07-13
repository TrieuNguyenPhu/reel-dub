import type {
  ApiErrorBody,
  CompleteUploadResponse,
  CreateJobRequest,
  CreateJobResponse,
  DeleteJobResponse,
  DownloadJobResponse,
  GetJobResponse,
  ListJobsResponse,
  MeResponse,
  RetryJobResponse,
  UsageResponse,
} from "@reel-dub/contracts";
import { getAccessToken, clearSession } from "./auth";
import { ApiError, SessionExpiredError } from "./errors";
import { env } from "./env";

async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as ApiErrorBody;
    return new ApiError(body.error.code, body.error.message, response.status);
  } catch {
    return new ApiError("unknown_error", response.statusText || "Request failed", response.status);
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const headers = new Headers(init.headers);

  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${env.NEXT_PUBLIC_API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (response.status === 401) {
    clearSession();
    throw new SessionExpiredError();
  }

  if (!response.ok) {
    throw await parseError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const api = {
  getMe(): Promise<MeResponse> {
    return apiFetch<MeResponse>("/me");
  },

  getUsage(): Promise<UsageResponse> {
    return apiFetch<UsageResponse>("/me/usage");
  },

  createJob(body: CreateJobRequest): Promise<CreateJobResponse> {
    return apiFetch<CreateJobResponse>("/jobs", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  listJobs(cursor?: string): Promise<ListJobsResponse> {
    const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
    return apiFetch<ListJobsResponse>(`/jobs${query}`);
  },

  getJob(jobId: string): Promise<GetJobResponse> {
    return apiFetch<GetJobResponse>(`/jobs/${encodeURIComponent(jobId)}`);
  },

  completeUpload(jobId: string): Promise<CompleteUploadResponse> {
    return apiFetch<CompleteUploadResponse>(`/jobs/${encodeURIComponent(jobId)}/complete-upload`, {
      method: "POST",
    });
  },

  retryJob(jobId: string): Promise<RetryJobResponse> {
    return apiFetch<RetryJobResponse>(`/jobs/${encodeURIComponent(jobId)}/retry`, {
      method: "POST",
    });
  },

  deleteJob(jobId: string): Promise<DeleteJobResponse> {
    return apiFetch<DeleteJobResponse>(`/jobs/${encodeURIComponent(jobId)}`, {
      method: "DELETE",
    });
  },

  getDownloadUrl(jobId: string): Promise<DownloadJobResponse> {
    return apiFetch<DownloadJobResponse>(`/jobs/${encodeURIComponent(jobId)}/download`);
  },
};

import { describe, expect, it } from "vitest";
import {
  FAILED_JOB_STATUSES,
  JobStatus,
  isFailedJobStatus,
  isTerminalJobStatus,
  isValidJobStatus,
} from "./job-status.js";

describe("JobStatus", () => {
  it("exposes core and granular statuses", () => {
    expect(JobStatus.PENDING).toBe("PENDING");
    expect(JobStatus.VALIDATING).toBe("VALIDATING");
    expect(JobStatus.PROCESSING).toBe("PROCESSING");
    expect(JobStatus.COMPLETED).toBe("COMPLETED");
    expect(JobStatus.FAILED_VALIDATION).toBe("FAILED_VALIDATION");
  });

  it("treats FAILED_* and COMPLETED/CANCELLED as terminal", () => {
    expect(isTerminalJobStatus(JobStatus.COMPLETED)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.FAILED)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.FAILED_TTS)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.CANCELLED)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.PENDING)).toBe(false);
    expect(isTerminalJobStatus(JobStatus.VALIDATING)).toBe(false);
  });

  it("detects failed statuses for retry", () => {
    expect(isFailedJobStatus(JobStatus.FAILED_RENDER)).toBe(true);
    expect(isFailedJobStatus(JobStatus.COMPLETED)).toBe(false);
    expect(FAILED_JOB_STATUSES.has(JobStatus.FAILED_INTERNAL)).toBe(true);
  });

  it("validates status strings", () => {
    expect(isValidJobStatus("PENDING")).toBe(true);
    expect(isValidJobStatus("FAILED_DOWNLOAD")).toBe(true);
    expect(isValidJobStatus("UNKNOWN")).toBe(false);
  });
});

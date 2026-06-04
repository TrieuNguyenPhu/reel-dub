import { describe, expect, it } from "vitest";
import {
  JobStatus,
  isTerminalJobStatus,
  isValidJobStatus,
  TERMINAL_JOB_STATUSES,
} from "./job-status.js";

describe("JobStatus", () => {
  it("includes expected lifecycle values", () => {
    expect(JobStatus.PENDING).toBe("PENDING");
    expect(JobStatus.PROCESSING).toBe("PROCESSING");
    expect(JobStatus.COMPLETED).toBe("COMPLETED");
  });

  it("identifies terminal statuses", () => {
    expect(isTerminalJobStatus(JobStatus.COMPLETED)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.FAILED)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.CANCELLED)).toBe(true);
    expect(isTerminalJobStatus(JobStatus.PENDING)).toBe(false);
    expect(TERMINAL_JOB_STATUSES.size).toBe(3);
  });

  it("validates status strings", () => {
    expect(isValidJobStatus("PENDING")).toBe(true);
    expect(isValidJobStatus("UNKNOWN")).toBe(false);
  });
});

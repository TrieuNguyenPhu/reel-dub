import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { JobSummary } from "@reel-dub/contracts";
import { JobStatus } from "@reel-dub/contracts";
import { JobStatePanel } from "./JobStatePanel";

const baseJob: JobSummary = {
  jobId: "job-1",
  status: JobStatus.PENDING,
  fileName: "demo.mp4",
  sourceLanguage: "en",
  targetLanguage: "vi",
  voice: "female_standard",
  subtitleStyle: "default",
  createdAt: "2026-01-01T00:00:00.000Z",
  updatedAt: "2026-01-01T00:00:00.000Z",
};

describe("JobStatePanel", () => {
  it("renders processing state with stage and progress", () => {
    render(
      <JobStatePanel
        job={{
          ...baseJob,
          status: JobStatus.PROCESSING,
          stage: "transcribing",
          progress: 42,
        }}
      />,
    );

    expect(screen.getByText(/Processing: transcribing/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "42");
  });

  it("renders failed state with error and retry action", () => {
    const onRetry = vi.fn();
    render(
      <JobStatePanel
        job={{
          ...baseJob,
          status: JobStatus.FAILED,
          errorMessage: "Transcode failed",
        }}
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText("Transcode failed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry job" })).toBeInTheDocument();
  });

  it("renders completed state with download action", () => {
    const onDownload = vi.fn();
    render(
      <JobStatePanel
        job={{
          ...baseJob,
          status: JobStatus.COMPLETED,
        }}
        onDownload={onDownload}
      />,
    );

    expect(screen.getByText("Your localized video is ready.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download video" })).toBeInTheDocument();
  });
});

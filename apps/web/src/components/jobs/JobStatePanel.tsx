"use client";

import type { JobSummary } from "@reel-dub/contracts";
import { JobStatus, isTerminalJobStatus } from "@reel-dub/contracts";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Spinner } from "@/components/ui/Spinner";
import { formatDate, formatJobStatus, formatLanguage, formatPercent } from "@/lib/format";

interface JobStatePanelProps {
  job: JobSummary;
  onRetry?: () => void;
  onDownload?: () => void;
  retrying?: boolean;
  downloading?: boolean;
}

export function JobStatePanel({
  job,
  onRetry,
  onDownload,
  retrying = false,
  downloading = false,
}: JobStatePanelProps) {
  const terminal = isTerminalJobStatus(job.status);
  const processing =
    job.status === JobStatus.PENDING ||
    job.status === JobStatus.QUEUED ||
    job.status === JobStatus.PROCESSING;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">{job.fileName}</h2>
          <p className="text-sm text-slate-400">
            {formatLanguage(job.sourceLanguage)} → {formatLanguage(job.targetLanguage)}
          </p>
        </div>
        <span className="rounded-full bg-slate-800 px-3 py-1 text-sm text-slate-200">
          {formatJobStatus(job.status)}
        </span>
      </div>

      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-slate-500">Created</dt>
          <dd className="text-slate-200">{formatDate(job.createdAt)}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Updated</dt>
          <dd className="text-slate-200">{formatDate(job.updatedAt)}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Voice</dt>
          <dd className="text-slate-200">{job.voice.replaceAll("_", " ")}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Subtitles</dt>
          <dd className="text-slate-200">{job.subtitleStyle.replaceAll("_", " ")}</dd>
        </div>
      </dl>

      {processing ? (
        <div className="space-y-3 rounded-md border border-slate-800 bg-slate-900/50 p-4">
          <Spinner label={job.stage ? `Processing: ${job.stage}` : "Processing your video…"} />
          {typeof job.progress === "number" ? (
            <ProgressBar value={job.progress} label={`Progress: ${formatPercent(job.progress)}`} />
          ) : null}
        </div>
      ) : null}

      {job.status === JobStatus.FAILED ? (
        <Alert variant="error">
          {job.errorMessage ?? "This job failed. You can retry processing."}
        </Alert>
      ) : null}

      {job.status === JobStatus.COMPLETED ? (
        <Alert variant="success">Your localized video is ready.</Alert>
      ) : null}

      <div className="flex flex-wrap gap-3">
        {job.status === JobStatus.FAILED && onRetry ? (
          <Button variant="secondary" onClick={onRetry} loading={retrying}>
            Retry job
          </Button>
        ) : null}
        {job.status === JobStatus.COMPLETED && onDownload ? (
          <Button onClick={onDownload} loading={downloading}>
            Download video
          </Button>
        ) : null}
      </div>

      {!terminal && !processing ? (
        <p className="text-sm text-slate-400">Waiting for processing to start…</p>
      ) : null}
    </div>
  );
}

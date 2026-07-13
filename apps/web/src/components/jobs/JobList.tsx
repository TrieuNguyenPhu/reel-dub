"use client";

import Link from "next/link";
import type { JobSummary } from "@reel-dub/contracts";
import { formatDate, formatJobStatus, formatLanguage } from "@/lib/format";
import { jobDetailsUrl } from "@/lib/constants";

interface JobListProps {
  jobs: JobSummary[];
  emptyMessage?: string;
}

export function JobList({ jobs, emptyMessage = "No jobs yet." }: JobListProps) {
  if (jobs.length === 0) {
    return <p className="text-sm text-slate-400">{emptyMessage}</p>;
  }

  return (
    <ul className="divide-y divide-slate-800 rounded-lg border border-slate-800">
      {jobs.map((job) => (
        <li key={job.jobId}>
          <Link
            href={jobDetailsUrl(job.jobId)}
            className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 transition hover:bg-slate-900/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-sky-500/50"
          >
            <div>
              <p className="font-medium text-slate-100">{job.fileName}</p>
              <p className="text-sm text-slate-400">
                {formatLanguage(job.sourceLanguage)} → {formatLanguage(job.targetLanguage)} ·{" "}
                {formatDate(job.createdAt)}
              </p>
            </div>
            <span className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-200">
              {formatJobStatus(job.status)}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

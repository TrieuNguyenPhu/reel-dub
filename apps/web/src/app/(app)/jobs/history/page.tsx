"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert } from "@/components/ui/Alert";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { JobList } from "@/components/jobs/JobList";
import { api } from "@/lib/api";
import { getErrorMessage } from "@/lib/errors";

export default function JobHistoryPage() {
  const jobsQuery = useQuery({
    queryKey: ["jobs", "all"],
    queryFn: () => api.listJobs(),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100">Job history</h1>
        <p className="text-sm text-slate-400">All localization jobs for your account.</p>
      </div>

      <Card>
        {jobsQuery.isLoading ? <Spinner label="Loading jobs…" /> : null}
        {jobsQuery.isError ? (
          <Alert variant="error">{getErrorMessage(jobsQuery.error)}</Alert>
        ) : null}
        {jobsQuery.data ? <JobList jobs={jobsQuery.data.jobs} /> : null}
      </Card>
    </div>
  );
}

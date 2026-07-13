"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { JobList } from "@/components/jobs/JobList";
import { api } from "@/lib/api";
import { ROUTES } from "@/lib/constants";
import { Button } from "@/components/ui/Button";
import { Alert } from "@/components/ui/Alert";
import { getErrorMessage } from "@/lib/errors";

export default function DashboardPage() {
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => api.getMe(),
  });

  const jobsQuery = useQuery({
    queryKey: ["jobs", "recent"],
    queryFn: () => api.listJobs(),
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">Dashboard</h1>
          <p className="text-sm text-slate-400">
            {meQuery.data?.email
              ? `Signed in as ${meQuery.data.email}`
              : "Manage your video localization jobs"}
          </p>
        </div>
        <Link href={ROUTES.newJob}>
          <Button>New job</Button>
        </Link>
      </div>

      <Card title="Recent jobs">
        {jobsQuery.isLoading ? <Spinner label="Loading jobs…" /> : null}
        {jobsQuery.isError ? (
          <Alert variant="error">{getErrorMessage(jobsQuery.error)}</Alert>
        ) : null}
        {jobsQuery.data ? (
          <JobList
            jobs={jobsQuery.data.jobs.slice(0, 5)}
            emptyMessage="No jobs yet. Create your first localization."
          />
        ) : null}
        <div className="mt-4">
          <Link href={ROUTES.jobHistory} className="text-sm text-sky-400 hover:text-sky-300">
            View all jobs →
          </Link>
        </div>
      </Card>
    </div>
  );
}

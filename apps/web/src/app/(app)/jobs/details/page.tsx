"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { JobStatus, isTerminalJobStatus } from "@reel-dub/contracts";
import { Alert } from "@/components/ui/Alert";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { JobStatePanel } from "@/components/jobs/JobStatePanel";
import { api } from "@/lib/api";
import { POLL_INTERVAL_MS, ROUTES } from "@/lib/constants";
import { SessionExpiredError, getErrorMessage } from "@/lib/errors";

function JobDetailsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const jobId = searchParams.get("jobId");

  useEffect(() => {
    if (!jobId) {
      router.replace(ROUTES.jobHistory);
    }
  }, [jobId, router]);

  const jobQuery = useQuery({
    queryKey: ["jobs", jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.job.status;
      if (!status || isTerminalJobStatus(status)) {
        return false;
      }
      return POLL_INTERVAL_MS;
    },
  });

  const isCompleted = jobQuery.data?.job.status === JobStatus.COMPLETED;

  const previewQuery = useQuery({
    queryKey: ["jobs", jobId, "download"],
    queryFn: () => api.getDownloadUrl(jobId!),
    enabled: Boolean(jobId) && isCompleted,
  });

  const retryMutation = useMutation({
    mutationFn: () => api.retryJob(jobId!),
    onSuccess: () => {
      void jobQuery.refetch();
    },
  });

  const downloadMutation = useMutation({
    mutationFn: async () => {
      if (previewQuery.data?.downloadUrl) {
        return previewQuery.data;
      }
      return api.getDownloadUrl(jobId!);
    },
    onSuccess: (data) => {
      window.open(data.downloadUrl, "_blank", "noopener,noreferrer");
    },
  });

  if (!jobId) {
    return <Spinner label="Loading…" />;
  }

  if (jobQuery.isLoading) {
    return <Spinner label="Loading job…" />;
  }

  if (jobQuery.isError) {
    if (jobQuery.error instanceof SessionExpiredError) {
      router.replace(ROUTES.signIn);
      return null;
    }
    return <Alert variant="error">{getErrorMessage(jobQuery.error)}</Alert>;
  }

  if (!jobQuery.data) {
    return <Spinner label="Loading job…" />;
  }

  const job = jobQuery.data.job;
  const previewUrl = previewQuery.data?.downloadUrl ?? null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100">Job details</h1>
        <p className="text-sm text-slate-400">Job ID: {job.jobId}</p>
      </div>

      <Card>
        <JobStatePanel
          job={job}
          onRetry={() => retryMutation.mutate()}
          onDownload={() => downloadMutation.mutate()}
          retrying={retryMutation.isPending}
          downloading={downloadMutation.isPending}
        />
      </Card>

      {isCompleted ? (
        <Card title="Preview">
          {previewQuery.isLoading ? <Spinner label="Loading preview…" /> : null}
          {previewQuery.isError ? (
            <Alert variant="error">{getErrorMessage(previewQuery.error)}</Alert>
          ) : null}
          {previewUrl ? (
            <video
              src={previewUrl}
              controls
              className="max-h-[480px] w-full rounded-md bg-black"
              aria-label={`Preview of ${job.fileName}`}
            />
          ) : null}
        </Card>
      ) : null}

      {downloadMutation.isError ? (
        <Alert variant="error">{getErrorMessage(downloadMutation.error)}</Alert>
      ) : null}
      {retryMutation.isError ? (
        <Alert variant="error">{getErrorMessage(retryMutation.error)}</Alert>
      ) : null}
    </div>
  );
}

export default function JobDetailsPage() {
  return (
    <Suspense fallback={<Spinner label="Loading job details…" />}>
      <JobDetailsContent />
    </Suspense>
  );
}

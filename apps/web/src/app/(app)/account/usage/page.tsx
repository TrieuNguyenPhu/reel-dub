"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert } from "@/components/ui/Alert";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { api } from "@/lib/api";
import { getErrorMessage } from "@/lib/errors";

function formatJobCount(count: number): string {
  return `${count} ${count === 1 ? "job" : "jobs"}`;
}

export default function UsagePage() {
  const usageQuery = useQuery({
    queryKey: ["usage"],
    queryFn: () => api.getUsage(),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100">Account usage</h1>
        <p className="text-sm text-slate-400">Track your monthly localization job quota for the current period.</p>
      </div>

      <Card>
        {usageQuery.isLoading ? <Spinner label="Loading usage…" /> : null}
        {usageQuery.isError ? (
          <Alert variant="error">{getErrorMessage(usageQuery.error)}</Alert>
        ) : null}
        {usageQuery.data ? (
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-sm text-slate-500">Billing period</dt>
              <dd className="text-lg text-slate-100">{usageQuery.data.period}</dd>
            </div>
            <div>
              <dt className="text-sm text-slate-500">Used</dt>
              <dd className="text-lg text-slate-100">{formatJobCount(usageQuery.data.used)}</dd>
            </div>
            <div>
              <dt className="text-sm text-slate-500">Limit</dt>
              <dd className="text-lg text-slate-100">{formatJobCount(usageQuery.data.limit)}</dd>
            </div>
            <div>
              <dt className="text-sm text-slate-500">Remaining</dt>
              <dd className="text-lg text-slate-100">{formatJobCount(usageQuery.data.remaining)}</dd>
            </div>
          </dl>
        ) : null}
      </Card>
    </div>
  );
}

import { CreateJobWorkflow } from "@/components/jobs/CreateJobWorkflow";

export default function NewJobPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100">New job</h1>
        <p className="text-sm text-slate-400">Upload a video and choose localization options.</p>
      </div>
      <CreateJobWorkflow />
    </div>
  );
}

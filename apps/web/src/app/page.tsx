import { JobStatus } from "@reel-dub/contracts";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center gap-4 px-6">
      <p className="text-sm uppercase tracking-[0.2em] text-cyan-400">ReelDub</p>
      <h1 className="text-4xl font-semibold tracking-tight">AI video localization</h1>
      <p className="text-slate-400">
        MVP shell. Job pipeline statuses are wired from shared contracts (e.g.{" "}
        <code className="text-slate-200">{JobStatus.PENDING}</code>).
      </p>
    </main>
  );
}

interface SpinnerProps {
  label?: string;
}

export function Spinner({ label = "Loading" }: SpinnerProps) {
  return (
    <div className="flex items-center gap-2 text-sm text-slate-300" role="status" aria-live="polite">
      <span
        className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-sky-400"
        aria-hidden="true"
      />
      <span>{label}</span>
    </div>
  );
}

import type { ReactNode } from "react";

interface AlertProps {
  variant?: "error" | "info" | "success";
  children: ReactNode;
}

const variantClasses = {
  error: "border-red-800 bg-red-950/50 text-red-200",
  info: "border-sky-800 bg-sky-950/40 text-sky-100",
  success: "border-emerald-800 bg-emerald-950/40 text-emerald-100",
};

export function Alert({ variant = "info", children }: AlertProps) {
  return (
    <div role="alert" className={`rounded-md border px-4 py-3 text-sm ${variantClasses[variant]}`}>
      {children}
    </div>
  );
}

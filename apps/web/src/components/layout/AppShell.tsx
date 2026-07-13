"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Spinner } from "@/components/ui/Spinner";
import { ROUTES } from "@/lib/constants";
import { useAuth } from "@/lib/auth-context";
import { signOut } from "@/lib/auth";
import { Button } from "@/components/ui/Button";

const navItems = [
  { href: ROUTES.dashboard, label: "Dashboard" },
  { href: ROUTES.newJob, label: "New job" },
  { href: ROUTES.jobHistory, label: "History" },
  { href: ROUTES.usage, label: "Usage" },
];

export function RequireAuth({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { ready, authenticated } = useAuth();

  useEffect(() => {
    if (ready && !authenticated) {
      router.replace(ROUTES.signIn);
    }
  }, [ready, authenticated, router]);

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Checking session…" />
      </div>
    );
  }

  if (!authenticated) {
    return null;
  }

  return <>{children}</>;
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { email, refresh } = useAuth();

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-6">
            <Link href={ROUTES.dashboard} className="text-sm font-semibold tracking-wide text-sky-400">
              ReelDub
            </Link>
            <nav className="flex flex-wrap gap-1" aria-label="Main">
              {navItems.map((item) => {
                const active = pathname === item.href || pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`rounded-md px-3 py-2 text-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500/50 ${
                      active ? "bg-slate-800 text-white" : "text-slate-300 hover:bg-slate-800 hover:text-white"
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>
          <div className="flex items-center gap-3">
            {email ? <span className="hidden text-sm text-slate-400 sm:inline">{email}</span> : null}
            <Button
              variant="ghost"
              onClick={() => {
                void (async () => {
                  signOut();
                  await refresh();
                  router.replace(ROUTES.signIn);
                })();
              }}
            >
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
    </div>
  );
}

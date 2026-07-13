"use client";

import { Suspense, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Spinner } from "@/components/ui/Spinner";
import { ROUTES } from "@/lib/constants";
import { useAuth } from "@/lib/auth-context";

function HomeRedirect() {
  const router = useRouter();
  const { ready, authenticated } = useAuth();

  useEffect(() => {
    if (!ready) {
      return;
    }
    router.replace(authenticated ? ROUTES.dashboard : ROUTES.signIn);
  }, [ready, authenticated, router]);

  return (
    <div className="flex min-h-screen items-center justify-center">
      <Spinner label="Redirecting…" />
    </div>
  );
}

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center">
          <Spinner />
        </div>
      }
    >
      <HomeRedirect />
    </Suspense>
  );
}

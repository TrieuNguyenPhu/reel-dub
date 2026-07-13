"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { ROUTES } from "@/lib/constants";
import { signIn } from "@/lib/auth";
import { useAuth } from "@/lib/auth-context";
import { getErrorMessage } from "@/lib/errors";
import { signInSchema, type SignInFormValues } from "@/lib/validators";

export function SignInForm() {
  const router = useRouter();
  const { refresh } = useAuth();
  const [submitError, setSubmitError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignInFormValues>({
    resolver: zodResolver(signInSchema),
    defaultValues: {
      email: "",
      password: "",
    },
  });

  return (
    <Card>
      <form
        className="space-y-4"
        noValidate
        onSubmit={handleSubmit(async (values) => {
          setSubmitError(null);
          try {
            await signIn(values.email, values.password);
            await refresh();
            router.replace(ROUTES.dashboard);
          } catch (error) {
            setSubmitError(getErrorMessage(error));
          }
        })}
      >
        <Input
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register("email")}
        />
        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register("password")}
        />

        {submitError ? <Alert variant="error">{submitError}</Alert> : null}

        <Button type="submit" loading={isSubmitting} className="w-full">
          Sign in
        </Button>
      </form>

      <p className="mt-4 text-center text-sm text-slate-400">
        No account?{" "}
        <Link href={ROUTES.signUp} className="text-sky-400 hover:text-sky-300">
          Sign up
        </Link>
      </p>
    </Card>
  );
}

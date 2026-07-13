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
import { confirmSignUp, signIn, signUp } from "@/lib/auth";
import { useAuth } from "@/lib/auth-context";
import { getErrorMessage } from "@/lib/errors";
import {
  confirmSignUpSchema,
  signUpSchema,
  type ConfirmSignUpFormValues,
  type SignUpFormValues,
} from "@/lib/validators";

type SignUpStep = "register" | "confirm";

export function SignUpForm() {
  const router = useRouter();
  const { refresh } = useAuth();
  const [step, setStep] = useState<SignUpStep>("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitError, setSubmitError] = useState<string | null>(null);

  const registerForm = useForm<SignUpFormValues>({
    resolver: zodResolver(signUpSchema),
    defaultValues: {
      email: "",
      password: "",
      confirmPassword: "",
    },
  });

  const confirmForm = useForm<ConfirmSignUpFormValues>({
    resolver: zodResolver(confirmSignUpSchema),
    defaultValues: {
      code: "",
    },
  });

  if (step === "confirm") {
    return (
      <Card title="Confirm your email">
        <form
          className="space-y-4"
          noValidate
          onSubmit={confirmForm.handleSubmit(async (values) => {
            setSubmitError(null);
            try {
              await confirmSignUp(email, values.code);
              await signIn(email, password);
              await refresh();
              router.replace(ROUTES.dashboard);
            } catch (error) {
              setSubmitError(getErrorMessage(error));
            }
          })}
        >
          <p className="text-sm text-slate-400">
            Enter the confirmation code sent to <span className="text-slate-200">{email}</span>.
          </p>
          <Input
            label="Confirmation code"
            autoComplete="one-time-code"
            error={confirmForm.formState.errors.code?.message}
            {...confirmForm.register("code")}
          />
          {submitError ? <Alert variant="error">{submitError}</Alert> : null}
          <Button type="submit" loading={confirmForm.formState.isSubmitting} className="w-full">
            Confirm and sign in
          </Button>
        </form>
      </Card>
    );
  }

  return (
    <Card>
      <form
        className="space-y-4"
        noValidate
        onSubmit={registerForm.handleSubmit(async (values) => {
          setSubmitError(null);
          try {
            await signUp(values.email, values.password);
            setEmail(values.email);
            setPassword(values.password);
            setStep("confirm");
          } catch (error) {
            setSubmitError(getErrorMessage(error));
          }
        })}
      >
        <Input
          label="Email"
          type="email"
          autoComplete="email"
          error={registerForm.formState.errors.email?.message}
          {...registerForm.register("email")}
        />
        <Input
          label="Password"
          type="password"
          autoComplete="new-password"
          error={registerForm.formState.errors.password?.message}
          {...registerForm.register("password")}
        />
        <Input
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          error={registerForm.formState.errors.confirmPassword?.message}
          {...registerForm.register("confirmPassword")}
        />

        {submitError ? <Alert variant="error">{submitError}</Alert> : null}

        <Button type="submit" loading={registerForm.formState.isSubmitting} className="w-full">
          Create account
        </Button>
      </form>

      <p className="mt-4 text-center text-sm text-slate-400">
        Already have an account?{" "}
        <Link href={ROUTES.signIn} className="text-sky-400 hover:text-sky-300">
          Sign in
        </Link>
      </p>
    </Card>
  );
}

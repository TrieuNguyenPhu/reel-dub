import { AuthLayout } from "@/components/layout/AuthLayout";
import { SignUpForm } from "@/components/auth/SignUpForm";

export default function SignUpPage() {
  return (
    <AuthLayout title="Create account" subtitle="Start localizing videos with ReelDub">
      <SignUpForm />
    </AuthLayout>
  );
}

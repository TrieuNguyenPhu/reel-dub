import { AuthLayout } from "@/components/layout/AuthLayout";
import { SignInForm } from "@/components/auth/SignInForm";

export default function SignInPage() {
  return (
    <AuthLayout title="Sign in" subtitle="Access your localization dashboard">
      <SignInForm />
    </AuthLayout>
  );
}

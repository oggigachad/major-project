import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthScreen } from "@/components/auth/auth-screen";

export const metadata: Metadata = {
  title: "Create your account",
  description:
    "Create an EvalixAI account to screen resumes, run assessments and interviews, and rank candidates.",
};

export default function SignupPage() {
  return (
    <Suspense fallback={null}>
      <AuthScreen initialMode="signup" />
    </Suspense>
  );
}

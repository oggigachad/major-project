import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthScreen } from "@/components/auth/auth-screen";

export const metadata: Metadata = {
  title: "Sign in",
  description:
    "Sign in to EvalixAI to manage your hiring pipeline, assessments and interviews.",
};

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <AuthScreen initialMode="login" />
    </Suspense>
  );
}

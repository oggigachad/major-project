import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/legal/legal-page";

export const metadata: Metadata = {
  title: "Refund Policy",
  description: "EvalixAI is free during early access. How refunds will work if paid plans are introduced.",
  alternates: { canonical: "/refund" },
};

export default function RefundPage() {
  return (
    <LegalPage
      title="Refund Policy"
      summary="EvalixAI is free during early access, so there is nothing to pay — and nothing to refund."
    >
      <h2>Today: free, no card required</h2>
      <p>
        We do not currently charge for EvalixAI and we never ask for card or bank details. There
        are no setup fees, usage fees or other hidden charges. If anyone asks you to pay for an
        EvalixAI account, please <Link href="/#contact">tell us</Link>.
      </p>

      <h2>If we introduce paid plans</h2>
      <ul>
        <li>Prices will be published on our website before any plan is available to buy.</li>
        <li>Nothing will be charged unless you actively choose a paid plan; free accounts will not be upgraded automatically.</li>
        <li>This page will be updated with the refund terms for paid plans before they launch, and those terms will be shown to you before you pay.</li>
        <li>Your statutory rights as a consumer are never affected.</li>
      </ul>
    </LegalPage>
  );
}

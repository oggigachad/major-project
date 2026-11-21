import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/legal/legal-page";
import { SITE } from "@/lib/site";

export const metadata: Metadata = {
  title: "Terms of Service",
  description: "The terms that apply when you use EvalixAI as a recruiter or a candidate.",
  alternates: { canonical: "/terms" },
};

export default function TermsPage() {
  return (
    <LegalPage
      title="Terms of Service"
      summary={`These terms are an agreement between you and ${SITE.legalName} for using EvalixAI. By creating an account or taking an assessment or interview, you agree to them.`}
    >
      <h2>1. The service</h2>
      <p>
        EvalixAI helps companies screen resumes, run assessments and AI interviews, and rank
        candidates. EvalixAI is currently in early access: features may change, and we provide it
        free of charge (see our <Link href="/refund">Refund Policy</Link>).
      </p>

      <h2>2. Accounts</h2>
      <ul>
        <li>You must give accurate information and be at least 16 years old.</li>
        <li>Keep your password secret. You are responsible for activity on your account; tell us immediately if you think it has been misused.</li>
        <li>You can delete your account at any time from Dashboard → Settings.</li>
      </ul>

      <h2>3. Recruiters&apos; responsibilities</h2>
      <ul>
        <li>
          You may only upload candidate data you are lawfully allowed to process, and you are
          responsible for telling candidates how their data is used in your hiring process.
        </li>
        <li>
          EvalixAI&apos;s scores and rankings are decision support, not decisions. You must have a
          person review candidates before rejecting or hiring them, and you must not use EvalixAI
          to discriminate on the basis of any protected characteristic.
        </li>
        <li>You are responsible for complying with employment, anti-discrimination and data-protection law that applies to your hiring.</li>
      </ul>

      <h2>4. Candidates</h2>
      <ul>
        <li>Complete assessments and interviews yourself, without unauthorised help.</li>
        <li>
          Assessments may be proctored (for example, detecting when you leave the tab and taking a
          webcam snapshot when that happens). You will always be asked for camera permission by
          your browser first.
        </li>
        <li>You can ask for a human review of any automated evaluation — see our <Link href="/privacy">Privacy Policy</Link>.</li>
      </ul>

      <h2>5. Acceptable use</h2>
      <p>You must not:</p>
      <ul>
        <li>break the law or infringe anyone&apos;s rights using EvalixAI;</li>
        <li>try to access accounts or data that are not yours, or probe, scan or overload our systems;</li>
        <li>upload malware, or use the coding editor for anything other than the assessment;</li>
        <li>scrape, resell or reverse-engineer the service.</li>
      </ul>
      <p>We may suspend accounts that break these rules.</p>

      <h2>6. Your content</h2>
      <p>
        You keep ownership of the content you upload. You give us permission to store and process
        it only to run EvalixAI for you, as described in our <Link href="/privacy">Privacy Policy</Link>.
      </p>

      <h2>7. AI output</h2>
      <p>
        AI-generated scores, summaries and feedback can be incomplete or wrong. Check them before
        relying on them.
      </p>

      <h2>8. Availability and changes</h2>
      <p>
        We work to keep EvalixAI available and secure, but during early access we provide it
        &ldquo;as is&rdquo;, without guarantees of uninterrupted availability. We may change or
        discontinue features; if we make a change that significantly affects you, we will let you
        know in advance where we reasonably can.
      </p>

      <h2>9. Liability</h2>
      <p>
        To the extent the law allows, we are not liable for indirect or consequential losses, and
        because the service is provided free of charge our total liability to you is limited to
        the amount you have paid us in the previous 12 months. Nothing in these terms limits
        liability that cannot be limited by law.
      </p>

      <h2>10. Ending these terms</h2>
      <p>
        You can stop using EvalixAI and delete your account at any time. We may end or suspend
        access if you seriously breach these terms.
      </p>

      <h2>11. Changes to these terms</h2>
      <p>
        We will update the date at the top of this page when these terms change, and tell account
        holders about significant changes before they take effect.
      </p>
    </LegalPage>
  );
}

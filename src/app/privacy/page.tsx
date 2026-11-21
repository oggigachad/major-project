import type { Metadata } from "next";
import Link from "next/link";
import { ContactLine, LegalPage } from "@/components/legal/legal-page";
import { SITE } from "@/lib/site";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description:
    "What personal data EvalixAI collects from recruiters and candidates, why, who processes it, how long it is kept and how to access or delete it.",
  alternates: { canonical: "/privacy" },
};

export default function PrivacyPage() {
  return (
    <LegalPage
      title="Privacy Policy"
      summary={`How ${SITE.legalName} collects, uses and protects personal data when you use EvalixAI — as a recruiter, as a candidate, or as a visitor to this website.`}
    >
      <h2>Who we are</h2>
      <p>
        {SITE.legalName === SITE.name
          ? "EvalixAI"
          : `EvalixAI is operated by ${SITE.legalName}`}{" "}
        (&ldquo;we&rdquo;, &ldquo;us&rdquo;). For
        recruiter accounts and website visitors we decide how personal data is used (we are the{" "}
        <strong>controller</strong>). When a company uses EvalixAI to evaluate job applicants, that
        company decides why candidates are evaluated and we process candidate data on its behalf
        (we act as a <strong>processor</strong>). <ContactLine />
      </p>

      <h2>What we collect</h2>
      <h3>Recruiter accounts</h3>
      <ul>
        <li>Name, email address, phone number and a password (stored only as a bcrypt hash).</li>
        <li>Company name, your job title, company description, website, location, and any company logo or documents you upload.</li>
        <li>The jobs you create and the notes, stages and decisions you record about candidates.</li>
      </ul>
      <h3>Candidates</h3>
      <ul>
        <li>Name, email address, phone number and, if you create an account, a hashed password.</li>
        <li>Your resume and profile photo, plus skills, experience, education and location you provide or that we extract from your resume.</li>
        <li>Coding assessment submissions and their automated test results.</li>
        <li>
          <strong>Proctoring data during assessments</strong>: events such as leaving the browser
          tab or window, and — only when such an event is flagged — a still webcam snapshot. Your
          camera and microphone are only used after your browser asks for and receives your
          permission.
        </li>
        <li>Your answers in AI interviews and the AI-generated evaluation and scores.</li>
      </ul>
      <h3>Everyone</h3>
      <ul>
        <li>Sign-in records: IP address, browser user agent and timestamps, used to secure your account and detect misuse.</li>
        <li>Messages you send through our contact form (name, email, company and message).</li>
        <li>
          If — and only if — you accept analytics cookies, usage statistics collected by Google
          Analytics. See our <Link href="/cookies">Cookie Policy</Link>.
        </li>
      </ul>
      <p>We do not sell personal data and we do not use it for advertising.</p>

      <h2>Why we use it (and our legal basis)</h2>
      <ul>
        <li><strong>To provide the service</strong> — creating accounts, screening, assessments, interviews and ranking (performance of a contract).</li>
        <li><strong>To keep EvalixAI secure</strong> — sign-in protection, rate limiting, fraud and abuse prevention (legitimate interests).</li>
        <li><strong>To answer you</strong> — replying to contact-form messages and support requests (legitimate interests or steps before a contract).</li>
        <li><strong>To improve the website</strong> — analytics, only with your consent, which you can withdraw at any time.</li>
        <li><strong>To meet legal obligations</strong> — for example responding to lawful requests.</li>
      </ul>

      <h2>AI evaluation and human decisions</h2>
      <p>
        EvalixAI uses automated analysis — including large language models — to score resumes,
        assessments and interviews and to rank candidates. These scores are recommendations for
        the hiring company. EvalixAI does not itself reject or hire anyone, and hiring decisions
        must be made by a person at the recruiting company. If you are a candidate, you can ask
        the company you applied to (or us) for a human review of an automated assessment, to
        express your point of view, and to contest the outcome.
      </p>

      <h2>Who we share data with</h2>
      <p>We share personal data only as needed to run EvalixAI:</p>
      <ul>
        <li><strong>The hiring company</strong> you applied to, if you are a candidate.</li>
        <li><strong>Infrastructure providers</strong> that host our secure application servers, databases, caching layers, search indexes, and encrypted cloud storage.</li>
        <li><strong>AI intelligence providers</strong> that process candidate resumes, assessments, and interview interactions to generate evaluations.</li>
        <li><strong>Email delivery</strong> providers used to send us contact-form notifications.</li>
        <li><strong>Google</strong> (Google Analytics), only if you accept analytics cookies.</li>
        <li>Authorities, where we are legally required to.</li>
      </ul>
      <p>
        Some of these providers may process data outside your country. Where that happens we rely
        on appropriate safeguards such as standard contractual clauses.
      </p>

      <h2>How long we keep it</h2>
      <ul>
        <li>Account data: for as long as your account exists. Deleting your account removes it (see below).</li>
        <li>Sign-in sessions: expire after at most 7 days of inactivity.</li>
        <li>Candidate application data: for as long as the hiring company keeps it for its recruitment process, or until you ask for it to be deleted.</li>
        <li>Contact-form messages: for as long as needed to deal with your request and any follow-up.</li>
      </ul>

      <h2>Your rights</h2>
      <p>
        Depending on where you live — for example under the EU/UK GDPR, India&apos;s Digital
        Personal Data Protection Act 2023 or California&apos;s CCPA — you can ask to access,
        correct, export or delete your personal data, object to or restrict some processing, and
        withdraw consent at any time. You can also complain to your local data-protection
        authority.
      </p>
      <ul>
        <li>
          <strong>Delete your account yourself</strong>: signed-in users can go to{" "}
          <em>Dashboard → Settings → Delete account</em>. This permanently removes the account,
          its sessions, activity history and the files uploaded at sign-up; for candidate accounts
          it also removes the linked application, assessments and interviews.
        </li>
        <li>
          <strong>Anything else</strong> (including candidates added by a recruiter without an
          account): use the <Link href="/#contact">contact form</Link> and choose &ldquo;Data access
          or deletion request&rdquo;. We may need to verify your identity, and will respond within
          the time limits set by applicable law (normally one month).
        </li>
      </ul>

      <h2>Security</h2>
      <p>
        Passwords are hashed with bcrypt. Sign-in uses short-lived tokens in HTTP-only cookies that
        page scripts cannot read, with rate limiting and account lockout against password guessing.
        Files are uploaded straight to private object storage through short-lived signed links.
        All traffic should be served over HTTPS. No system is perfectly secure; if we become aware
        of a breach affecting you we will notify you and the relevant authorities as required by
        law.
      </p>

      <h2>Children</h2>
      <p>EvalixAI is a hiring tool and is not intended for anyone under 16.</p>

      <h2>Changes</h2>
      <p>
        We will update the date at the top of this page whenever this policy changes, and tell
        account holders by email or in the product about significant changes.
      </p>
    </LegalPage>
  );
}

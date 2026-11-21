import type { Metadata } from "next";
import { LegalPage } from "@/components/legal/legal-page";
import { SITE } from "@/lib/site";

export const metadata: Metadata = {
  title: "Cookie Policy",
  description: "The cookies and browser storage EvalixAI uses, why, and how to change your choice.",
  alternates: { canonical: "/cookies" },
};

export default function CookiesPage() {
  return (
    <LegalPage
      title="Cookie Policy"
      summary="EvalixAI uses as few cookies as possible: the ones needed to keep you signed in, and — only if you say yes — analytics."
    >
      <h2>Strictly necessary</h2>
      <p>
        These are required for signing in and keeping your account secure, so they cannot be
        switched off. They are HTTP-only, which means scripts on the page cannot read them.
      </p>
      <div className="overflow-x-auto">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Purpose</th>
              <th>Expires</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><code>evalix_at</code></td>
              <td>Short-lived sign-in token</td>
              <td>15 minutes</td>
            </tr>
            <tr>
              <td><code>evalix_rt</code></td>
              <td>Renews your sign-in without asking for your password again</td>
              <td>Up to 7 days</td>
            </tr>
            <tr>
              <td><code>evalix_cookie_consent</code> (browser storage)</td>
              <td>Remembers your cookie choice so we don&apos;t ask on every page</td>
              <td>Until you clear site data</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>Analytics (optional)</h2>
      {SITE.gaId ? (
        <>
          <p>
            If you click <strong>Accept analytics</strong>, we load Google Analytics 4 to count
            visits and see which pages are useful. IP addresses are anonymised. If you choose{" "}
            <strong>Essential only</strong>, Google Analytics is never loaded.
          </p>
          <div className="overflow-x-auto">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Provider</th>
                  <th>Expires</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><code>_ga</code>, <code>_ga_*</code></td>
                  <td>Google Analytics</td>
                  <td>Up to 2 years</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p>
            You can change your mind at any time with the <strong>Cookie settings</strong> link in
            the footer. Withdrawing consent stops collection and removes these cookies.
          </p>
        </>
      ) : (
        <p>We currently do not use any analytics or advertising cookies.</p>
      )}

      <h2>Camera and microphone</h2>
      <p>
        Assessments and AI interviews may ask for camera or microphone access. That is a browser
        permission, not a cookie — your browser always asks first, and you can revoke it in your
        browser&apos;s site settings.
      </p>

      <h2>Managing cookies in your browser</h2>
      <p>
        You can also block or delete cookies in your browser settings. Blocking the strictly
        necessary cookies will stop you from signing in.
      </p>
    </LegalPage>
  );
}
